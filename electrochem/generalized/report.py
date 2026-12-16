"""Generalized reports and comparison over authenticated verified snapshots."""
from hashlib import sha256
from io import BytesIO
import json
from typing import Literal

from fastapi import HTTPException, Request, Response
import numpy as np
from starlette.concurrency import run_in_threadpool

from ..activity_cv import VERSION as ACTIVITY
from ..beta.comparison import ExperimentalSubmission, compare_csv
from ..beta.report import EQUATIONS, canonical, plot_evidence, render_pdf, reporting_source, series_summary
from ..microemulsion.policy import ROUTES as MICROEMULSION_ROUTES
from .api import checked, read_request, result_for
from .execution import FLAGS, ROUTES, si


def interpretation(result):
    return {
        "current_sign": {"equation": "I = -nFA r",
                         "cathodic_peak": result["metrics"]["peaks"]["cathodic"],
                         "anodic_peak": result["metrics"]["peaks"]["anodic"],
                         "applicability": "Prescribed planar single-pair Faradaic transport"},
        "charge_recovery": {"equation": "Q_anodic / abs(Q_cathodic)",
                            "value": result["metrics"]["charge_recovery_ratio"],
                            "applicability": "Piecewise-linear integral of sampled Faradaic current"},
        "numerical_reliability": result["verification"]["status"],
        "unresolved": ["Experimental reversibility and stability", "Model discrepancy",
                       "Rate-controlling mechanism and experimental transport regime"],
    }


def build_report(key, envelope, fingerprint, *, comparison=None, source=None):
    result = envelope["result"]
    authorization = envelope["authorization"]
    config = json.loads(authorization["configuration_json"])
    arrays = result["arrays"]
    cfg_hash = envelope["configuration_sha256"]
    if (sha256(authorization["configuration_json"].encode()).hexdigest() != cfg_hash
            or result["configuration_sha256"] != cfg_hash):
        raise ValueError("Generalized report configuration binding differs")
    if result["status"] != "EXECUTED_EXPLORATORY":
        raise HTTPException(409, "Physical verification failed")
    headers = {"X-Result-SHA256": fingerprint, "X-Configuration-SHA256": cfg_hash}
    names = ("time_s", "potential_V", "current_A", "reaction_flux_mol_m2_s", "profiles_mol_m3", "x_m")
    with BytesIO() as stream:
        np.savez(stream, **{name: np.asarray(arrays[name]) for name in names})
        waveform = Response(stream.getvalue(), headers=headers)
    manifest = {"result_sha256": fingerprint, "configuration_sha256": cfg_hash,
                "metadata": {"species_ids": arrays["species_ids"]}}
    plots = plot_evidence(waveform, manifest, {"cv": result["metrics"]})
    equations = dict(EQUATIONS)
    microemulsion = result["route"] in MICROEMULSION_ROUTES
    if microemulsion:
        equations.update({
            "Phase conservation": "y_p = epsilon_p c_p; dy_p/dt = diffusion + exchange + electrode source",
            "Oil/water partition": "K = c_o / c_w at equilibrium; transfer w to o = k_w (c_w - c_o/K)",
            "Interfacial area and droplet film": "a = 3 epsilon_d/r for each bin; internal resistance uses r/(5 D_d) on its phase concentration basis",
        })
    if authorization["numerical_setup"].get("estimated_properties"):
        equations["Conditional Stokes–Einstein diffusivity"] = (
            "D = k_B T / (6 pi eta r_h) for the declared ideal dilute-tracer domain. "
            "The stated interval propagates dependency bounds; physical model discrepancy is unknown.")
    if result["route"] == ACTIVITY:
        equations.pop("Concentration Butler-Volmer")
        equations.pop("Formal-potential convention")
        equations["Constant-activity Butler-Volmer"] = (
            "r = k0[gamma_O c_O,s exp(-alpha beta eta) - gamma_R c_R,s exp((1-alpha) beta eta)]")
        equations["Standard-potential convention"] = "eta = E - E0; beta = nF/(RT)"
        equations["Surface equilibrium diagnostic"] = "E_eq = E0 + ln(a_O,s/a_R,s)/beta"
    return {
        "schema_version": "microemulsion.cv.report.1" if microemulsion else "generalized.cv.report.1",
        "qualification_status": "QUALIFICATION_OPEN", **FLAGS,
        "provenance": {"job_id": key, "role": "generalized", "configuration_sha256": cfg_hash,
                       "result_sha256": fingerprint, "producing_source_sha256": envelope["source_sha256"],
                       "reporting_source": source or reporting_source()},
        "authorization": authorization, "configuration": config, "model": equations,
        "metrics": result["metrics"], "plot_evidence": plots,
        "numerical_verification": {"stored_job_status": result["status"], **result["verification"]},
        "thermodynamics": {name: series_summary(values) for name, values in result["thermodynamics"].items()
                           if isinstance(values, list)},
        "transport": result["transport"], "interpretation": interpretation(result),
        **({"morphology": result["morphology"], "scientific_applicability": result["scientific_applicability"],
            "phase_summary": {"names": arrays["phase_names"],
                              "initial_inventory_mol": arrays["phase_inventory_mol"][0],
                              "final_inventory_mol": arrays["phase_inventory_mol"][-1],
                              "peak_integrated_exchange_mol_s": np.max(
                                  np.abs(arrays["integrated_interphase_rate_mol_s"]), axis=0).tolist(),
                              "full_arrays": "Evidence JSON"}} if microemulsion else {}),
        "experimental_comparison": comparison or {"status": "NOT_PROVIDED"},
        "uncertainty": {"status": "NOT_AUTHORIZED_FOR_GENERALIZED_CONFIGURATIONS"},
        "limitations": ["Exploratory finite-domain calculation with the author-declared evidence",
                        "Independent experimental validation remains unresolved",
                        "A refinement screen has a limited numerical scope"],
    }


