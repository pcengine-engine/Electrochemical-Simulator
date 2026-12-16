"""Run and independently audit the existing implicit multiphase finite volumes."""
from copy import deepcopy
from hashlib import sha256

import numpy as np

from ..model import F, R, area_m2
from ..multiphase import simulate_phases
from .policy import BI, Configuration, PHASES, SPECIES, prepare

PHYSICS_LIMIT = 2e-8
REFINEMENT_LIMIT = .03
PEAK_SAMPLING_DEADBAND = .0005


def reconstruct(config, morphology, out):
    """Rebuild exchange in water-based units and FV balances from stored fields."""
    c = out["phase_profiles"]  # time, cell, environment, species
    t = out["time_s"]
    x = out["x_m"]
    dx = config["cell"]["diffusion_domain_um"] * 1e-6 / len(x)
    area = area_m2(config["electrode"])
    names = out["phase_names"]
    eps = np.array([morphology["environment_fractions"][name] for name in names])
    axial = np.array([[morphology["effective_axial_diffusivity_m2_s"][s][name]
                       for s in SPECIES] for name in names])
    partition = np.array([morphology["partition_oil_over_water"][s] for s in SPECIES])
    y = c * eps[None, None, :, None]
    transfer = np.zeros_like(y)
    differences, fluxes, density_rates = [], [], []
    for interface in morphology["interfaces"]:
        w, o = (names.index(interface[p]) for p in PHASES)
        difference = c[:, :, w] - c[:, :, o] / partition
        k = np.array([interface["effective_transfer_m_s"][s] for s in SPECIES])
        flux = difference * k  # positive water to oil; area basis
        rate = flux * interface["area_density_m2_m3"]
        transfer[:, :, w] -= rate
        transfer[:, :, o] += rate
        differences.append(difference)
        fluxes.append(flux)
        density_rates.append(rate)
    rate = np.sum(density_rates, axis=0)
    active = names.index(config["transport"]["electrode_environment"])
    reaction = out["reaction_flux_mol_m2_s"]
    current_from_flux = -config["redox"]["electrons"] * F * area * reaction
    signed = reaction[:, None] * np.array([-1., 1.])
    axial_faces = np.zeros((len(t), len(x) + 1, len(names), 2))
    axial_faces[:, 1:-1] = -np.diff(y, axis=1) * axial / dx
    axial_faces[:, 0, active] = signed
    dt = np.diff(t)
    balance = y[1:] - y[:-1] - dt[:, None, None, None] * (
        transfer[1:] - np.diff(axial_faces[1:], axis=1) / dx)
    inventory = y.sum(axis=1) * dx * area
    expected = transfer[1:].sum(axis=1) * dx * area
    expected[:, active] += signed[1:] * area
    inventory_error = inventory[1:] - inventory[:-1] - expected * dt[:, None, None]
    accumulated_error = np.cumsum(inventory_error, axis=0)
    surface = np.column_stack([out[f"surface_{s}_mol_m3"] for s in SPECIES])
    half_cell = dx / (2 * axial[active] * eps[active])
    reconstructed_surface = c[:, 0, active] + signed * half_cell
    beta = config["redox"]["electrons"] * F / (R * config["electrolyte"]["temperature_K"])
    eta = out["potential_V"][1:] - config["redox"]["formal_potential_V"]
    alpha = config["electrode"]["transfer_coefficient"]
    k0 = config["electrode"]["electron_transfer_k0_m_s"]
    forward = k0 * surface[1:, 0] * np.exp(-alpha * beta * eta)
    reverse = k0 * surface[1:, 1] * np.exp((1 - alpha) * beta * eta)
    extent = np.r_[0., np.cumsum(reaction[1:] * area * dt)]
    expected_total = inventory[0].sum(axis=0) + extent[:, None] * [-1, 1]
    total = float(inventory[0].sum())
    concentration = total / (len(x) * dx * area)
    local_concentration = concentration / min(eps)
    # All tolerances are dimensionless and scaled to the declared initial redox inventory.
    metrics = {
        "finite_volume_scaled": float(np.max(abs(balance)) / concentration),
        "cumulative_environment_inventory_scaled": float(np.max(abs(accumulated_error)) / total),
        "total_species_inventory_scaled": float(np.max(abs(inventory.sum(axis=1) - expected_total)) / total),
        "exchange_cancellation_scaled": float(np.max(abs(transfer.sum(axis=2) * np.r_[0., dt][:, None, None])) / concentration),
        "initial_partition_scaled": float(np.max(abs(np.array(differences)[:, 0])) / local_concentration),
        "surface_boundary_scaled": float(np.max(abs(surface - reconstructed_surface)) / local_concentration),
        "butler_volmer_scaled": float(np.max(abs(reaction[1:] - (forward - reverse)) /
                                            np.maximum(forward + reverse, k0 * local_concentration))),
        "roundoff_inventory_scaled": float(out["roundoff_correction_inventory_mol"].sum() / total),
        "linear_solve_scaled": float(out["linear_residual_scaled"].max()),
        "solver_charge_scaled": float(out["redox_charge_residual_scaled"].max()),
        "current_from_flux_scaled": float(np.max(abs(current_from_flux - out["current_A"])) /
                                           max(np.max(abs(current_from_flux)), np.finfo(float).tiny)),
        "charge_from_current_scaled": float(np.max(abs(
            np.cumsum(out["current_A"][1:] * dt) +
            config["redox"]["electrons"] * F * extent[1:])) / (config["redox"]["electrons"] * F * total)),
    }
    checks = {name: bool(np.isfinite(value) and value <= PHYSICS_LIMIT) for name, value in metrics.items()}
    checks.update(nonnegative=bool(np.min(c) >= 0 and np.min(surface) >= 0),
                  finite=bool(np.isfinite(c).all() and np.isfinite(surface).all()),
                  closed_outer_boundary=bool(np.all(axial_faces[:, -1] == 0)),
                  current_sign=bool(np.all(reaction * out["current_A"] <= 0)),
                  faradaic_only=bool(np.array_equal(out["current_A"], out["faradaic_current_A"])),
                  initial_loading=bool(abs(concentration - config["electrolyte"]["redox_concentration_M"] * 1000)
                                       <= PHYSICS_LIMIT * concentration))
    audit = {"passed": all(checks.values()), "limit": PHYSICS_LIMIT, "metrics": metrics, "checks": checks}
    phase_profiles, phase_inventory = [], []
    for phase in PHASES:
        select = [i for i, name in enumerate(names) if morphology["phase_by_environment"][name] == phase]
        phase_profiles.append(y[:, :, select].sum(axis=2) / eps[select].sum())
        phase_inventory.append(inventory[:, select].sum(axis=1))
    return audit, {"phase_names": list(PHASES), "environment_names": names,
                   "environment_profiles_mol_m3": c, "environment_inventory_mol": inventory,
                   "phase_profiles_mol_m3": np.stack(phase_profiles, axis=1).transpose(0, 1, 3, 2),
                   "phase_inventory_mol": np.stack(phase_inventory, axis=1),
                   "interphase_driving_force_mol_m3": np.stack(differences, axis=1),
                   "interphase_flux_mol_m2_s": np.stack(fluxes, axis=1),
                   "interphase_rate_mol_m3_s": rate,
                   "integrated_interphase_rate_mol_s": rate.sum(axis=1) * dx * area,
                   "total_species_inventory_mol": inventory.sum(axis=1),
                   "species_balance_residual_mol": inventory.sum(axis=1) - expected_total,
                   "environment_balance_residual_mol": np.concatenate(
                       (np.zeros_like(inventory[:1]), accumulated_error)),
                   "charge_backward_euler_C": -config["redox"]["electrons"] * F * extent,
                   "reaction_flux_mol_m2_s": reaction, "surface_mol_m3": surface}


