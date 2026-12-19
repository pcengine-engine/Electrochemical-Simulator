"""Fresh, fixed-physics scientific audit. Run from this repository with --help."""
import argparse
import copy
import csv
import hashlib
import json
import os
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from electrochem.constitutive import (
    effective_conductivity, equilibrium_distribution, equilibrium_effective_diffusion,
    transfer_partition_coefficient,
)
from electrochem.convergence import richardson
from electrochem.model import F, R, area_m2, concentration_molm3, load_config, simulate
from electrochem.peaks import cycle_bounds, extract_peaks, quantities
from electrochem.registry import save_registry
from electrochem.verification import (
    VerificationPolicy, VerificationRunner, certificate_status, provenance, run_record,
)
from scripts.qualify_borah_benchmarks import CASES, RATES, observed_peaks
from scripts.refine_borah_spatial import coarse_side_estimates

OUTPUT = ROOT / "reports/scientific_validation"
TRACE = (
    "time_s", "potential_V", "interface_potential_V", "current_A", "faradaic_current_A",
    "background_current_A", "capacitive_current_A", "total_inventory_mol",
    "reduced_inventory_mol", "chemical_loss_inventory_mol",
)


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_result(path, result, full=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    keys = result if full else TRACE
    np.savez_compressed(path, **{k: np.asarray(result[k]) for k in keys})


def probe(folder, name, config):
    r = simulate(config)
    save_result(folder / name / "result.npz", r, full=True)
    write(folder / name / "request.json", {"provenance": provenance(), "configuration": config})
    return r


def closure(config, r):
    """Recompute integrated balances and face equations from exported states."""
    t = r["time_s"]
    area = area_m2(config["electrode"])
    nF = config["redox"]["electrons"] * F
    initial = r["total_inventory_mol"][0]
    loss = r["chemical_loss_inventory_mol"]
    flux = -r["faradaic_current_A"] / (nF * area)
    red = r["reduced_inventory_mol"]
    expected_charge = np.cumsum(np.r_[0., flux[1:] * area * np.diff(t)])
    phases = config["transport"]["environments"]
    active = next(i for i, p in enumerate(phases) if p["name"] == config["transport"]["electrode_environment"])
    p = phases[active]
    epsilon = p["fraction"]
    dx = config["cell"]["diffusion_domain_um"] * 1e-6 / config["numerics"]["grid_points"]
    ids = np.searchsorted(t, r["profile_time_s"])[1:]
    face = np.column_stack((r["surface_oxidized_mol_m3"][ids], r["surface_reduced_mol_m3"][ids]))
    center = r["phase_profiles"][1:, 0, active, :]
    reconstructed = center + (dx / (2 * epsilon)) * flux[ids, None] * np.array(
        [-1 / p["diffusion_oxidized_m2_s"], 1 / p["diffusion_reduced_m2_s"]]
    )
    el, rd = config["electrode"], config["redox"]
    eta = r["interface_potential_V"][1:] - rd["formal_potential_V"]
    over = nF * eta / (R * config["electrolyte"]["temperature_K"])
    k0 = el["electron_transfer_k0_m_s"] * el.get("kinetic_active_fraction", 1)
    alpha = el.get("transfer_coefficient", .5)
    ka = k0 * np.exp(-alpha * over) * r["surface_oxidized_mol_m3"][1:]
    kb = k0 * np.exp((1 - alpha) * over) * r["surface_reduced_mol_m3"][1:]
    return {
        "sampled_face_concentration_max_abs_mol_m3": float(np.max(abs(face - reconstructed))),
        "mass_relative_max": float(np.max(abs(r["total_inventory_mol"] + loss - initial)) / initial),
        "redox_charge_relative_max": float(np.max(abs(expected_charge - (red - red[0]) - loss)) / initial),
        "direct_BV_normalized_max": float(np.max(abs(flux[1:] - ka + kb) /
                                                np.maximum(abs(ka) + abs(kb), 1e-30))),
        "positivity_corrections": int(r["roundoff_correction_count"].sum()),
    }


def equations(out):
    folder = out / "analytical"
    base = load_config(ROOT / "examples/mvp03_alpha.yaml")
    result = {}
    # Fast kinetics, equal diffusivity, planar semi-infinite reversible limit.
    rows = []
    for label, D, speed in (("D_half", 5e-10, .1), ("base", 1e-9, .1),
                            ("D_double", 2e-9, .1), ("scan_half", 1e-9, .05),
                            ("scan_double", 1e-9, .2)):
        c = copy.deepcopy(base)
        c["cv"]["scan_rate_V_s"] = speed
        c["cell"]["diffusion_domain_um"] = 8e6 * np.sqrt(D / speed)
        c["numerics"].update(grid_points=480, time_step_s=.0002 / speed)
        for species in ("oxidized", "reduced"):
            c["transport"]["environments"][0][f"diffusion_{species}_m2_s"] = D
            c["redox"][f"diffusion_{species}_m2_s"] = D
        r = probe(folder, label, c)
        q, peaks = quantities(r)
        ref = .4463 * F * area_m2(c["electrode"]) * concentration_molm3(c["electrolyte"]) * np.sqrt(F * D * speed / (R * c["electrolyte"]["temperature_K"]))
        rows.append({"label": label, "D": D, "scan_V_s": speed, "reference_A": float(ref),
                     "cathodic_ratio": abs(q["cathodic_peak_A"]) / ref,
                     "separation_V": q["peak_separation_V"], "peak_status": peaks["status"],
                     "closure": closure(c, r)})
    Esep = 2.218 * R * base["electrolyte"]["temperature_K"] / F
    result["reversible"] = {
        "benchmarks": rows, "ideal_separation_V": Esep,
        "passed": all(x["peak_status"] == "RESOLVED" and abs(x["cathodic_ratio"] - 1) < .03
                      and abs(x["separation_V"] - Esep) < .003 for x in rows),
        "limits": "Existing theoretical probes use 3% peak-current and 3 mV separation tolerances.",
    }
    c = copy.deepcopy(base)
    c["cv"].update(start_V=-.38, vertex_V=-.380001, end_V=-.38, scan_rate_V_s=2e-7)
    c["cell"]["diffusion_domain_um"] = 800.
    c["numerics"].update(grid_points=480, time_step_s=.01)
    r = probe(folder, "cottrell", c)
    t = r["time_s"]
    selected = (t >= .5) & (t <= 8.)
    target = F * area_m2(c["electrode"]) * concentration_molm3(c["electrolyte"]) * np.sqrt(1e-9 / (np.pi * t[selected]))
    relative = np.linalg.norm(-r["faradaic_current_A"][selected] - target) / np.linalg.norm(target)
    result["cottrell"] = {"window_s": [.5, 8.], "relative_L2": float(relative), "passed": bool(relative < .03)}

    # Spatially uniform reduced species in two phases. Suppress the boundary
    # oxidation by polarizing well negative of E0. Vary loss independently.
    c = copy.deepcopy(base)
    c["electrolyte"]["chemical_loss_rate_s"] = .31
    c["redox"].update(initial_state="reduced", initial_reduced_fraction=1.)
    c["cv"].update(start_V=-.85, vertex_V=-.9, end_V=-.85, scan_rate_V_s=.02)
    c["numerics"].update(grid_points=60, time_step_s=.05)
    c["transport"]["environments"][0]["fraction"] = .7
    c["transport"]["environments"].append(dict(c["transport"]["environments"][0],
                                                name="secondary", fraction=.3, partition_reduced=4.))
    c["transport"]["exchange"] = [{"from": "bulk", "to": "secondary", "rate_s": .8}]
    r = probe(folder, "exchange_loss", c)
    dt = np.diff(r["time_s"])
    expected = r["reduced_inventory_mol"][0] * np.r_[1., np.cumprod(1 / (1 + .31 * dt))]
    inv_error = np.max(abs(r["reduced_inventory_mol"] - expected)) / expected[0]
    p_error = np.max(abs(r["phase_profiles"][:, :, 1, 1] - 4 * r["phase_profiles"][:, :, 0, 1]))
    balances = closure(c, r)
    result["exchange_loss"] = {
        "max_discrete_decay_error_relative": float(inv_error), "max_K4_error_mol_m3": float(p_error),
        "max_continuous_decay_difference_relative": float(np.max(abs(expected / expected[0] - np.exp(-.31*r["time_s"])))),
        "closure": balances, "passed": bool(inv_error < 1e-8 and p_error < 1e-8 and
        max(balances["mass_relative_max"], balances["redox_charge_relative_max"]) <= 1e-6),
    }

    # Independent RC recurrence driven by the same sampled ramp. No analyte or
    # background, so the only current is the derivative of the capacitor charge.
    c = copy.deepcopy(base)
    c["electrolyte"].update(redox_concentration_M=0., conductivity_model={
        "mode": "nernst_einstein",
        "ions": [{"charge": q, "diffusion_m2_s": 2e-9, "concentration_mol_m3": 100.} for q in (-1, 1)],
        "conducting_fraction": .7, "tortuosity": 1.5, "correlation_factor": .8,
    })
    c["cell"]["resistance_mode"] = "conductivity"
    c["electrode"]["double_layer_capacitance_F_m2"] = .8
    c["numerics"]["time_step_s"] = .002
    r = probe(folder, "NE_RC", c)
    kappa = F**2 * 4e-7 / (R * c["electrolyte"]["temperature_K"]) * .8 * .7 / 1.5
    area = area_m2(c["electrode"])
    resistance = .003 / (kappa * area)
    cap = .8 * area
    v = np.empty_like(r["potential_V"])
    v[0] = r["potential_V"][0]
    for j, dt in enumerate(np.diff(r["time_s"]), 1):
        tau = resistance * cap / dt
        v[j] = (r["potential_V"][j] + tau * v[j - 1]) / (1 + tau)
    err = float(np.max(abs(r["interface_potential_V"] - v)))
    qerr = float(np.max(abs(np.r_[0., np.cumsum(r["current_A"][1:] * np.diff(r["time_s"]))] - cap * (v - v[0]))))
    result["NE_RC"] = {"expected_kappa_S_m": kappa, "actual_kappa_S_m": effective_conductivity(c),
                       "expected_Ru_ohm": resistance, "max_voltage_error_V": err,
                       "max_integrated_charge_error_C": qerr,
                       "passed": bool(err < 1e-9 and qerr < 1e-12 and np.isclose(effective_conductivity(c), kappa, rtol=1e-12, atol=0))}
    T, dphi, z, g0 = 298.15, .047, -1, 2200.
    K = transfer_partition_coefficient(g0, T, .9, .6, z, dphi)
    fraction = {"ref": .7, "oil": .3}
    ks = {"ref": 1., "oil": K}
    dist = equilibrium_distribution(1.2, fraction, ks)
    diffusion = {"ref": 1e-9, "oil": 2e-10}
    mu_balance = g0 + R * T * np.log(.6 * dist["oil"] / (.9 * dist["ref"])) + z * F * dphi
    # Local-equilibrium flux for a unit total-concentration gradient.
    effective = sum(fraction[k] * diffusion[k] * dist[k] / 1.2 for k in fraction)
    actual = equilibrium_effective_diffusion(fraction, ks, diffusion)
    result["partition"] = {"K_target_reference": K, "chemical_potential_closure_J_mol": float(mu_balance),
                           "Deff_m2_s": actual, "independent_flux_Deff_m2_s": effective,
                           "passed": bool(abs(mu_balance) < 1e-10 and np.isclose(effective, actual, rtol=1e-12, atol=0))}
    save_registry(out / "source_equation_registry.yaml")
    write(out / "analytical_summary.json", result)
    print("Analytical probes:", {name: v["passed"] for name, v in result.items()}, flush=True)


def compare_waveform(r, c, experiment, folder):
    """Compare common observed potential support per branch without alignment/fitting."""
    a, b = cycle_bounds(r, 3)
    t, potential, current = [r[key][a:b + 1] for key in ("time_s", "potential_V", "current_A")]
    p = experiment["potential_V_vs_AgAgCl"]
    density = experiment["current_density_mA_cm2"]
    measured = density * area_m2(c["electrode"]) * 10
    rows, stats = [], {}
    dt = np.diff(t)
    q = {}
    for key in ("current_A", "faradaic_current_A"):
        values = r[key][a + 1:b + 1]
        q[key] = {"net_C": float(np.sum(values * dt)),
                  "positive_C": float(np.sum(np.maximum(values, 0) * dt)),
                  "negative_C": float(np.sum(np.minimum(values, 0) * dt))}
    fig, (ax, rx) = plt.subplots(2, 1, figsize=(7, 7), sharex=True)
    ax.plot(p, density, label="Digitized Figure 2", lw=1.4)
    ax.plot(potential, current / (area_m2(c["electrode"]) * 10), label="Solver, cycle 3", lw=1.2)
    ax.set(ylabel="Current density (mA/cm²)")
    ax.legend()
    flip_obs, flip_num = int(np.argmax(p)), int(np.argmax(potential))
    for name, obs, sim in (("increasing", slice(None, flip_obs + 1), slice(None, flip_num + 1)),
                           ("decreasing", slice(flip_obs, None), slice(flip_num, None))):
        ep, ei = p[obs], measured[obs]
        sp, si = potential[sim], current[sim]
        keep = (ep >= sp.min()) & (ep <= sp.max())
        order = np.argsort(sp)
        calc = np.interp(ep[keep], sp[order], si[order])
        err = calc - ei[keep]
        stats[name] = {"RMSE_A": float(np.sqrt(np.mean(err**2))), "bias_A": float(np.mean(err)),
                       "retained": int(keep.sum()), "total_figure_samples": len(ep),
                       "compared_potential_limits_V": [float(ep[keep].min()), float(ep[keep].max())]}
        rows.extend(zip([name] * len(err), ep[keep], ei[keep], calc, err))
        rx.plot(ep[keep], err * 1e6, label=name)
    rx.axhline(0., color="gray", lw=.8)
    rx.set(xlabel="Potential vs Ag/AgCl (V)", ylabel="Prediction − figure (µA)")
    rx.legend()
    fig.suptitle(c["name"].split(" — ")[0])
    fig.tight_layout()
    fig.savefig(folder / "overlay.png", dpi=145)
    plt.close(fig)
    with (folder / "branch_residuals.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["branch", "potential_V", "figure_current_A", "model_current_A", "residual_A"])
        w.writerows(rows)
    stats["combined_sample_RMSE_A"] = float(np.sqrt(np.mean([row[-1]**2 for row in rows])))
    # Potential-path integral uses the figure's documented nominal scan rate.
    # It cannot recover clock timing, holds or raw instrument charge.
    vv = c["cv"]["scan_rate_V_s"]
    dq = (measured[1:] + measured[:-1]) / 2 * np.abs(np.diff(p)) / vv
    q["figure_path_estimate"] = {"net_C": float(dq.sum()), "positive_C": float(np.maximum(dq, 0).sum()),
                                  "negative_C": float(np.minimum(dq, 0).sum()),
                                  "classification": "nominal-rate potential-path integral, not measured charge"}
    return stats, q


def case_job(task):
    name, rate, out, cert = task
    label = f"{name}_{rate}mV_s"
    cfg = ROOT / "benchmarks/borah2021/configs" / f"{label}.json"
    folder = out / "borah" / label
    c = load_config(cfg)
    v = rate / 1000.
    policy = VerificationPolicy(time_steps_s=tuple(x/v for x in (.0008, .0004, .0002, .0001)),
                                spatial_dt_s=.0001/v, cycle_index=3, certificate_path=str(cert))
    runner = VerificationRunner(c, policy)
    report = runner.run()
    write(folder / "run.json", report)
    if "reference_run" not in report:
        return {"case": name, "scan_rate_mV_s": rate, "status": report["status"], "reasons": report["reasons"]}
    ref = report["reference_run"]
    r = runner.results[ref]
    # Preserve actual traces for each unique convergence execution. The reference
    # also retains its profiles, face concentrations and stepwise residuals.
    for run_label, record in runner.records.items():
        if "cached_execution_label" not in record:
            save_result(folder / "traces" / (run_label + ".npz"), runner.results[run_label], full=run_label == ref)
    final = report["status"]
    spatial = report["spatial"]
    if label in ("ME3_50mV_s", "ME3_100mV_s"):
        extra, finer = runner.evaluate(runner.physics.configuration(n=1920, dt=policy.spatial_dt_s), "space_N1920")
        save_result(folder / "traces/space_N1920.npz", finer)
        ids = [f"space_N{n}" for n in (240, 480, 960, 1920)]
        rs = [runner.records[key] for key in ids]
        spatial = coarse_side_estimates(rs, [runner.results[key] for key in ids], [x["dx_m"] for x in rs], policy)
        limits = {"bv_residual_scaled": policy.equation_tolerance, "linear_residual_scaled": policy.equation_tolerance,
                  "face_residual_scaled": policy.equation_tolerance, "mass_balance_scaled": policy.conservation_tolerance,
                  "redox_charge_residual_scaled": policy.conservation_tolerance, "iR_residual_V": policy.electrical_tolerance_V}
        ep = [abs(extra["qois"][key] - runner.records[ref]["qois"][key])
              for key in ("anodic_potential_V", "cathodic_potential_V")]
        valid = spatial["status"] == "VERIFIED" and not report["residual_failures"] and all(
            report[key]["status"] == "VERIFIED" for key in ("temporal", "domain", "nonlinear")
        ) and max(ep) <= policy.potential_tolerance_V and extra["peaks"]["status"] == "RESOLVED" and all(
            np.isfinite(extra["residuals"][key]) and extra["residuals"][key] <= lim for key, lim in limits.items()
        ) and certificate_status(policy.certificate_path)["passed"]
        final = "VERIFIED" if valid else "INCONCLUSIVE"
        write(folder / "spatial_addendum.json", {"status": final, "record": extra, "spatial": spatial,
                                                "peak_potential_variations_V": ep, "source": report["provenance"]})
    obs, trace = observed_peaks(name, rate, area_m2(c["electrode"]))
    qoi = runner.records[ref]["qois"]
    errors = {key: {"predicted": qoi[key], "figure": value, "difference": qoi[key] - value}
              for key, value in obs.items() if qoi[key] is not None}
    for key in ("anodic_peak_A", "cathodic_peak_A"):
        d = errors[key]
        d["magnitude_error_percent"] = 100 * (abs(d["predicted"]) / abs(d["figure"]) - 1)
    stats, charge = compare_waveform(r, c, trace, folder)
    fig, axes = plt.subplots(1, 3, figsize=(10, 3.3))
    for ax, k, xlabel in zip(axes, ("spatial", "temporal", "domain"), ("Cells", "Target Δt (s)", "Domain (µm)")):
        rows = [runner.records[key] for key in report[k]["labels"]]
        x = [row["configuration"]["numerics"]["grid_points"] if k == "spatial" else
             row["configuration"]["numerics"]["time_step_s"] if k == "temporal" else
             row["configuration"]["cell"]["diffusion_domain_um"] for row in rows]
        for peak in ("anodic_peak_A", "cathodic_peak_A"):
            ax.plot(x, [row["qois"][peak] * 1e6 for row in rows], "o-", label=peak.split("_")[0])
        ax.set(xlabel=xlabel, ylabel="Peak current (µA)")
    axes[0].legend()
    fig.tight_layout()
    fig.savefig(folder / "convergence.png", dpi=130)
    plt.close(fig)
    result = {"case": name, "scan_rate_mV_s": rate, "status": final, "base_status": report["status"],
              "source": report["provenance"], "configuration_sha256": digest(cfg),
              "observation_sha256": digest(ROOT / f"benchmarks/borah2021/digitized/{label}.csv"),
              "classification": "LITERATURE_INFORMED_RECONSTRUCTION", "numerical_reference": ref,
              "peak_errors": errors, "waveform": stats, "charges": charge,
              "closure": closure(c, r), "numerical_axes": {k: report[k]["status"] for k in ("temporal", "domain", "nonlinear")},
              "spatial_qois": spatial["qois"], "spatial_full_curve": spatial["full_curve"],
              "experimental_uncertainty": "Unavailable; figure path errors are not repeatability estimates."}
    write(folder / "comparison.json", result)
    print(label, report["status"], "=>", final, flush=True)
    return result


def borah(out, cert, workers):
    jobs = [(name, rate, out, cert) for name in CASES for rate in RATES]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(case_job, jobs))
    write(out / "borah_summary.json", results)
    slopes = []
    for name in CASES:
        rows = [r for r in results if r["case"] == name and "peak_errors" in r]
        for peak in ("anodic_peak_A", "cathodic_peak_A"):
            x = np.log([r["scan_rate_mV_s"] / 1000 for r in rows])
            slopes.append({"case": name, "peak": peak,
                           **{key: float(np.polyfit(x, np.log([abs(r["peak_errors"][peak][key]) for r in rows]), 1)[0])
                              for key in ("predicted", "figure")}})
    write(out / "scan_rate_exponents.json", slopes)


def tolerance(out, cert):
    c = load_config(ROOT / "examples/mvp03_alpha.yaml")
    c["cell"]["uncompensated_resistance_ohm"] = 75.
    c["electrode"]["double_layer_capacitance_F_m2"] = .2
    policy = replace(VerificationPolicy(), certificate_path=str(cert))
    run = VerificationRunner(c, policy)
    report = run.run()
    folder = out / "nonzero_ir_convergence"
    write(folder / "run.json", report)
    for label, record in run.records.items():
        if "cached_execution_label" not in record:
            save_result(folder / "traces" / (label + ".npz"), run.results[label], full=label == report.get("reference_run"))
    if report.get("reference_run"):
        ref = report["reference_run"]
        r = run.results[ref]
        independent = closure(run.records[ref]["configuration"], r)
        independent["electrical_closure_max_V"] = float(np.max(abs(r["potential_V"] - r["interface_potential_V"] - 75 * r["current_A"])))
        write(folder / "independent_closure.json", independent)
        labels = report["temporal"]["labels"]
        t = r["time_s"]
        curves = [np.interp(t, run.results[k]["time_s"], run.results[k]["current_A"]) for k in labels]
        ds = np.diff(curves, axis=0)
        norms = [float(np.sqrt(np.trapezoid(d*d, t))) for d in ds]
        cosines = [float(np.trapezoid(a*b, t) / (na*nb)) for a, b, na, nb in zip(ds[:-1], ds[1:], norms[:-1], norms[1:])]
        write(folder / "temporal_error_shapes.json", {"successive_L2_A_sqrt_s": norms, "cosines": cosines,
               "guard_minimum_cosine": .95, "note": "Supplemental recomputation of the alignment guard from the actual error curves."})
        fig, ax = plt.subplots(figsize=(7, 4))
        for i, d in enumerate(ds):
            ax.plot(t, d * 1e6, label=labels[i] + " to " + labels[i + 1])
        ax.set(xlabel="Time (s)", ylabel="Successive difference (µA)", title="Temporal error shape with resistance and capacitance")
        ax.legend(fontsize=8)
        fig.tight_layout()
        fig.savefig(folder / "temporal_error_shapes.png", dpi=150)
        plt.close(fig)
    print("Nonzero Ru/Cdl convergence:", report["status"], report["reasons"], flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("stage", choices=["equations", "tolerance", "borah"])
    ap.add_argument("--output", type=Path, default=OUTPUT)
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args()
    out = args.output.resolve()
    cert = out / "acceptance_certificate.json"
    if args.stage == "equations":
        equations(out)
    elif args.stage == "tolerance":
        tolerance(out, cert)
    else:
        borah(out, cert, args.workers)


if __name__ == "__main__":
    main()
