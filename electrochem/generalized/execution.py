"""Bounded execution and discrete-law checks for the authorized planar pair."""
import hashlib
import math

import numpy as np

from ..activity_cv import ActivityCVRequest, VERSION as ACTIVITY, run_activity_cv
from ..api.advanced_postprocess import analyze
from ..domain.schemas import Basis, Quantity
from ..general_cv import CVRequest, VERSION as FORMAL, run_general_cv
from ..model import F, R
from ..orchestration.scientific_verification import audit

ROUTES = {FORMAL: (CVRequest, run_general_cv), ACTIVITY: (ActivityCVRequest, run_activity_cv)}
FLAGS = {"experimental_validity": "NOT_VALIDATED", "predictive_authorized": False}
SCREEN = .01
MAX_PROFILE_POINTS = 250_000


def si(record):
    return record.quantity.si_value


def fingerprint(configuration):
    return hashlib.sha256(configuration.to_json().encode()).hexdigest()


def check_budget(config):
    half = abs(si(config.start) - si(config.vertex)) / si(config.scan_rate)
    steps = max(2, math.ceil(half / si(config.time_step)))
    if (config.cycles != 1 or not 2 <= config.grid_points <= 512 or steps > 4000
            or config.grid_points * (2 * steps + 1) > MAX_PROFILE_POINTS):
        raise ValueError("generalized base storage or execution budget exceeded")


def equilibrium(config, output):
    surface = output["surface_mol_m3"]
    values = output.get("surface_activities", surface)
    valid = np.all(values > 0, axis=1)
    beta = config.reaction.electrons * F / (R * si(config.temperature))
    result = np.empty(len(values))
    result[valid] = si(config.reaction.potential) + (
        np.log(values[valid, 0]) - np.log(values[valid, 1])
    ) / beta
    return [float(at) if defined else None for at, defined in zip(result, valid)]


def verify(config, output):
    if output["model_version"] != config.model_version or output["configuration_json"] != config.to_json():
        raise ValueError("solver returned a different configuration")
    if config.model_version == FORMAL:
        return audit(config, output)
    # The existing activity solver uses this algebraic reduction. The
    # transport and conservation audit is identical in the transformed basis.
    formal = CVRequest.from_dict({
        name: value for name, value in config.to_dict().items()
        if name not in {"standard_state", "standard_concentration", "quotient",
                        "waveform_reference", "activity_coefficients"}
    })
    formal.model_version = FORMAL
    beta = config.reaction.electrons * F / (R * si(config.temperature))
    alpha = si(config.reaction.transfer_coefficient)
    gamma = np.array([si(config.activity_coefficients[key]) for key in output["species_ids"]])
    log_o, log_r = np.log(gamma)
    formal.reaction.potential.quantity = Quantity(
        value=float(si(config.reaction.potential) + (log_o - log_r) / beta), units="V", basis=Basis.NONE)
    formal.reaction.rate_constant.quantity = Quantity(
        value=si(config.reaction.rate_constant) * math.exp((1 - alpha) * log_o + alpha * log_r),
        units="m/s", basis=Basis.NONE)
    check = audit(formal, {**output, "model_version": FORMAL, "configuration_json": formal.to_json()})
    expected = output["surface_mol_m3"] * gamma / si(config.standard_concentration)
    expected_nernst = equilibrium(config, output)
    consistent = all((a is None and b is None) or (
        a is not None and b is not None and math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-12))
        for a, b in zip(output["equilibrium_potential_V"], expected_nernst, strict=True))
    surface = output["surface_mol_m3"][1:]
    eta = output["potential_V"][1:] - si(config.reaction.potential)
    rate = si(config.reaction.rate_constant)
    reconstructed = rate * (surface[:, 0] * gamma[0] * np.exp(-alpha * beta * eta)
                            - surface[:, 1] * gamma[1] * np.exp((1 - alpha) * beta * eta))
    scale = rate * sum(si(s.initial_concentration) for s in config.species)
    residual = float(np.max(np.abs(output["reaction_flux_mol_m2_s"][1:] - reconstructed)) / scale)
    check["metrics"]["original_activity_bv"] = residual
    check["checks"]["activity_and_nernst"] = bool(np.array_equal(output["surface_activities"], expected)
                                                 and consistent and residual <= check["limit"])
    check["passed"] = all(check["checks"].values())
    return check


