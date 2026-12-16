"""Browser editing and stored-result views for the authenticated generalized API."""
import json
import os
from pathlib import Path
import re

import altair as alt
import httpx
import numpy as np
import pandas as pd

from ..beta.workbench import projects
from ..frontend_client import Backend

PREFIX = "/v1/generalized"
JOB = re.compile("[0-9a-f]{32}")
PROJECT = "Generalized · "
EXAMPLES = Path(__file__).resolve().parents[2] / "examples" / "generalized"


def backend():
    return Backend(os.environ["PHYSIMESH_API_TOKEN"], int(os.environ["PHYSIMESH_API_PORT"]))


def restore(st, raw, job=None):
    st.session_state.generalized_raw = raw
    st.session_state.generalized_job = job or ""
    st.session_state.pop("generalized_estimate_consent", None)
    for key in ("generalized_review", "generalized_result", "generalized_reports"):
        st.session_state.pop(key, None)


def inputs(st):
    with st.expander("Electrolyte projects", expanded=True):
        saved = [name for name in projects("list") if name.startswith(PROJECT)]
        if saved:
            selected = st.selectbox("Saved electrolyte project", saved)

            def reopen():
                raw, _, job = projects("open", selected)
                restore(st, raw, job)

            st.button("Reopen electrolyte project", on_click=reopen)
        name = st.text_input("Electrolyte project name", max_chars=60)
        if st.button("Save electrolyte project"):
            if not name.strip():
                st.error("Enter a project name.")
            else:
                projects("save", PROJECT + name.strip(),
                         (st.session_state.get("generalized_raw", ""), "json",
                          st.session_state.get("generalized_job") or None))
                st.success("Electrolyte project saved.")
    variants = ("formal", "activity", "calculated-diffusivity")
    for col, variant in zip(st.columns(len(variants)), variants):
        example = (EXAMPLES / f"hypothetical-{variant}.json").read_text()
        label = variant.replace("-", " ")
        col.button(f"Load hypothetical {label} electrolyte", on_click=restore, args=(st, example))
    st.caption("Edit the structured request to supply species, conditions, reaction, units, and property evidence. Missing or incompatible inputs block execution.")
    raw = st.text_area("Electrolyte request JSON", height=330, key="generalized_raw")
    try:
        request_fields = json.loads(raw)
    except ValueError:
        request_fields = None
    has_estimates = isinstance(request_fields, dict) and bool(request_fields.get("stokes_einstein"))
    allow_estimates = has_estimates and st.checkbox(
        "Consent to exploratory use of eligible calculated diffusivity",
        help="This is a conditional physical estimate. Model discrepancy remains unknown.",
        key="generalized_estimate_consent",
    )
    if st.button("Review scientific authorization"):
        st.session_state.pop("generalized_review", None)
        try:
            document = json.loads(raw)
            if has_estimates:
                document["estimated_consent"] = allow_estimates
            with backend() as api:
                decision = api.request("POST", PREFIX + "/authorize", json=document, timeout=120).json()
            st.session_state.generalized_review = (raw, document, decision)
        except httpx.HTTPStatusError as error:
            st.error(error.response.json().get("detail", "Scientific authorization rejected"))
        except ValueError:
            st.error("Provide a complete structured JSON request.")
    review = st.session_state.get("generalized_review")
    if review and review[0] == raw and (not has_estimates or
                                       review[1].get("estimated_consent") == allow_estimates):
        _, request, decision = review
        st.write("Scientific authorization", decision["status"])
        st.json({key: value for key, value in decision.items() if key != "configuration_json"}, expanded=False)
        estimates = decision["numerical_setup"].get("estimated_properties")
        if estimates:
            st.subheader("Configuration-bound calculated diffusivity")
            st.caption("Evidence classification is estimated. The physical model discrepancy is unknown.")
            st.json(estimates)
        with st.expander("Normalized configuration and physical property evidence"):
            st.json(json.loads(decision["configuration_json"]))
        if st.button("Execute authorized electrolyte", type="primary"):
            payload = {**request, "expected_source_sha256": decision["source_sha256"],
                       "expected_configuration_sha256": decision["configuration_sha256"],
                       "expected_request_sha256": decision["scientific_request_sha256"]}
            try:
                with st.spinner("Checking authorization and recording the electrolyte job"), backend() as api:
                    job = api.request("POST", PREFIX + "/jobs", json=payload, timeout=120).json()
            except httpx.TimeoutException:
                st.error("The local service did not return a job ID in time. Retry this reviewed request to retrieve a job that was already queued.")
                return
            st.session_state.generalized_job = job["id"]
            st.session_state.pop("generalized_result", None)
            st.session_state.pop("generalized_reports", None)


def monitor(st, key):
    @st.fragment(run_every=3)
    def poll():
        if not JOB.fullmatch(key):
            return
        try:
            route = f"{PREFIX}/jobs/{key}"
            with backend() as api:
                status = api.request("GET", route).json()
                st.write("Electrolyte job state", status["state"])
                st.write(status["milestones"])
                if status.get("failure"):
                    st.error(status["failure"])
                if status["state"] in ("queued", "running") and st.button("Cancel electrolyte job"):
                    api.request("POST", route + "/cancel")
                    st.rerun(scope="fragment")
        except httpx.HTTPError:
            st.error("Stored job unavailable.")
    poll()