def solve(config, morphology):
    result = simulate_phases(config, full_profiles=True)
    audit, arrays = reconstruct(config, morphology, result)
    arrays.update({name: result[name] for name in ("x_m", "time_s", "potential_V", "current_A",
                                                  "roundoff_correction_inventory_mol")})
    return audit, arrays


def compare(left, right):
    from ..generalized.execution import compare as compare_cv
    values = compare_cv(left, right)
    for name, label in (("surface_mol_m3", "surface"), ("integrated_interphase_rate_mol_s", "exchange")):
        a, b = left[name], right[name]
        aligned = np.stack([np.interp(left["time_s"], right["time_s"], column)
                            for column in b.T], axis=1)
        norm = np.linalg.norm(aligned)
        values[label] = float(np.linalg.norm(a - aligned) / norm) if norm else (
            0. if not np.any(a) else None)
    return values


def refinement(config, morphology, baseline):
    result = {}
    for axis in ("spatial", "temporal", "domain"):
        previous, levels = baseline, []
        for factor in (2, 4):
            variant = deepcopy(config)
            if axis == "temporal":
                variant["numerics"]["time_step_s"] /= factor
            else:
                variant["numerics"]["grid_points"] *= factor
            if axis == "domain":
                variant["cell"]["diffusion_domain_um"] *= factor
            audit, arrays = solve(variant, morphology)
            levels.append({"factor": factor, "grid_points": variant["numerics"]["grid_points"],
                           "time_step_s": float(arrays["time_s"][1]),
                           "length_m": variant["cell"]["diffusion_domain_um"] * 1e-6,
                           "differences": compare(previous, arrays), "physics": audit})
            previous = arrays
        coarse, fine = (level["differences"] for level in levels)
        def consistent(name, value):
            # Sampled extrema can move by a node without a material change in the peak.
            floor = PEAK_SAMPLING_DEADBAND if name in ("anodic", "cathodic") else 1e-9
            return (value is not None and coarse[name] is not None and value <= REFINEMENT_LIMIT
                    and value <= max(coarse[name] + 1e-9, floor))
        passed = all(consistent(name, value) for name, value in fine.items())
        result[axis] = {"levels": levels, "passed": bool(passed and all(
            level["physics"]["passed"] for level in levels))}
    return result


