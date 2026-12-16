"""Downloadable reports over audited, persisted CV results."""
import hashlib
import io
import json
import re
import shutil
import subprocess
import textwrap
import threading
from pathlib import Path
from typing import Literal

import numpy as np
from fastapi import HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool

from electrochem.api.service import FLAGS
from electrochem.api.uncertainty_execution import source_sha256
from electrochem.interpretation_reasoning import _reason
from electrochem.model import F, R

from .comparison import _request_schema, compare_job

SCHEMA = "physimesh-cv-beta-report.v2"
GATE = "QUALIFICATION_OPEN"
PDF_LOCK = threading.Lock()
EQUATIONS = (
    ("Diffusion", "dc_i/dt = D_i d^2(c_i)/dx^2; species flux J_i = -D_i dc_i/dx"),
    ("Outer boundary", "J_i(L,t) = 0"),
    ("Electrode reaction", "O + n e- <-> R; J_O(0,t) = -r; J_R(0,t) = r"),
    ("Concentration Butler-Volmer",
     "r = k0[c_O,s exp(-alpha beta eta) - c_R,s exp((1-alpha) beta eta)]"),
    ("Formal-potential convention", "eta = E - E0; beta = nF/(RT)"),
    ("Surface equilibrium diagnostic", "E_eq = E0 + ln(c_O,s/c_R,s)/beta where both are positive"),
    ("Faradaic current", "I = -nFA r; reduction current is negative"),
    ("Discretization", "Uniform finite volume grid; backward Euler time update; linear electrode face elimination"),
)
LIMITATIONS = (
    "The reference is a single hypothetical homogeneous planar redox pair.",
    "The potential waveform is prescribed. The current is Faradaic.",
    "Inherited physics audits and refinement checks cover the stored synthetic case.",
    "Peak locations and heights are discrete sample extrema.",
    "Model discrepancy and experimental validity are not established.",
    "The report preserves the applicability of separately bound results and studies.",
)


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def reporting_source():
    root = Path(__file__).resolve().parents[2]
    revision = None
    git = shutil.which("git")
    if git:
        try:
            top = subprocess.check_output([git, "-C", str(root), "rev-parse", "--show-toplevel"],
                                          text=True, stderr=subprocess.DEVNULL, timeout=3).strip()
            if Path(top).resolve() == root:
                revision = subprocess.check_output([git, "-C", str(root), "rev-parse", "HEAD"],
                                                   text=True, stderr=subprocess.DEVNULL, timeout=3).strip()
        except (OSError, subprocess.SubprocessError):
            pass
    if revision is None:
        try:
            candidate = (root / "BETA_SOURCE_REVISION").read_text(encoding="ascii").strip()
        except (OSError, UnicodeError):
            candidate = ""
        if re.fullmatch(r"[a-f0-9]{40}", candidate):
            revision = candidate
    return {"git_revision": revision, "source_sha256": source_sha256()}


def series_summary(values):
    defined = [value for value in values if value is not None]
    return {"sample_count": len(values), "defined_count": len(defined),
            "minimum": min(defined, default=None), "maximum": max(defined, default=None)}


def plot_evidence(waveform, manifest, diagnostics):
    """Select actual grid coordinates without interpolation or solver execution."""
    cfg_hash = manifest["configuration_sha256"]
    result_hash = manifest["result_sha256"]
    if (waveform.headers["X-Configuration-SHA256"] != cfg_hash
            or waveform.headers["X-Result-SHA256"] != result_hash):
        raise ValueError("plot evidence binding differs")
    names = ("time_s", "potential_V", "current_A", "reaction_flux_mol_m2_s", "profiles_mol_m3", "x_m")
    with np.load(io.BytesIO(waveform.body), allow_pickle=False) as arrays:
        t, e, i, flux, profiles, x = (arrays[name] for name in names)
    species = manifest["metadata"]["species_ids"]
    if not (len(t) == len(e) == len(i) == len(flux)
            and profiles.shape == (len(t), len(species), len(x))
            and np.all(np.diff(t) > 0) and np.all(np.diff(x) > 0)):
        raise ValueError("unaligned plot arrays")
    profiles = np.swapaxes(profiles, 1, 2)

    def indices(n, count):
        return np.linspace(0, n - 1, min(n, count), dtype=int)

    branches = diagnostics["cv"]["branches"]
    extrema = [branch[name]["index"] for branch in branches for name in ("minimum", "maximum")]
    trace = np.unique(np.r_[indices(len(t), 256), extrema, branches[0]["end_index"],
                            np.argmin(flux), np.argmax(flux)])
    times = indices(len(t), 40)
    space = indices(len(x), 32)
    snapshots = np.unique(np.r_[0, branches[0]["end_index"], len(t) - 1])
    return {
        "configuration_sha256": cfg_hash, "result_sha256": result_hash,
        "policy": "Observed grid samples with endpoint, reversal and waveform-extremum retention",
        "species_ids": species,
        "traces": {"time_index": trace.tolist(), "time_s": t[trace].tolist(),
                   "potential_V": e[trace].tolist(), "current_A": i[trace].tolist(),
                   "reaction_flux_mol_m2_s": flux[trace].tolist()},
        "concentration": {"time_index": times.tolist(), "time_s": t[times].tolist(),
                          "space_index": space.tolist(), "x_m": x[space].tolist(),
                          "values_mol_m3": profiles[np.ix_(times, space)].tolist(),
                          "snapshot_time_index": snapshots.tolist(), "snapshot_time_s": t[snapshots].tolist(),
                          "snapshot_values_mol_m3": profiles[np.ix_(snapshots, space)].tolist()},
    }


