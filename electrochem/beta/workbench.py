"""Local project and uncertainty panels for the existing Streamlit workbench."""
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path

import httpx
import pandas as pd

from ..frontend_client import Backend
from ..guided_input import eligible
from ..workbench_monitor import view

JOB_ID = re.compile(r"[0-9a-f]{32}")
CSV_LIMIT = 128 * 1024


def projects(action, name=None, data=None):
    path = Path(os.environ["PHYSIMESH_PROJECT_DB"])
    with closing(sqlite3.connect(path, timeout=2)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS projects (name TEXT PRIMARY KEY, raw TEXT NOT NULL, format TEXT NOT NULL, job TEXT)")
        if action == "list":
            return [row[0] for row in db.execute("SELECT name FROM projects ORDER BY name")]
        if not isinstance(name, str) or not name.strip() or len(name) > 80:
            raise ValueError("Project names must contain 1–80 characters.")
        if action == "open":
            return db.execute("SELECT raw,format,job FROM projects WHERE name=?", (name,)).fetchone()
        raw, form, job = data
        if len(raw.encode()) > 128 * 1024 or form not in ("json", "yaml", "text"):
            raise ValueError("Unsupported project input size or format.")
        if job is not None and not JOB_ID.fullmatch(job):
            raise ValueError("Invalid stored job identifier.")
        db.execute(
            "INSERT INTO projects VALUES (?,?,?,?) ON CONFLICT(name) DO UPDATE SET "
            "raw=excluded.raw, format=excluded.format, job=excluded.job",
            (name, raw, form, job),
        )


def project_panel(st):
    def reopen():
        raw, form, job = projects("open", st.session_state.beta_reopen)
        st.session_state.update(raw=raw, fmt=form, selected_job=job)
        if job:
            st.session_state.monitor_selection = job
        for key in ("review", "result_selection"):
            st.session_state.pop(key, None)

    with st.expander("Projects"):
        existing = projects("list")
        if existing:
            st.selectbox("Saved project", existing, key="beta_reopen")
            st.button("Reopen project", on_click=reopen)
        name = st.text_input("Project name", max_chars=80)
        if st.button("Save current project"):
            try:
                projects("save", name.strip(), (st.session_state.get("raw", ""),
                         st.session_state.get("fmt", "json"),
                         st.session_state.get("selected_job")))
                st.success("Project saved. Reopen it to review the inputs again.")
            except (sqlite3.Error, ValueError) as error:
                st.error(f"Project could not be saved. {error}")


def uncertainty_panel(st):
    prefix = "/v1/uncertainty"

    def backend():
        return Backend(os.environ["PHYSIMESH_API_TOKEN"], int(os.environ["PHYSIMESH_API_PORT"]))

    with st.expander("Sensitivity and uncertainty"):
        try:
            with backend() as api:
                policy = api.request("GET", prefix + "/execution-policy").json()
                st.caption("Hypothetical synthetic study. Completion preserves the open qualification verdict.")
                review = st.session_state.get("review")
                reference = api.reference()
                if (review and review[:2] == (st.session_state.raw, st.session_state.fmt)
                        and eligible(review[2], reference)):
                    with st.form("beta_study"):
                        study = st.selectbox("Study", list(policy["studies"]))
                        draws = st.selectbox("Base draws", [2, 4, 8, 16])
                        seed = st.number_input("Sampling seed", 0, 2**32 - 1, 979)
                        consent = st.checkbox("Authorize this exploratory study with the assumed synthetic inputs and request numerical qualification")
                        if st.form_submit_button("Submit uncertainty study"):
                            if not consent:
                                st.warning("Explicit consent is required.")
                            else:
                                request = dict(study=study, draws=draws, seed=seed, raw=reference["raw"],
                                               expected_sha256=reference["configuration_sha256"],
                                               expected_source_sha256=policy["source_sha256"],
                                               exploratory_consent=True, assumed_consent=True,
                                               qualification_consent=True)
                                result = api.request("POST", prefix + "/jobs", json=request).json()
                                st.session_state.beta_study_id = result["id"]
        except (httpx.HTTPError, KeyError, ValueError):
            st.error("The uncertainty submission service rejected the request or is unavailable.")
        key = st.text_input("Uncertainty job ID", key="beta_study_id", max_chars=32)
        if not JOB_ID.fullmatch(key):
            return

        @st.fragment(run_every=3)
        def study_status():
            try:
                with backend() as api:
                    url = f"{prefix}/jobs/{key}"
                    job = api.request("GET", url).json()
                    st.write(f"{job['state']} · {job['completed_evaluations']}/{job['total_evaluations']} evaluations")
                    if job["state"] in ("queued", "running") and st.button("Cancel uncertainty study"):
                        api.request("POST", url + "/cancel")
                        st.rerun(scope="fragment")
                    if job["state"] == "interrupted" and st.button("Resume uncertainty study"):
                        api.request("POST", url + "/resume")
                        st.rerun(scope="fragment")
                    if job["state"] == "succeeded" and st.button("Load uncertainty result"):
                        st.session_state.beta_study_display = key
                    if job["state"] == "succeeded" and key == st.session_state.get("beta_study_display"):
                        if st.session_state.get("beta_loaded_study", (None,))[0] != key:
                            response = api.request("GET", url + "/evidence")
                            st.session_state.beta_loaded_study = (key, response.content, response.json()["result"])
                        _, content, result = st.session_state.beta_loaded_study
                        st.json(result)
                        st.download_button("Download uncertainty evidence", content,
                                           f"{key}-uncertainty.json", "application/json")
            except (httpx.HTTPError, KeyError, ValueError):
                st.error("Uncertainty status or verified evidence is unavailable.")
        study_status()


def result_panels(st, api, key, role):
    comparison_key = f"comparison_result_{key}_{role}"
    series_state = f"diagnostic_result_{key}_{role}"
    with st.expander("Flux, surface concentration, inventory and conservation"):
        with st.form(f"series_{key}_{role}"):
            kind = st.selectbox("Numerical diagnostic", ["flux", "surface", "inventory", "conservation"])
            start = st.number_input("Diagnostic start sample", min_value=0, value=0, step=1)
            if st.form_submit_button("Plot diagnostic slice"):
                result = view(api, key, role, kind, start=start, count=100)
                st.session_state[series_state] = result
        result = st.session_state.get(series_state)
        if result:
            time = result["time"]["values"]
            species = result["species_ids"]
            for series in result["series"]:
                values = series["values"]
                if not values:
                    continue
                if isinstance(values[0], list):
                    labels = species if len(values[0]) == len(species) else range(1, len(values[0]) + 1)
                    data = pd.DataFrame(values, columns=[str(label) for label in labels])
                else:
                    data = pd.DataFrame({series["name"]: values})
                data["Time (s)"] = time
                st.caption(f"{series['name']} ({series['units']})")
                st.line_chart(data, x="Time (s)")
    with st.expander("Experimental comparison"):
        with st.form(f"comparison_{key}_{role}"):
            uploaded = st.file_uploader("Experimental waveform CSV", type=["csv"])
            dataset = st.text_input("Dataset identifier", max_chars=200)
            provenance = st.text_input("Experimental provenance", max_chars=500)
            reference = st.text_input("Reference electrode", max_chars=200)
            relationship = st.selectbox("Relationship to simulation inputs",
                                        ["unknown", "independent", "source_derived", "fitted"])
            potential = st.selectbox("Potential unit", ["V", "mV"])
            current = st.selectbox("Current unit", ["A", "mA", "uA", "nA", "A/m2", "A/cm2", "mA/cm2", "uA/cm2"])
            area = st.number_input("Experimental electrode area (cm², 0 if unavailable)",
                                   min_value=0.0, format="%.8g")
            rate = st.number_input("Experimental scan rate (V/s, 0 if unavailable)",
                                   min_value=0.0, format="%.8g")
            compare = st.form_submit_button("Compare experimental waveform")
        if compare:
            st.session_state.pop(comparison_key, None)
            if uploaded is None or uploaded.size > CSV_LIMIT:
                st.error("Choose a CSV file with at most 128 KiB.")
            else:
                try:
                    metadata = dict(dataset_id=dataset, provenance=provenance, reference_electrode=reference,
                                    relationship=relationship, potential_unit=potential, current_unit=current,
                                    electrode_area_cm2=area or None, scan_rate_V_s=rate or None)
                    submission = {"csv": uploaded.getvalue().decode("utf-8"), "metadata": metadata}
                    response = api.request("POST", f"/v1/jobs/{key}/experimental-comparison/{role}",
                                           json=submission)
                    st.session_state[comparison_key] = (submission, response.json())
                    st.session_state.pop(f"report_{key}_{role}_download", None)
                except (UnicodeError, httpx.HTTPError):
                    st.error("The comparison was rejected. Check units, provenance, scan and reference electrode.")
        if comparison_key in st.session_state:
            _, comparison = st.session_state[comparison_key]
            for branch in comparison["branches"]:
                overlay = pd.DataFrame(branch["overlay"])
                st.write(f"{branch['direction'].capitalize()} scan · RMSE {branch['rmse_A']:.4g} A")
                st.line_chart(overlay, x="potential_V", y=["experimental_current_A", "simulated_current_A"])
                st.json(branch["peak"], expanded=False)
            st.write(comparison["limitations"])
    with st.expander("Scientific interpretation and report"):
        report_key = f"report_{key}_{role}"
        if st.button("Load evidence-bound interpretation", key=report_key + "_reason"):
            st.session_state[report_key + "_reasoning"] = api.request(
                "GET", f"/v1/jobs/{key}/reasoning/{role}"
            ).json()
        if report_key + "_reasoning" in st.session_state:
            st.json(st.session_state[report_key + "_reasoning"])
        if st.button("Prepare scientific report", key=report_key):
            base = f"/v1/jobs/{key}/report/{role}"
            study_id = st.session_state.get("beta_study_display")
            params = {"uncertainty_job_id": study_id} if study_id else {}
            comparison = st.session_state.get(comparison_key)
            request = {"method": "POST", "json": comparison[0]} if comparison else {"method": "GET"}
            payload = {"json": request["json"]} if comparison else {}
            st.session_state[report_key + "_download"] = (
                bool(comparison),
                *(api.request(request["method"], base + "/" + form, params=params,
                              **payload).content for form in ("json", "pdf")),
            )
        downloads = st.session_state.get(report_key + "_download")
        if downloads:
            includes_comparison, *files = downloads
            if includes_comparison:
                st.caption("Report includes uploaded comparison")
            for index, form in enumerate(("json", "pdf")):
                st.download_button(f"Download scientific report ({form.upper()})", files[index],
                                   f"{key}-{role}.{form}", f"application/{form}", key=report_key + form)