def compare(envelope, fingerprint, submitted):
    result = envelope["result"]
    if result["route"] in MICROEMULSION_ROUTES:
        raise HTTPException(422, "Experimental comparison is outside the microemulsion policy")
    cfg = ROUTES[result["route"]][0].from_json(envelope["authorization"]["configuration_json"])
    arrays = result["arrays"]
    try:
        return {"status": "SUPPLIED_COMPARISON", **compare_csv(
            submitted.csv, submitted.metadata, potential_V=arrays["potential_V"],
            current_A=arrays["current_A"], reference_electrode=cfg.reaction.reference_electrode,
            electrode_area_cm2=si(cfg.area) * 1e4, scan_rate_V_s=si(cfg.scan_rate),
            result_sha256=fingerprint)}
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


def attach(app):
    source = reporting_source()

    def download(key, format, submission=None):
        envelope, fingerprint = result_for(app.state.store, key)
        comparison = compare(envelope, fingerprint, submission) if submission is not None else None
        report = build_report(key, envelope, fingerprint, comparison=comparison, source=source)
        content = canonical(report) if format == "json" else render_pdf(report)
        return Response(content, media_type=f"application/{format}",
                        headers={"X-Report-SHA256": sha256(content).hexdigest(),
                                 "X-Result-SHA256": fingerprint,
                                 "Content-Disposition": f'attachment; filename="generalized-cv.{format}"'})

    @app.get("/v1/generalized/jobs/{key}/report/{format}")
    def report(key: str, format: Literal["json", "pdf"]):
        return checked(lambda: download(key, format))

    @app.post("/v1/generalized/jobs/{key}/report/{format}")
    async def report_with_comparison(key: str, format: Literal["json", "pdf"], request: Request):
        submission = await read_request(request, ExperimentalSubmission)
        return await run_in_threadpool(lambda: checked(lambda: download(key, format, submission)))