def build_report(key, role, manifest, diagnostics, summary, summary_sha256, provenance, *,
                 uncertainty=None, comparison=None, plots=None):
    config_raw = manifest["metadata"]["configuration_json"]
    config_hash, result_hash = manifest["configuration_sha256"], manifest["result_sha256"]
    if (sha(config_raw.encode()) != config_hash or manifest["role"] != role
            or diagnostics["configuration_sha256"] != config_hash
            or diagnostics["result_sha256"] != result_hash
            or diagnostics["numerical"]["summary_sha256"] != summary_sha256
            or summary["status"] != "BOUNDED_INTEGRATION_PASS"):
        raise ValueError("report evidence binding differs")
    if uncertainty and (
        uncertainty["configuration_sha256"] != summary["configuration_sha256"]
        or not uncertainty.get("rows_sha256")
        or uncertainty["experimental_validity"] != "NOT_VALIDATED"
        or uncertainty["predictive_authorized"] is not False
    ):
        raise ValueError("uncertainty evidence binding differs")
    if comparison is not None:
        if (comparison["configuration_sha256"] != config_hash
                or comparison["result_sha256"] != result_hash
                or comparison["job_id"] != key or comparison["role"] != role
                or comparison["experimental_validity"] != "NOT_VALIDATED"
                or comparison["predictive_authorized"] is not False):
            raise ValueError("experimental evidence binding differs")
        branches = []
        for branch in comparison["branches"]:
            overlay = branch["overlay"]
            branches.append({
                **{name: value for name, value in branch.items() if name != "overlay"},
                "overlay_sha256": sha(canonical(overlay)),
                "overlay_sample_count": len(overlay["residual_A"]),
            })
        comparison = {**comparison, "branches": branches, "status": "SUPPLIED_COMPARISON"}
    config = json.loads(config_raw)
    thermo = diagnostics["thermodynamics"]
    profiles = diagnostics["transport"]
    ref = summary["refinement"]
    return {
        "schema_version": SCHEMA,
        "scope": "Stored synthetic CV evidence and declared comparisons",
        "qualification_status": GATE,
        **FLAGS,
        "provenance": {
            "job_id": key,
            "role": role,
            "configuration_sha256": config_hash,
            "reference_configuration_sha256": summary["configuration_sha256"],
            "result_sha256": result_hash,
            "qualification_summary_sha256": summary_sha256,
            "solver_model_version": config["model_version"],
            "producing_git_revision": summary.get("source_revision"),
            "reporting_source": provenance,
        },
        "model": {"equations": [{"name": name, "equation": value} for name, value in EQUATIONS],
                  "constants": {"faraday_C_mol": F, "gas_constant_J_mol_K": R},
                  "assumptions": config["assumptions"]},
        "configuration": config,
        "metrics": diagnostics["cv"],
        "interpretation": _reason(diagnostics),
        "plot_evidence": plots,
        "thermodynamics": {"convention": thermo["convention"],
                           "equilibrium_potential_V": series_summary(thermo["equilibrium_potential_V"]),
                           "overpotential_V": series_summary(thermo["overpotential_V"])},
        "kinetics": {name: series_summary(values) for name, values in diagnostics["kinetics"].items()
                     if name != "time_s"},
        "transport": [
            {**{name: value for name, value in species.items() if name != "surface_gradient_mol_m4"},
             "surface_gradient_mol_m4": series_summary(species["surface_gradient_mol_m4"])}
            for species in profiles
        ],
        "numerical_verification": {
            **diagnostics["numerical"], "stored_job_status": summary["status"],
            "baseline_parity": summary["baseline_parity"],
            "refinement_status": ref["status"],
            "solver_arrays": {
                name: {"shape": record["shape"], "units": record["units"],
                       "dtype": record["dtype"], "chunk_count": len(record["chunks"])}
                for name, record in manifest["arrays"].items()
            },
        },
        "parameter_provenance": {"estimated_path": summary["estimated_path"], "interval": summary["interval"]},
        "experimental_comparison": comparison or {"status": "NOT_PROVIDED"},
        "uncertainty": (
            {"status": "STORED_SYNTHETIC_STUDY", "role": "baseline", "evidence": uncertainty,
             "result_sha256": sha(canonical(uncertainty))}
            if uncertainty else {"status": "NOT_PROVIDED"}
        ),
        "applicability": diagnostics["applicability"],
        "limitations": list(LIMITATIONS) + (
            ["This historical job lacks a recorded producing Git revision."] if
            summary.get("source_revision") is None else []
        ),
    }


