"""Potential-domain comparison of supplied cyclic voltammograms."""

import csv
import hashlib
import io
import json
import math
from typing import Annotated, Literal

import numpy as np
from fastapi import HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.concurrency import run_in_threadpool

from ..general_cv import CVRequest

MAX_CSV_BYTES = 524_288
MAX_BODY_BYTES = 1_048_576
MAX_ROWS = 10_000
CURRENT = {"A": 1., "mA": 1e-3, "uA": 1e-6, "nA": 1e-9}
DENSITY = {"A/m2": 1e-4, "A/cm2": 1., "mA/cm2": 1e-3, "uA/cm2": 1e-6}
BORAH = ("sequence_index", "potential_V_vs_AgAgCl", "current_density_mA_cm2")
Positive = Annotated[float, Field(gt=0, allow_inf_nan=False)]
Label = Annotated[str, Field(min_length=1, max_length=512)]


class ExperimentalMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)

    dataset_id: Label
    provenance: Label
    relationship: Literal["independent", "fitted", "source_derived", "unknown"]
    reference_electrode: Label
    potential_unit: Literal["V", "mV"]
    current_unit: Literal["A", "mA", "uA", "nA", "A/m2", "A/cm2", "mA/cm2", "uA/cm2"]
    electrode_area_cm2: Positive | None = None
    scan_rate_V_s: Positive | None = None
    simulated_start_cycle: Annotated[int, Field(ge=1, le=32)] | None = None


class ExperimentalSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    csv: Annotated[str, Field(min_length=1, max_length=MAX_CSV_BYTES)]
    metadata: ExperimentalMetadata


def _parse(raw, metadata):
    if not isinstance(raw, str):
        raise ValueError("CSV must be supplied as UTF-8 text")
    try:
        encoded = raw.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValueError("CSV must be valid UTF-8 text") from exc
    if not encoded or len(encoded) > MAX_CSV_BYTES:
        raise ValueError("CSV byte limit exceeded or empty CSV")
    reader = csv.reader(io.StringIO(raw.removeprefix("\ufeff"), newline=""), strict=True)
    try:
        header = tuple(next(reader, ()))
        names = {"potential", "current", "potential_uncertainty", "current_uncertainty",
                 "sequence_index", "time_s"}
        if header == BORAH:
            if (metadata.potential_unit != "V" or metadata.current_unit != "mA/cm2"
                    or "Ag/AgCl" not in metadata.reference_electrode):
                raise ValueError("Borah CSV headers conflict with supplied units or reference")
            header = ("sequence_index", "potential", "current")
        elif (len(set(header)) != len(header) or not set(header) <= names
              or not {"potential", "current"} <= set(header)):
            raise ValueError("CSV requires potential and current with supported optional columns")
        rows = []
        for row in reader:
            if len(row) != len(header):
                raise ValueError(f"CSV field count mismatch at line {reader.line_num}")
            if len(rows) >= MAX_ROWS:
                raise ValueError("CSV row limit exceeded")
            rows.append([float(field) for field in row])
    except csv.Error as exc:
        raise ValueError("Malformed CSV") from exc
    data = np.asarray(rows)
    if len(rows) < 3 or not np.isfinite(data).all():
        raise ValueError("At least three finite experimental rows are required")
    data = dict(zip(header, data.T))
    if "sequence_index" in data:
        sequence = data["sequence_index"]
        if np.any(sequence != np.floor(sequence)) or np.any(np.diff(sequence) <= 0):
            raise ValueError("Sequence index must be strictly increasing integers")
    if "time_s" in data and (data["time_s"][0] < 0 or np.any(np.diff(data["time_s"]) <= 0)):
        raise ValueError("Elapsed time must be nonnegative and strictly increasing")
    for uncertainty in ("current_uncertainty", "potential_uncertainty"):
        if uncertainty in data and np.any(data[uncertainty] < 0):
            raise ValueError("Supplied uncertainties must be nonnegative")
    return data, hashlib.sha256(encoded).hexdigest()


def _branches(potential):
    steps = np.sign(np.diff(potential))
    if np.any(steps == 0):
        raise ValueError("Repeated potentials within the acquisition sequence are ambiguous")
    boundaries = np.r_[0, np.flatnonzero(steps[1:] != steps[:-1]) + 1, len(potential) - 1]
    if len(boundaries) > 65 or np.any(np.diff(boundaries) < 2):
        raise ValueError("Scan segmentation supports at most 64 branches with at least three points each")
    return [(int(steps[start]), slice(start, end + 1))
            for start, end in zip(boundaries[:-1], boundaries[1:])]


