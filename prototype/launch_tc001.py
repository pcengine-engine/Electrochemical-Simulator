"""Launch the existing PHYSIMESH workbench with the TC001 inputs."""
import runpy
import sys
from pathlib import Path

import streamlit as st

repo = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo))
from electrochem.model import load_config
from electrochem.peaks import quantities

if "config" not in st.session_state:
    config = load_config(repo / "benchmarks/borah2021/configs/ME2_100mV_s.json")
    config["redox"].update(oxidized_charge=1, reduced_charge=0)
    st.session_state.config = config
    st.session_state["0_Recipe basis"] = "mass_fraction"
    st.session_state["0_verification_cycle_3"] = 3

runpy.run_path(str(repo / "app.py"), run_name="__main__")

with st.sidebar:
    st.caption("Preview initialized with TC001 · ME2 · 100 mV/s")
    if "run" in st.session_state:
        result, resolved, _ = st.session_state["run"]
        selected = resolved["cv"]["cycles"]
        metrics, peak = quantities(result, cycle_index=selected)
        st.markdown(f"**Cycle {selected} · latest simulation**")
        if peak["status"] == "RESOLVED":
            st.metric("Oxidation peak", f"{metrics['anodic_peak_A'] * 1e6:+.3f} µA")
            st.metric("Reduction peak", f"{metrics['cathodic_peak_A'] * 1e6:+.3f} µA")
            st.metric("Peak separation", f"{metrics['peak_separation_V'] * 1000:.3f} mV")