def render_pdf(report):
    """Render the result summary, numerical figures and evidence appendix."""
    from matplotlib import rc_context
    from matplotlib.backends.backend_pdf import PdfPages
    from matplotlib.figure import Figure

    metadata = {"Title": "PHYSIMESH Electrochemical Beta CV Report",
                "Creator": "PHYSIMESH local reporting", "CreationDate": None, "ModDate": None}
    prov = report["provenance"]
    numerical = report["numerical_verification"]
    metrics = report["metrics"]
    cover = [
        f"Job {prov['job_id']}  |  Role {prov['role']}", "",
        f"Scientific qualification {report['qualification_status']}",
        f"Experimental validity {report['experimental_validity']}",
        f"Predictive authorization {str(report['predictive_authorized']).lower()}", "",
        f"Configuration SHA-256 {prov['configuration_sha256']}",
        f"Result SHA-256 {prov['result_sha256']}",
        f"Report JSON SHA-256 {sha(canonical(report))}", "",
        f"Sampled peak separation (V)  {metrics['sampled_peak_separation_V']}",
        f"Sampled peak current ratio  {metrics['sampled_peak_current_ratio']}",
        f"Charge recovery ratio  {metrics['charge_recovery_ratio']}",
        f"Numerical job outcome  {numerical['stored_job_status']}", "",
        f"Experimental comparison  {report['experimental_comparison']['status']}",
        f"Uncertainty  {report['uncertainty']['status']}", "",
        "The appendix includes configuration, equations, metrics, numerical audits,",
        "interpretation and applicability limits. The JSON export includes figure samples.",
    ]
    plots = report["plot_evidence"]
    appendix_record = {**report, "plot_evidence": {
        "configuration_sha256": plots["configuration_sha256"], "result_sha256": plots["result_sha256"],
        "canonical_plot_sha256": sha(canonical(plots)), "policy": plots["policy"],
        "samples_location": "Report JSON plot_evidence field",
    }}
    appendix = json.dumps(appendix_record, indent=2, sort_keys=True, allow_nan=False).splitlines()
    lines = [part for original in appendix for part in
             (textwrap.wrap(original, width=100, replace_whitespace=False,
                            subsequent_indent="  ") or [""])]
    buffer = io.BytesIO()
    with PDF_LOCK, PdfPages(buffer, metadata=metadata) as pdf:
        entries = [lines[start:start+55] for start in range(0, len(lines), 55)]
        pages = [cover, *render_figures(plots, Figure), *entries]
        for number, page in enumerate(pages, 1):
            figure = page if isinstance(page, Figure) else Figure(figsize=(8.27, 11.69))
            title = "PHYSIMESH Scientific CV Report" if number == 1 else "Scientific evidence appendix"
            if not isinstance(page, Figure):
                figure.text(.075, .95, title, fontsize=17, weight="bold", color="#183348")
                figure.text(.075, .91, "\n".join(page), va="top", family="monospace",
                            size=7.8, linespacing=1.4, parse_math=False)
            figure.text(.075, .043, f"Electrochemical Beta 0.1   •   {number} / {len(pages)}",
                        size=8, color="#334b58")
            if number > 1 and not isinstance(page, Figure):
                # The JSON appendix is ASCII escaped. PDF core fonts preserve its
                # text without embedding a custom font and drawing each glyph.
                with rc_context({"pdf.use14corefonts": True}):
                    pdf.savefig(figure)
            else:
                pdf.savefig(figure)
    return buffer.getvalue()