def _sampled_peak(potential, current, direction):
    oriented = direction * current
    extremum = float(np.max(oriented))
    tied = np.flatnonzero(oriented == extremum)
    if extremum <= 0:
        status = "missing_expected_polarity"
    elif tied[0] == 0 or tied[-1] == len(current) - 1:
        status = "boundary_extremum"
    elif len(tied) > 1:
        status = "ambiguous_sampled_extremum"
    else:
        status = "interior_sampled_extremum"
    interval = [float(np.min(potential[tied])), float(np.max(potential[tied]))] if extremum > 0 else None
    return {"status": status, "potential_V": float(potential[tied[0]]) if extremum > 0 and len(tied) == 1 else None,
            "potential_span_V": interval, "current_A": direction * extremum if extremum > 0 else None}


def _compare_branch(direction, measured_e, measured_i, sim_e, sim_i, measured_extra):
    low = max(np.min(measured_e), np.min(sim_e))
    high = min(np.max(measured_e), np.max(sim_e))
    support = (measured_e >= low) & (measured_e <= high)
    if low >= high or np.count_nonzero(support) < 3:
        raise ValueError("Each scan branch requires at least three measured points in common support")
    e, i = measured_e[support], measured_i[support]
    order = np.argsort(sim_e)
    predicted = np.interp(e, sim_e[order], sim_i[order])
    errors = predicted - i
    measured = _sampled_peak(e, i, direction)
    # Retain the solver's native peak sampling within the measured overlap.
    peak_e = np.r_[e[0], sim_e[(sim_e > np.min(e)) & (sim_e < np.max(e))], e[-1]]
    native_sim = np.interp(peak_e, sim_e[order], sim_i[order])
    simulated = _sampled_peak(peak_e, native_sim, direction)
    peak = {"polarity": "anodic" if direction > 0 else "cathodic",
            "experimental": measured, "simulated": simulated}
    interior = {"interior_sampled_extremum", "ambiguous_sampled_extremum"}
    peak["current_difference_A"] = (
        simulated["current_A"] - measured["current_A"]
        if measured["status"] in interior and simulated["status"] in interior else None
    )
    peak["potential_difference_V"] = (
        simulated["potential_V"] - measured["potential_V"]
        if measured["status"] == simulated["status"] == "interior_sampled_extremum" else None
    )
    return {
        "direction": "increasing" if direction > 0 else "decreasing",
        "overlap_V": [float(low), float(high)],
        "excluded_experimental_rows": int(len(support) - np.count_nonzero(support)),
        "experimental_current_range_A": float(np.ptp(i)),
        "overlay": {"potential_V": e.tolist(), "experimental_current_A": i.tolist(),
                    "simulated_current_A": predicted.tolist(), "residual_A": errors.tolist(),
                    **{key: values[support].tolist() for key, values in measured_extra.items()}},
        "peak": peak,
    }


