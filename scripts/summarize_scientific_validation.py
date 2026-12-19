"""Generate a source-linked audit summary from completed, independently saved runs."""
import argparse
import csv
import json
import platform
import subprocess
import sys
from collections import Counter
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.complete_verification_archive import digest_file


def read(path):
    return json.loads(path.read_text())


def write(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def git(*argv):
    return subprocess.check_output(["git", *argv], cwd=ROOT, text=True).strip()


def summary(out):
    rows = read(out / "borah_summary.json")
    runs = [read(out / f"borah/{r['case']}_{r['scan_rate_mV_s']}mV_s/run.json") for r in rows]
    mass = max(r["closure"]["mass_relative_max"] for r in rows)
    charge = max(r["closure"]["redox_charge_relative_max"] for r in rows)
    face = max(r["closure"]["sampled_face_concentration_max_abs_mol_m3"] for r in rows)
    bv = max(r["closure"]["direct_BV_normalized_max"] for r in rows)
    if len(rows) != 18:
        raise ValueError("The audit requires exactly 18 literature cases.")
    names = ("anodic_peak_A", "cathodic_peak_A", "anodic_potential_V", "cathodic_potential_V", "peak_separation_V")
    cases = {}
    with (out / "borah_metrics.csv").open("w", newline="") as f:
        header = ["case", "rate_mV_s", "numerical_status", "waveform_RMSE_uA"]
        for key in names:
            header.extend([f"predicted_{key}", f"digitized_{key}", f"signed_error_{key}"])
        header.extend(["anodic_magnitude_error_pct", "cathodic_magnitude_error_pct",
                       "predicted_total_net_charge_C", "predicted_faradaic_net_charge_C", "figure_path_net_charge_estimate_C"])
        writer = csv.writer(f)
        writer.writerow(header)
        for r in rows:
            e, q = r["peak_errors"], r["charges"]
            rmse = r["waveform"]["combined_sample_RMSE_A"] * 1e6
            writer.writerow([r["case"], r["scan_rate_mV_s"], r["status"], rmse]
                            + [e[key][kind] for key in names for kind in ("predicted", "figure", "difference")]
                            + [e[key]["magnitude_error_percent"] for key in names[:2]]
                            + [q[key]["net_C"] for key in ("current_A", "faradaic_current_A", "figure_path_estimate")])
            cases.setdefault(r["case"], []).append((r, rmse))

    plot, axes = plt.subplots(1, 3, figsize=(12.0, 3.8))
    by_case = {}
    for case, rr in cases.items():
        rates = [r["scan_rate_mV_s"] for r, _ in rr]
        rmses = [x for _, x in rr]
        e = [r["peak_errors"] for r, _ in rr]
        axes[0].semilogx(rates, rmses, "o-", label=case)
        axes[1].semilogx(rates, [d["anodic_peak_A"]["magnitude_error_percent"] for d in e], "o-", label=case)
        axes[2].semilogx(rates, [d["peak_separation_V"]["difference"]*1000 for d in e], "o-", label=case)
        by_case[case] = {"RMSE_uA_range": [min(rmses), max(rmses)],
                         "anodic_magnitude_error_percent_range": [min(d["anodic_peak_A"]["magnitude_error_percent"] for d in e),
                                                                    max(d["anodic_peak_A"]["magnitude_error_percent"] for d in e)],
                         "peak_separation_error_mV_range": [min(d["peak_separation_V"]["difference"]*1000 for d in e),
                                                            max(d["peak_separation_V"]["difference"]*1000 for d in e)]}
    for ax, label in zip(axes, ("Waveform RMSE (µA)", "Anodic magnitude error (%)", "Peak separation error (mV)")):
        ax.set(xlabel="Scan rate (mV/s)", ylabel=label)
        if ax != axes[0]:
            ax.axhline(0, color="gray", lw=.6)
    axes[0].legend()
    plot.suptitle("Borah Figure 2 literature reconstruction discrepancies")
    plot.tight_layout()
    plot.savefig(out / "borah_errors_by_scan_rate.png", dpi=180)
    plt.close(plot)

    result = {
        "borah_final_statuses": dict(Counter(x["status"] for x in rows)),
        "borah_base_statuses": dict(Counter(x["base_status"] for x in rows)),
        "independent_closure_maxima": {"mass_relative": mass, "redox_charge_relative": charge,
                                       "face_concentration_mol_m3": face, "direct_BV_normalized": bv},
        "spatial_peak_current_max_gci_relative": max(x["spatial_qois"][key]["gci_relative"]
                                                     for x in rows for key in names[:2]),
        "spatial_full_waveform_max_gci_relative": max(x["spatial_full_curve"]["gci_relative"] for x in rows),
        "temporal_peak_current_max_gci_relative": max(s["temporal"]["qois"][key]["gci_relative"]
                                                       for s in runs for key in names[:2]),
        "temporal_full_waveform_max_gci_relative": max(s["temporal"]["full_curve"]["gci_relative"] for s in runs),
        "domain_full_waveform_max_L2": max(d["full_curve_relative_L2"] for s in runs for d in s["domain"]["comparisons"]),
        "domain_peak_current_max_relative_difference": max(d["qois"][key]["difference"]
                                                           for s in runs for d in s["domain"]["comparisons"]
                                                           for key in names[:2]),
        "maximum_spatial_peak_potential_gci_V": max(x["spatial_qois"][key]["gci_absolute"]
                                                   for x in rows for key in names[2:4]),
        "maximum_temporal_peak_potential_gci_V": max(s["temporal"]["qois"][key]["gci_absolute"]
                                                    for s in runs for key in names[2:4]),
        "borah_figure_comparison_by_case": by_case,
        "nonzero_Ru_Cdl_status": read(out / "nonzero_ir_convergence/run.json")["status"],
        "held_out_experimental_datasets": 0,
        "experimental_validation": "NOT_ESTABLISHED",
    }
    write(out / "qualification_metrics.json", result)
    print(json.dumps(result, indent=2))


def preserve(out):
    checks = []
    for folder in ("independent_review", "complete_verification"):
        path = ROOT / f"reports/mvp03_alpha/{folder}/result_manifest.json"
        rows = read(path)
        failures = []
        for r in rows:
            p = ROOT / r["path"]
            if not p.is_file() or p.stat().st_size != r["bytes"] or digest_file(p) != r["sha256"]:
                failures.append(r["path"])
        checks.append({"manifest": str(path.relative_to(ROOT)), "manifest_sha256": digest_file(path),
                       "entries_checked": len(rows), "failures": failures})
    b = git("rev-parse", "a5028e5002d386bedcc8a039a92312012f2302d5")
    latest = "8477e3fe6df271d16c0d14f77da9c681c15c03bd"
    write(out / "repository_provenance.json", {
        "branch": git("branch", "--show-current"),
        "remote": git("remote", "-v") or None,
        "baseline_handoff_commit": b,
        "checkout_at_start": latest,
        "tested_frontend_revision": (out / "final_tested_revision.txt").read_text().strip(),
        "report_generation_revision": git("rev-parse", "HEAD"),
        "solver_source_matches_checkout_at_start": git("diff", latest, "--", "electrochem") == "",
        "app_sha256": digest_file(ROOT / "app.py"),
        "lock_sha256": digest_file(ROOT / "requirements-lock.txt"),
        "platform": platform.platform(), "python": platform.python_version(),
        "clean_venv_in_run": sys.prefix,
        "handoff_comparison_stat": git("diff", "--stat", b, latest, "--", ":!reports").splitlines(),
        "prior_output_verification": checks,
    })
    print("Previous manifest rows checked:", [c["entries_checked"] for c in checks])
    if any(c["failures"] for c in checks):
        raise ValueError("A previous evidence manifest differs. See repository_provenance.json.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode", choices=["metrics", "preservation"])
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    {"metrics": summary, "preservation": preserve}[args.mode](args.output)