def render_figures(plots, figure_type):
    traces = plots["traces"]
    field = plots["concentration"]
    waveform = figure_type(figsize=(8.27, 11.69))
    cv, flux = waveform.subplots(2, 1, gridspec_kw={"hspace": 0.40})
    waveform.suptitle("Voltammogram and reaction flux", fontsize=17, weight="bold")
    cv.plot(traces["potential_V"], traces["current_A"], color="#237395")
    cv.set(xlabel="Potential (V)", ylabel="Faradaic current (A)", title="Cyclic voltammogram")
    flux.plot(traces["time_s"], traces["reaction_flux_mol_m2_s"], color="#ab5730")
    flux.set(xlabel="Time (s)", ylabel="Net reduction flux (mol m⁻² s⁻¹)", title="Electrode reaction flux")
    waveform.text(.12, .07, "Lines connect retained solver samples. The initial state is prescribed.", fontsize=8)

    transport = figure_type(figsize=(8.27, 11.69), layout="constrained")
    axes = transport.subplots(len(plots["species_ids"]), 2, squeeze=False)
    transport.suptitle("Species concentration profiles and contours", fontsize=17, weight="bold")
    transport.set_layout_engine("constrained", rect=(0, .08, 1, .89))
    values = np.asarray(field["values_mol_m3"])
    snapshots = np.asarray(field["snapshot_values_mol_m3"])
    for n, (species, (profile, contour)) in enumerate(zip(plots["species_ids"], axes)):
        for at, row in zip(field["snapshot_time_s"], snapshots[:, :, n]):
            profile.plot(field["x_m"], row, label=f"t = {at:.4g} s")
        profile.legend(fontsize=7)
        profile.set(title=f"{species} profiles", xlabel="Position (m)", ylabel="Concentration (mol m⁻³)")
        concentration = values[:, :, n]
        shading = contour.pcolormesh(field["x_m"], field["time_s"], concentration, shading="nearest")
        if concentration.min() < concentration.max():
            levels = np.linspace(concentration.min(), concentration.max(), 7)[1:-1]
            contour.contour(field["x_m"], field["time_s"], concentration, levels=levels,
                            colors="#15263b", linewidths=.45)
        contour.set(title=f"{species} concentration", xlabel="Position (m)", ylabel="Time (s)")
        transport.colorbar(shading, ax=contour, label="mol m⁻³")
    transport.text(.10, .06, "Colours show retained grid samples. Contour lines interpolate between them.", fontsize=8)
    return waveform, transport


def attach(app):
    routes = {route.path: route.endpoint for route in app.routes if hasattr(route, "endpoint")}
    manifest = routes["/v1/jobs/{key}/solutions/{role}"]
    diagnostics = routes["/v1/jobs/{key}/diagnostics/{role}"]
    array_export = routes["/v1/jobs/{key}/export/{role}/{format}"]
    uncertainty_route = routes.get("/v1/uncertainty/jobs/{job}/result")
    provenance = reporting_source()

    def download(key, role, format, uncertainty_job_id, comparison=None):
        store = app.state.store
        try:
            with store.lock:
                row = store.get(key)
                if row["state"] != "succeeded":
                    raise HTTPException(409, "result unavailable")
                summary_raw = row["result"]
                if sha(summary_raw.encode()) != row["result_hash"]:
                    raise ValueError("summary checksum mismatch")
                summary = json.loads(summary_raw)
                uncertainty = None
                if uncertainty_job_id is not None:
                    if uncertainty_route is None:
                        raise HTTPException(404, "uncertainty endpoint unavailable")
                    uncertainty = uncertainty_route(uncertainty_job_id)
                    if uncertainty["configuration_sha256"] != summary["configuration_sha256"]:
                        raise HTTPException(422, "uncertainty configuration differs")
                bound_manifest = manifest(key, role)
                bound_diagnostics = diagnostics(key, role)
                plots = plot_evidence(array_export(key, role, "npz"), bound_manifest, bound_diagnostics)
                report = build_report(key, role, bound_manifest, bound_diagnostics, summary,
                                      row["result_hash"], provenance,
                                      uncertainty=uncertainty, comparison=comparison, plots=plots)
            json_bytes = canonical(report)
            payload = render_pdf(report) if format == "pdf" else json_bytes
        except HTTPException:
            raise
        except (KeyError, ValueError, TypeError, OSError) as error:
            raise HTTPException(503, "report evidence integrity failure") from error
        return Response(payload, media_type="application/pdf" if format == "pdf" else "application/json",
                        headers={"Content-Disposition": f'attachment; filename="physimesh-{role}-report.{format}"',
                                 "X-Report-SHA256": sha(payload),
                                 "X-Report-JSON-SHA256": sha(json_bytes),
                                 "X-Result-SHA256": report["provenance"]["result_sha256"]})

    @app.get("/v1/jobs/{key}/report/{role}/{format}")
    def report(key: str, role: Literal["baseline", "optimized"], format: Literal["json", "pdf"],
               uncertainty_job_id: str | None = None):
        return download(key, role, format, uncertainty_job_id)

    @app.post("/v1/jobs/{key}/report/{role}/{format}",
              openapi_extra={"requestBody": {"required": True, "content": {"application/json": {
                  "schema": _request_schema()}}}})
    async def report_with_comparison(key: str, role: Literal["baseline", "optimized"],
                                     format: Literal["json", "pdf"], request: Request,
                                     uncertainty_job_id: str | None = None):
        comparison = await compare_job(app, key, role, request)
        return await run_in_threadpool(download, key, role, format, uncertainty_job_id, comparison)

    return app