def plots(st, result):
    arrays = result["arrays"]
    sample_count = len(arrays["time_s"])
    peaks = [entry["index"] for entry in result["metrics"]["peaks"].values() if entry]
    selected = np.unique(np.r_[np.linspace(0, sample_count - 1, min(sample_count, 2000), dtype=int),
                               peaks, result["metrics"]["branches"][0]["end_index"]]).astype(int)
    frame = pd.DataFrame({name: np.asarray(arrays[name])[selected]
                          for name in ("time_s", "potential_V", "current_A")})
    for column, label in (("potential_V", "Potential (V)"), ("time_s", "Time (s)")):
        st.altair_chart(alt.Chart(frame).mark_line().encode(
            x=alt.X(f"{column}:Q", title=label), order="time_s:Q",
            y=alt.Y("current_A:Q", title="Current (A)", axis=alt.Axis(format=".2e")),
            tooltip=[column, "current_A"]), width="stretch")
    species = st.selectbox("Profile species", arrays["species_ids"])
    index = arrays["species_ids"].index(species)
    t = np.asarray(arrays["time_s"])
    x = np.asarray(arrays["x_m"])
    profile = np.asarray(arrays["profiles_mol_m3"])[:, index]
    rows = np.linspace(0, len(t)-1, min(len(t), 75), dtype=int)
    from matplotlib.figure import Figure
    figure = Figure(figsize=(7.2, 3.1))
    axis = figure.subplots()
    contour = axis.pcolormesh(t[rows], x, profile[rows].T, shading="nearest")
    axis.set(xlabel="Time (s)", ylabel="Distance (m)", title=f"{species} concentration")
    figure.colorbar(contour, label="mol m⁻³")
    st.pyplot(figure)
    snapshot = st.slider("Profile sample", 0, len(t)-1, len(t)-1)
    st.line_chart(pd.DataFrame({"Distance (m)": x, "Concentration (mol/m³)": profile[snapshot]}),
                  x="Distance (m)")
    view = st.selectbox("Stored diagnostic", ["reaction_flux_mol_m2_s", "surface_mol_m3",
                                             "inventory_mol", "balance_residual_mol",
                                             "equilibrium_potential_V", "overpotential_V"])
    data = arrays.get(view, result["thermodynamics"].get(view))
    if isinstance(data[0], list):
        data = pd.DataFrame(data, columns=arrays["species_ids"])
    else:
        data = pd.DataFrame({view: data})
    data["Time (s)"] = t
    st.line_chart(data, x="Time (s)")


def results(st, key):
    from .report import interpretation
    route = f"{PREFIX}/jobs/{key}"
    if st.button("Open stored electrolyte results"):
        with backend() as api:
            envelope = api.request("GET", route + "/result").json()
        st.session_state.generalized_result = (key, envelope)
    state = st.session_state.get("generalized_result")
    if not state or state[0] != key:
        return
    result = state[1]["result"]
    st.header("Scientific results")
    st.write(result["status"], result["verification"]["status"])
    if result["status"] != "EXECUTED_EXPLORATORY":
        st.json(result["verification"])
        return
    plots(st, result)
    with st.expander("Verification, metrics and interpretation"):
        st.json(result["metrics"], expanded=False)
        st.json(result["verification"], expanded=False)
        st.json(interpretation(result), expanded=False)
    with st.expander("Experimental comparison and downloads"):
        uploaded = st.file_uploader("Compatible experimental CSV", type=["csv"])
        metadata = st.text_area("Experimental metadata JSON", height=100)
        if st.button("Prepare generalized reports"):
            submission = None
            if uploaded:
                if uploaded.size > 128 * 1024:
                    st.error("The supported CSV limit is 128 KiB.")
                    return
                submission = {"csv": uploaded.getvalue().decode(), "metadata": json.loads(metadata)}
            with backend() as api:
                request = {"json": submission} if submission else {}
                st.session_state.generalized_reports = (key, {
                    kind: api.request("POST" if submission else "GET", route + "/report/" + kind,
                                      timeout=120, **request).content for kind in ("json", "pdf")})
        reports = st.session_state.get("generalized_reports")
        if reports and reports[0] == key:
            for kind, content in reports[1].items():
                st.download_button(f"Download generalized {kind.upper()} report", content,
                                   f"{key}.{kind}", f"application/{kind}")


def panel(st):
    st.header("Generalized electrolyte research")
    st.caption("Supported execution uses a homogeneous planar single redox pair. Generalized uncertainty remains disabled.")
    try:
        inputs(st)
        with st.expander("Physical property screening"):
            st.caption("Supply a versioned registry model and its structured dependencies. Screening does not authorize a solver property.")
            screening = st.text_area("Property screening JSON", height=120)
            if st.button("Calculate property screen"):
                with backend() as api:
                    response = api.request("POST", PREFIX + "/property-screening", json=json.loads(screening))
                st.json(response.json())
        key = st.text_input("Generalized job ID", key="generalized_job", max_chars=32)
        monitor(st, key)
        if JOB.fullmatch(key):
            results(st, key)
    except (httpx.HTTPError, OSError, ValueError, KeyError):
        st.error("The local service rejected the request or a scientific input is invalid.")