def compare_csv(raw, metadata, *, potential_V, current_A, reference_electrode,
                electrode_area_cm2=None, scan_rate_V_s=None, result_sha256=None):
    """Interpolate simulated current at measured potentials on matching scan branches."""
    if not isinstance(metadata, ExperimentalMetadata):
        metadata = ExperimentalMetadata.model_validate(metadata)
    if not reference_electrode or metadata.reference_electrode != reference_electrode:
        raise ValueError("Reference electrode labels differ. Potential offsets are unsupported.")
    if (metadata.scan_rate_V_s is not None and scan_rate_V_s is not None
            and not math.isclose(metadata.scan_rate_V_s, scan_rate_V_s, rel_tol=1e-6)):
        raise ValueError("Scan rates differ")
    if (metadata.electrode_area_cm2 is not None and electrode_area_cm2 is not None
            and not math.isclose(metadata.electrode_area_cm2, electrode_area_cm2, rel_tol=1e-6)):
        raise ValueError("Electrode areas differ")
    data, csv_digest = _parse(raw, metadata)
    if metadata.current_unit in DENSITY:
        if metadata.electrode_area_cm2 is None:
            raise ValueError("Measured electrode area is required to convert current density")
        current_scale = DENSITY[metadata.current_unit] * metadata.electrode_area_cm2
    else:
        current_scale = CURRENT[metadata.current_unit]
    potential_scale = 1e-3 if metadata.potential_unit == "mV" else 1.
    experimental_e = potential_scale * data["potential"]
    experimental_i = current_scale * data["current"]
    extra = {}
    for name, unit, scale in (("potential_uncertainty", "V", potential_scale),
                              ("current_uncertainty", "A", current_scale)):
        if name in data:
            extra[f"experimental_{name}_{unit}"] = scale * data[name]
    sim_e, sim_i = np.asarray(potential_V, dtype=float), np.asarray(current_A, dtype=float)
    if (sim_e.ndim != 1 or sim_i.shape != sim_e.shape or len(sim_e) < 3
            or not all(np.isfinite(x).all() for x in (sim_e, sim_i, experimental_e,
                                                     experimental_i, *extra.values()))):
        raise ValueError("Waveform samples and normalized uncertainty must be finite")
    measured_branches, sim_branches = _branches(experimental_e), _branches(sim_e)
    if metadata.simulated_start_cycle is not None:
        if len(measured_branches) % 2:
            raise ValueError("Explicit cycle alignment requires complete measured scan cycles")
        start = 2 * (metadata.simulated_start_cycle - 1)
        sim_branches = sim_branches[start:start + len(measured_branches)]
    if [d for d, _ in measured_branches] != [d for d, _ in sim_branches]:
        raise ValueError("Scan direction or branch count differs")
    branches = [_compare_branch(d, experimental_e[m], experimental_i[m], sim_e[s], sim_i[s],
                                {key: values[m] for key, values in extra.items()})
                for (d, m), (_, s) in zip(measured_branches, sim_branches)]
    for branch in branches:
        residual = np.asarray(branch["overlay"]["residual_A"])
        max_abs = np.max(np.abs(residual))
        rmse = float(max_abs * np.sqrt(np.mean(np.square(residual / max_abs)))) if max_abs else 0.
        scale = branch["experimental_current_range_A"]
        branch.update(rmse_A=rmse, normalized_rmse=rmse / scale if scale else None)
    limitations = [
        "Alignment uses matching scan directions and potential overlap without extrapolation or fitted shifts.",
        "RMSE weights retained samples equally per branch. It is normalized by the measured branch current range.",
        "Peak current differences use interior extrema. Peak potential differences also require unique locations. Each waveform retains its sample grid within the shared support.",
        "Pointwise uncertainties are user supplied and unweighted; their coverage and covariance are unspecified.",
        "Comparison does not establish experimental validity or authorize prediction.",
    ]
    if metadata.scan_rate_V_s is None or scan_rate_V_s is None:
        limitations.append("Scan-rate compatibility was not verified from both inputs.")
    if metadata.electrode_area_cm2 is None or electrode_area_cm2 is None:
        limitations.append("Electrode-area compatibility was not verified from both inputs.")
    if metadata.relationship != "independent":
        limitations.append("The dataset is not declared independent of model inputs or fitting.")
    result = {"schema_version": "beta.experimental_comparison.1", "metadata": metadata.model_dump(),
              "experimental_csv_sha256": csv_digest, "result_sha256": result_sha256, "branches": branches,
              "limitations": limitations, "experimental_validity": "NOT_VALIDATED",
              "predictive_authorized": False}
    # Fail closed for finite source values whose derived metrics overflow.
    try:
        json.dumps(result, allow_nan=False)
    except ValueError as exc:
        raise ValueError("Normalized comparison is outside the finite computational range") from exc
    return result


def compare_stored(app, key, role, submitted):
    routes = {route.path: route.endpoint for route in app.routes if hasattr(route, "endpoint")}
    stored_manifest = routes["/v1/jobs/{key}/solutions/{role}"]
    export = routes["/v1/jobs/{key}/export/{role}/{format}"]
    with app.state.store.lock:
        manifest = stored_manifest(key, role)
        waveform = export(key, role, "csv")
    if (manifest["result_sha256"] != waveform.headers["X-Result-SHA256"]
            or manifest["configuration_sha256"] != waveform.headers["X-Configuration-SHA256"]):
        raise HTTPException(503, "Stored waveform binding failure")
    configuration = CVRequest.from_json(manifest["metadata"]["configuration_json"])
    rows = csv.DictReader(io.StringIO(waveform.body.decode("utf-8")))
    samples = [(float(row["potential_V"]), float(row["current_A"])) for row in rows]
    potential, current = zip(*samples)
    result = compare_csv(submitted.csv, submitted.metadata, potential_V=potential, current_A=current,
                         reference_electrode=configuration.reaction.reference_electrode,
                         electrode_area_cm2=configuration.area.quantity.si_value * 1e4,
                         scan_rate_V_s=configuration.scan_rate.quantity.si_value,
                         result_sha256=manifest["result_sha256"])
    return {**result, "job_id": key, "role": role,
            "configuration_sha256": manifest["configuration_sha256"]}


async def compare_job(app, key, role, request):
    body = bytearray()
    async for chunk in request.stream():
        if len(chunk) > MAX_BODY_BYTES - len(body):
            raise HTTPException(413, "Experimental comparison body exceeds byte limit")
        body.extend(chunk)
    try:
        submitted = ExperimentalSubmission.model_validate_json(body)
        return await run_in_threadpool(compare_stored, app, key, role, submitted)
    except ValidationError as exc:
        raise HTTPException(422, exc.errors(include_url=False, include_context=False, include_input=False)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def _request_schema():
    schema = ExperimentalSubmission.model_json_schema()
    schema["properties"]["metadata"] = ExperimentalMetadata.model_json_schema()
    del schema["$defs"]
    return schema


def attach(app):
    @app.post("/v1/jobs/{key}/experimental-comparison/{role}",
              openapi_extra={"requestBody": {"required": True, "content": {"application/json": {
                  "schema": _request_schema()}}}})
    async def experimental_comparison(key: str, role: Literal["baseline", "optimized"], request: Request):
        return await compare_job(app, key, role, request)
