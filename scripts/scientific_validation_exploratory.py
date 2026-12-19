"""Exploratory NMPI sensitivity, competing hypotheses, and Peng replays."""
import argparse
import copy
import csv
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from electrochem.model import area_m2, load_config, simulate
from electrochem.peaks import extract_peaks
from electrochem.verification import provenance
from scripts.scientific_validation import closure, digest, probe, write


def metrics(c, r):
    total = extract_peaks(r)
    faradaic = extract_peaks(r, current_key="faradaic_current_A")
    dt = np.diff(r["time_s"])
    i = r["faradaic_current_A"][1:]
    return {"total_peaks": total, "faradaic_peaks": faradaic,
            "faradaic_positive_charge_C": float(np.maximum(i, 0) @ dt),
            "faradaic_negative_charge_C": float(np.minimum(i, 0) @ dt),
            "final_loss_mol": float(r["chemical_loss_inventory_mol"][-1]),
            "max_abs_ohmic_drop_V": float(np.max(abs(r["interface_potential_V"] - r["potential_V"]))),
            "closure": closure(c, r) if r["total_inventory_mol"][0] > 0 else None}


def nmpi(out):
    folder = out / "nmpi"
    base = load_config(ROOT / "examples/nmpi_mvp02.yaml")
    base["numerics"].update(electrode_boundary="linear_face", grid_points=240, time_step_s=.025)
    variants = {}
    for label in ("reference", "EC_loss", "slow_transfer", "slow_exchange", "retention",
                  "narrow_window", "cathodic_background", "background_blank", "capacitive_current"):
        c = copy.deepcopy(base)
        c["name"] = f"NMPI illustrative {label}"
        if label == "EC_loss":
            c["electrolyte"]["chemical_loss_rate_s"] = .5
        elif label == "slow_transfer":
            c["electrode"]["electron_transfer_k0_m_s"] *= .01
        elif label == "slow_exchange":
            for edge in c["transport"]["exchange"]:
                edge["rate_s"] *= .01
        elif label == "retention":
            c["transport"]["environments"][2]["partition_reduced"] = 30.
        elif label == "narrow_window":
            c["cv"]["end_V"] = -1.48
        elif label in ("cathodic_background", "background_blank"):
            c["electrolyte"]["background"].update(cathodic_scale_A_m2=2., cathodic_onset_V=-1.55)
            if label == "background_blank":
                c["electrolyte"]["redox_concentration_M_total"] = 0.
        elif label == "capacitive_current":
            c["electrode"]["double_layer_capacitance_F_m2"] = .5
        variants[label] = c
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.4))
    rows = {}
    for label, c in variants.items():
        r = probe(folder / "hypotheses", label, c)
        rows[label] = metrics(c, r)
        for ax, key in zip(axes, ("current_A", "faradaic_current_A")):
            ax.plot(r["potential_V"], r[key]*1e6, label=label.replace("_", " "))
    for ax, title in zip(axes, ("Total current", "BV current only")):
        ax.set(xlabel="Applied potential (V)", ylabel="Current (µA)", title=title)
    axes[1].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(folder / "hypotheses.png", dpi=150)
    plt.close(fig)
    write(folder / "hypotheses.json", rows)

    # Each column is the local current response to one declared perturbation
    # unit. A 10 mV E0 perturbation is commensurate with a log(1.1) magnitude
    # perturbation by construction only. Physical prior distributions are absent.
    base["electrode"].update(kinetic_active_fraction=.8, double_layer_capacitance_F_m2=.1)
    base["electrolyte"]["chemical_loss_rate_s"] = .05
    base["numerics"].update(grid_points=180, time_step_s=.04)
    parameters = {
        "concentration": (("electrolyte", "nmpi_concentration_M_in_toluene"),),
        "k0": (("electrode", "electron_transfer_k0_m_s"),),
        "active_fraction": (("electrode", "kinetic_active_fraction"),),
        "formal_potential": (("redox", "formal_potential_V"),),
        "water_D": (("transport", "environments", 0, "diffusion_oxidized_m2_s"),
                    ("transport", "environments", 0, "diffusion_reduced_m2_s")),
        "NE_or_measured_kappa": (("electrolyte", "conductivity_S_m"),),
        "chemical_loss": (("electrolyte", "chemical_loss_rate_s"),),
        "water_oil_exchange": (("transport", "exchange", 0, "rate_s"),),
        "oil_Kox": (("transport", "environments", 1, "partition_oxidized"),),
        "interface_Kred": (("transport", "environments", 2, "partition_reduced"),),
        "Cdl": (("electrode", "double_layer_capacitance_F_m2"),),
    }
    blocks, rows = [], []
    step_metadata = {}
    for rate in (.025, .05, .1):
        base["cv"]["scan_rate_V_s"] = rate
        ref = probe(folder / "local" / f"rate_{rate:g}", "baseline", base)
        t = ref["time_s"]
        times = np.linspace(t[0], t[-1], 401)
        norm = float(np.linalg.norm(np.interp(times, t, ref["current_A"])))
        columns = []
        for name, paths in parameters.items():
            currents = []
            for side in (-1, 1):
                c = copy.deepcopy(base)
                changes = []
                for path in paths:
                    parent = c
                    for key in path[:-1]:
                        parent = parent[key]
                    key = path[-1]
                    original = parent[key]
                    parent[key] = original + side * .01 if name == "formal_potential" else original * 1.1**side
                    changes.append({"path": list(path), "original_value": original, "new_value": parent[key]})
                r = probe(folder / "local" / f"rate_{rate:g}", f"{name}_{side:+d}", c)
                currents.append(np.interp(times, r["time_s"], r["current_A"]))
                rows.append({"parameter": name, "direction": side, "scan_rate_V_s": rate,
                             "input_changes": changes, **metrics(c, r)})
            col = (currents[1] - currents[0]) / (2 * norm)
            columns.append(col)
            step_metadata[name] = {"paths": [list(p) for p in paths],
                                   "unit": "10 mV" if name == "formal_potential" else "log(1.1)"}
        blocks.append(np.column_stack(columns))
    combined = np.vstack(blocks)
    names = list(parameters)
    unique = combined[:, [j for j, x in enumerate(names) if x != "active_fraction"]]
    s = np.linalg.svd(combined, compute_uv=False)
    su = np.linalg.svd(unique, compute_uv=False)
    rank_floor = 1e-7 * s[0]
    d = float(np.linalg.norm(combined[:, names.index("k0")] - combined[:, names.index("active_fraction")]))
    np.savez_compressed(folder / "sensitivity_jacobian.npz", jacobian=combined, parameters=names,
                        scan_rates_V_s=[.025, .05, .1], samples_per_rate=401)
    write(folder / "sensitivity.json", {"source": provenance(), "records": rows, "steps": step_metadata,
           "parameter_order": names, "column_norms": dict(zip(names, np.linalg.norm(combined, axis=0).tolist())),
           "singular_values_single_rate_50": np.linalg.svd(blocks[1], compute_uv=False).tolist(),
           "singular_values_all_rates": s.tolist(), "singular_values_without_active_fraction": su.tolist(),
           "illustrative_relative_rank_floor": 1e-7, "resolved_rank_at_floor": int(np.count_nonzero(s > rank_floor)),
           "k0_minus_active_fraction_column_norm": d,
           "interpretation": "Local deterministic response, per-rate L2 scaling; no observation weights, confidence interval, fitted parameters or global identifiability."})
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(10.5, 4.5))
    ax.barh(names, np.linalg.norm(combined, axis=0))
    ax.set(xlabel="Normalized current change per perturbation unit")
    ax.set_xscale("log")
    bx.semilogy(np.arange(1, len(s)+1), s, "o-", label="Three rates")
    bx.semilogy(np.arange(1, len(su)+1), su, "x--", label="Without active fraction")
    bx.set(xlabel="Singular value index", ylabel="Singular value")
    bx.legend()
    fig.tight_layout()
    fig.savefig(folder / "sensitivity.png", dpi=150)
    plt.close(fig)
    print("NMPI", len(rows), "sensitivity simulations; rank", int(np.count_nonzero(s > rank_floor)), "/", len(s), flush=True)


