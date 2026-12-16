"""Offline, bounded local kinetic sensitivity diagnostics for authorized planar CV."""
import argparse
from dataclasses import asdict
import hashlib
import json
import math
from pathlib import Path

from ..api.uncertainty_execution import source_sha256
from ..domain.schemas import Evidence, Source, Uncertainty
from .execution import FLAGS, ROUTES, check_budget, fingerprint, sampled_metrics, si, variant, verify
from .policy import GeneralizedRequest, authorize_request

POLICY = "generalized-cv-local-kinetic-sensitivity.v1"
LOG_STEPS = (.05, .025)
ABSOLUTE_MOVEMENT_LIMIT = .05
MAX_CAMPAIGN_GRID_SAMPLES = 1_200_000
METRICS = ("cathodic_peak_magnitude_A", "anodic_peak_A", "charge_recovery_ratio")
WAVEFORM = ("time_s", "potential_V", "current_A")


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False,
                      default=lambda array: array.tolist())


def elasticity(low, high, h):
    if low is None or high is None or not (math.isfinite(low) and math.isfinite(high) and min(low, high) > 0):
        return None
    return (math.log(high) - math.log(low)) / (2 * h)


def perturb(base, log_offset):
    case = type(base).from_json(base.to_json())
    if log_offset:
        rate = case.reaction.rate_constant
        rate.quantity.value *= math.exp(log_offset)
        rate.source = Source(source_id=POLICY, locator="counterfactual kinetic probe",
                             method="local logarithmic perturbation", version="1",
                             conditions=rate.source.conditions.copy())
        rate.uncertainty = Uncertainty()
        rate.limitations = ["Hypothetical finite-difference input from the nominal declaration"]
    return case


def profile_count(config):
    half = abs(si(config.start) - si(config.vertex)) / si(config.scan_rate)
    samples = 2 * max(2, math.ceil(half / si(config.time_step))) + 1
    return config.grid_points * samples


def witness(level, offset, config, solve):
    numerical = solve(config)
    physics = verify(config, numerical)
    sampled = sampled_metrics(numerical)
    red, ox = (sampled["peaks"][name] for name in ("cathodic", "anodic"))
    metrics = dict(zip(METRICS, (abs(red["current_A"]) if red else None,
                                 ox["current_A"] if ox else None,
                                 sampled["charge_recovery_ratio"])))
    return {"level": level, "log_offset": offset, "rate_m_s": si(config.reaction.rate_constant),
            "configuration_json": config.to_json(), "configuration_sha256": fingerprint(config),
            "result_sha256": hashlib.sha256(encode(numerical).encode()).hexdigest(),
            "physics": physics, "metrics": metrics, "sampled_peaks": sampled["peaks"],
            "waveform": {name: numerical[name].tolist() for name in WAVEFORM}}


def assess(rows):
    indexed = {(row["level"], row["log_offset"]): row for row in rows}
    report = {}
    for name in METRICS:
        coefficients = {}
        for level in ("starting", "joint_2x"):
            coefficients[level] = [
                elasticity(indexed[level, -h]["metrics"][name], indexed[level, h]["metrics"][name], h)
                for h in LOG_STEPS
            ]
        coarse, fine = coefficients.values()
        if any(value is None for value in coarse + fine):
            report[name] = {"coefficients": coefficients, "passed": False, "reason": "undefined_metric"}
            continue
        across_steps = [abs(values[0] - values[1]) for values in (coarse, fine)]
        across_grids = [abs(left - right) for left, right in zip(coarse, fine, strict=True)]
        report[name] = {"coefficients": coefficients, "perturbation_movement": across_steps,
                        "grid_movement": across_grids,
                        "passed": max(*across_steps, *across_grids) <= ABSOLUTE_MOVEMENT_LIMIT}
    return report


def study(request, *, expected_configuration_sha256, expected_source_sha256, sensitivity_consent):
    """Run fixed one-factor diagnostics; every solver result receives the route's existing physics audit."""
    if sensitivity_consent is not True:
        raise ValueError("Explicit local sensitivity consent is required")
    runtime_source = source_sha256()
    if runtime_source != expected_source_sha256:
        raise ValueError("Sensitivity source binding differs")
    auth = authorize_request(request)
    if auth.configuration_sha256 != expected_configuration_sha256:
        raise ValueError("Sensitivity configuration binding differs")
    cls, solve = ROUTES[auth.model_version]
    nominal = cls.from_json(auth.configuration_json)
    rate = nominal.reaction.rate_constant
    if request.assumed_consent is not True or rate.evidence != Evidence.ASSUMED or rate.origin != "supplied":
        raise ValueError("Local kinetic probes require a supplied assumed nominal rate constant")
    refined = variant(variant(nominal, "spatial", 2), "temporal", 2)
    levels = {"starting": nominal, "joint_2x": refined}
    offsets = (0., -LOG_STEPS[0], LOG_STEPS[0], -LOG_STEPS[1], LOG_STEPS[1])
    for base in levels.values():
        check_budget(base)
    total = len(offsets) * sum(profile_count(base) for base in levels.values())
    if total > MAX_CAMPAIGN_GRID_SAMPLES:
        raise ValueError("Local sensitivity campaign exceeds its grid-sample budget")
    rows = [witness(level, offset, perturb(base, offset), solve)
            for level, base in levels.items() for offset in offsets]
    passed_physics = all(row["physics"]["passed"] for row in rows)
    assessment = assess(rows) if passed_physics else {}
    if source_sha256() != runtime_source:
        raise ValueError("Sensitivity source changed during execution")
    status = ("PHYSICS_AUDIT_FAILED" if not passed_physics else
              "DIAGNOSTIC_SCREEN_PASS" if all(metric["passed"] for metric in assessment.values()) else
              "DIAGNOSTIC_SCREEN_UNRESOLVED")
    return {"policy": POLICY, "status": status, "qualification_status": "QUALIFICATION_OPEN", **FLAGS,
            "source_sha256": runtime_source, "authorization": asdict(auth),
            "parameter": "reaction.rate_constant", "relative_log_steps": LOG_STEPS,
            "absolute_coefficient_movement_limit": ABSOLUTE_MOVEMENT_LIMIT,
            "total_grid_samples": total, "runs": rows, "assessment": assessment,
            "limitations": ["One-factor counterfactual probes of a supplied assumed kinetic rate",
                            "Joint temporal and spatial diagnostic at fixed domain length",
                            "Matched solver and original sampled-peak policy",
                            "Coefficients and movements are diagnostic estimates",
                            "Uncertainty propagation, domain sensitivity and complete scientific qualification remain open"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--configuration-sha256", required=True)
    parser.add_argument("--source-sha256", required=True)
    parser.add_argument("--sensitivity-consent", action="store_true")
    args = parser.parse_args()
    request = GeneralizedRequest.model_validate_json(args.request.read_bytes())
    result = study(request, expected_configuration_sha256=args.configuration_sha256,
                   expected_source_sha256=args.source_sha256, sensitivity_consent=args.sensitivity_consent)
    temporary = args.output.with_suffix(args.output.suffix + ".tmp")
    temporary.write_text(encode(result), encoding="utf-8")
    temporary.replace(args.output)


if __name__ == "__main__":
    main()