def sensitivity(config, baseline):
    """Local +5% one-at-a-time response on the baseline discretization."""
    results = {}
    for label in ("phase_fraction", "droplet_radius" if config.model_version != BI else "area_density"):
        request = Configuration.from_json(config.to_json())
        if label == "phase_fraction":
            oil = request.oil.fraction
            water = request.water.fraction
            oil.value *= 1.05
            water.value *= (1 - oil.si_value) / water.si_value
        elif label == "droplet_radius":
            for bin_ in request.droplet_bins:
                bin_.radius.value *= 1.05
        else:
            request.bicontinuous_area_density.value *= 1.05
        try:
            solver, morphology = prepare(request)
        except ValueError as error:
            results[label] = {"status": "OUTSIDE_SCOPE", "reason": str(error)}
            continue
        audit, arrays = solve(solver, morphology)
        results[label] = {"perturbation": .05, "status": "AUDITED" if audit["passed"] else "VERIFICATION_FAILED",
                          "differences": compare(baseline, arrays), "physics": audit}
    return results


def execute(configuration):
    from ..generalized.execution import FLAGS, sampled_metrics
    q = Configuration.from_dict(configuration)
    config, morphology = prepare(q)
    physical, arrays = solve(config, morphology)
    studies = refinement(config, morphology, arrays) if physical["passed"] else {}
    passed = physical["passed"] and all(level["physics"]["passed"]
                                        for axis in studies.values() for level in axis["levels"])
    converged = passed and bool(studies) and all(axis["passed"] for axis in studies.values())
    metrics = sampled_metrics(arrays)
    metrics["net_charge_backward_euler_C"] = float(arrays["charge_backward_euler_C"][-1])
    # Shared CV plot/report contract uses the electrode-contact phase.
    arrays.update(species_ids=[q.oxidized.identity, q.reduced.identity],
                  profiles_mol_m3=arrays["phase_profiles_mol_m3"][:, PHASES.index(q.electrode_phase)],
                  inventory_mol=arrays["total_species_inventory_mol"],
                  balance_residual_mol=arrays["species_balance_residual_mol"],
                  roundoff_added_mol=arrays["roundoff_correction_inventory_mol"])
    beta = q.electrons * F / (R * config["electrolyte"]["temperature_K"])
    equilibrium = [config["redox"]["formal_potential_V"] + np.log(o / r) / beta
                   if o > 0 and r > 0 else None for o, r in arrays["surface_mol_m3"]]
    return {"status": "EXECUTED_EXPLORATORY" if passed else "VERIFICATION_FAILED",
            "configuration_sha256": sha256(q.to_json().encode()).hexdigest(), "route": q.model_version, **FLAGS,
            "metrics": metrics, "morphology": morphology, "scientific_applicability": "DECLARED_HOMOGENIZATION_ONLY",
            "verification": {"baseline": physical, "axis_studies": studies, "relative_screen": REFINEMENT_LIMIT,
                             "sampled_peak_monotonicity_floor": PEAK_SAMPLING_DEADBAND,
                             "status": "MICROEMULSION_REFINEMENT_SCREEN_PASS" if converged else "NUMERICALLY_UNRESOLVED",
                             "scope": "2x and 4x comparisons of current, sampled peaks, electrode concentrations and integrated exchange",
                             "morphology_sensitivity": sensitivity(q, arrays) if passed else {}},
            "thermodynamics": {"equilibrium_potential_V": equilibrium, "overpotential_V": [
                float(e - eq) if eq is not None else None for e, eq in zip(arrays["potential_V"], equilibrium)]},
            "transport": morphology["interfaces"],
            "arrays": {key: val.tolist() if isinstance(val, np.ndarray) else val for key, val in arrays.items()}}