def peng(out):
    folder = out / "peng"
    metadata = ROOT / "benchmarks/peng2021/reference.json"
    import json
    source = json.loads(metadata.read_text())
    rows = []
    for observed in source["records"]:
        case = observed["case"]
        path = ROOT / f"benchmarks/peng2021/case_{case}.json"
        config = load_config(path)
        c = copy.deepcopy(config)
        c["numerics"].update(grid_points=960, time_step_s=.05, electrode_boundary="linear_face")
        r = probe(folder, case, c)
        peaks = extract_peaks(r, potential_key="interface_potential_V")
        factor = 10 * area_m2(c["electrode"])
        predicted = {"anodic_peak_mA_cm2": peaks["anodic"]["current_A"] / factor,
                     "cathodic_peak_mA_cm2": peaks["cathodic"]["current_A"] / factor,
                     "separation_V": peaks["peak_separation_V"]}
        rows.append({"case": case, "replay_status": "BENCHMARK_COMPARED", "peak_status": peaks["status"],
                     "reference_config_sha256": digest(path),
                     "signed_errors": {k: None if v is None else v - observed[f"experimental_{k}"]
                                       for k, v in predicted.items()},
                     "observed": {k: observed[f"experimental_{k}"] for k in predicted},
                     "predicted": predicted, "mass_basis": c["electrolyte"]["composition_basis"],
                     "closure": closure(c,r)})
    write(folder / "summary.json", {"source": provenance(), "reference_sha256": digest(metadata),
          "records": rows, "classification": "CV-derived apparent D and assumed density; paper identity still unconfirmed by user. Peak-summary comparison only."})
    print("Peng peak benchmarks", len(rows), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["peng", "nmpi"])
    parser.add_argument("--output", type=Path, default=ROOT / "reports/scientific_validation")
    args = parser.parse_args()
    {"peng": peng, "nmpi": nmpi}[args.stage](args.output)