def sampled_metrics(output):
    result = analyze(*(output[key] for key in ("time_s", "potential_V", "current_A")))
    peaks = {}
    current = output["current_A"]
    for branch in result["branches"]:
        name, extremum, sign = ("cathodic", "minimum", -1) if branch["direction"] == "decreasing" else (
            "anodic", "maximum", 1)
        candidate = branch[extremum]
        index = candidate["index"]
        if (branch["start_index"] < index < branch["end_index"] and sign * current[index] > 0
                and sign * current[index] > max(sign * current[index-1], sign * current[index+1])):
            peaks[name] = candidate
        else:
            peaks[name] = None
    red, ox = peaks["cathodic"], peaks["anodic"]
    result["peaks"] = peaks
    result["sampled_peak_separation_V"] = (abs(ox["potential_V"] - red["potential_V"])
                                           if red and ox else None)
    result["sampled_peak_current_ratio"] = ox["current_A"] / abs(red["current_A"]) if red and ox else None
    return result


def compare(left, right):
    t, u = left["time_s"], right["time_s"]
    if not np.isclose(t[-1], u[-1], rtol=0, atol=1e-9):
        raise ValueError("incompatible waveform duration")
    x = left["current_A"]
    y = np.interp(t, u, right["current_A"])
    scale = np.linalg.norm(y)
    result = {"waveform": float(np.linalg.norm(x - y) / scale) if scale > 0 else None}
    left_peaks, right_peaks = (sampled_metrics(run)["peaks"] for run in (left, right))
    for name in ("cathodic", "anodic"):
        a, b = left_peaks[name], right_peaks[name]
        result[name] = abs(a["current_A"] / b["current_A"] - 1) if a and b else None
    return result


def variant(base, axis, factor):
    cfg = type(base).from_json(base.to_json())
    if axis in ("spatial", "domain"):
        cfg.grid_points *= factor
    if axis == "domain":
        cfg.length.quantity = Quantity(value=si(cfg.length) * factor, units="m", basis=Basis.NONE)
    if axis == "temporal":
        cfg.time_step.quantity = Quantity(value=si(cfg.time_step) / factor, units="s", basis=Basis.NONE)
    return cfg


def run_refinement(config, solve, baseline):
    evidence = {}
    for axis in ("spatial", "temporal", "domain"):
        levels = [variant(config, axis, factor) for factor in (2, 4)]
        rows = []
        previous = baseline
        for level in levels:
            output = solve(level)
            rows.append({"grid_points": level.grid_points, "time_step_s": si(level.time_step),
                         "length_m": si(level.length), "configuration_sha256": fingerprint(level),
                         "differences": compare(previous, output), "physics": verify(level, output)})
            previous = output
        coarse, fine = (row["differences"] for row in rows)
        passed = all(value is not None and coarse[metric] is not None and value <= SCREEN
                     and value <= coarse[metric] for metric, value in fine.items())
        evidence[axis] = {"levels": rows, "passed": bool(passed and all(row["physics"]["passed"] for row in rows))}
    return evidence


def execute(configuration):
    """Solve only an already-reauthorized normalized configuration."""
    route = configuration["model_version"]
    from ..microemulsion.policy import ROUTES as MICROEMULSION_ROUTES
    if route in MICROEMULSION_ROUTES:
        from ..microemulsion.execution import execute as execute_microemulsion
        return execute_microemulsion(configuration)
    cls, solve = ROUTES[route]
    config = cls.from_dict(configuration)
    check_budget(config)
    output = solve(config)
    baseline = verify(config, output)
    studies = run_refinement(config, solve, output) if baseline["passed"] else {}
    physical_pass = baseline["passed"] and all(
        row["physics"]["passed"] for axis in studies.values() for row in axis["levels"])
    converged = physical_pass and bool(studies) and all(axis["passed"] for axis in studies.values())
    nernst = equilibrium(config, output)
    overpotential = [None if eq is None else float(potential - eq)
                     for potential, eq in zip(output["potential_V"], nernst, strict=True)]
    return {
        "status": "EXECUTED_EXPLORATORY" if physical_pass else "VERIFICATION_FAILED",
        "configuration_sha256": fingerprint(config), "route": route, **FLAGS,
        "verification": {"baseline": baseline, "axis_studies": studies, "relative_screen": SCREEN,
                         "status": "EMPIRICAL_REFINEMENT_SCREEN_PASS" if converged else "NUMERICALLY_UNRESOLVED",
                         "scope": "Paired 2x and 4x refinements at fixed waveform. Domain expands the zero-flux boundary. A missing peak leaves this screen unresolved."},
        "metrics": sampled_metrics(output),
        "thermodynamics": {"equilibrium_potential_V": nernst, "overpotential_V": overpotential,
                           "undefined_when_species_absent": True},
        "transport": [{"species_id": species.species_id,
                       "diffusion_time_s": si(config.length)**2 / si(species.diffusivity),
                       "minimum_surface_mol_m3": float(output["surface_mol_m3"][:, index].min())}
                      for index, species in enumerate(sorted(config.species, key=lambda item:
                                                              config.reaction.stoichiometry[item.species_id]))],
        "arrays": {key: value.tolist() if isinstance(value, np.ndarray) else value
                   for key, value in output.items() if key != "configuration_json"},
    }
