"""Evaluate a frozen CV model against separately acquired raw potentiostat data."""
import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from electrochem.inference import matched_current, read_cv
from electrochem.model import load_config, simulate
from electrochem.peaks import extract_peaks
from electrochem.verification import provenance

FIELDS = ("sample_id", "batch_id", "raw_cv", "frozen_configuration", "configuration_sha256",
          "frozen_at", "acquired_at", "parameter_sources", "instrument_metadata",
          "replicate_group", "experimental_uncertainty", "calibration_data_sha256")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def evaluate(dataset_path, output):
    spec = json.loads(dataset_path.read_text())
    if spec.get("confirm_independent_of_model_development") is not True:
        raise ValueError("Document that no held-out observations informed model selection or parameter estimation.")
    if any(key not in spec for key in FIELDS):
        raise ValueError("Missing provenance fields: " + ", ".join(key for key in FIELDS if key not in spec))
    for key in FIELDS:
        if key != "calibration_data_sha256" and not spec[key]:
            raise ValueError(f"Empty provenance: {key}")
    if not isinstance(spec["calibration_data_sha256"], list):
        raise ValueError("Supply a list of all calibration data SHA-256 hashes, or [] if none were used.")
    from datetime import datetime
    frozen = datetime.fromisoformat(spec["frozen_at"])
    acquired = datetime.fromisoformat(spec["acquired_at"])
    if frozen.tzinfo is None or acquired.tzinfo is None or acquired <= frozen:
        raise ValueError("For prospective validation, supply timezone-aware times with acquisition after parameter freeze.")
    raw = dataset_path.parent / spec["raw_cv"]
    config_path = dataset_path.parent / spec["frozen_configuration"]
    raw_hash = sha(raw)
    if raw_hash in spec["calibration_data_sha256"]:
        raise ValueError("The held-out observation is listed among the calibration inputs.")
    if sha(config_path) != spec["configuration_sha256"]:
        raise ValueError("Actual configuration differs from the frozen file hash.")
    config = load_config(config_path)
    data = read_cv(raw)
    instrument = spec["instrument_metadata"]
    comparisons = {
        "reference_electrode": config["cv"]["reference_electrode"],
        "electrode_material": config["electrode"]["material"],
        "temperature_K": config["electrolyte"]["temperature_K"],
        "scan_rate_V_s": config["cv"]["scan_rate_V_s"],
    }
    if any(instrument.get(k) != v for k, v in comparisons.items()):
        raise ValueError("Reference, temperature, working electrode and scan rate must match the frozen configuration.")
    if not instrument.get("applied_voltage_convention") or not instrument.get("compensation"):
        raise ValueError("Document the supplied potential coordinate and instrument compensation settings.")
    observed = matched_current(data, config)
    prediction = simulate(config)
    t = data["time_s"]
    if not np.allclose(t[[0, -1]], prediction["time_s"][[0, -1]], rtol=0, atol=1e-9):
        raise ValueError("Raw acquisition must contain the full frozen waveform including both time boundaries.")
    model = np.interp(t, prediction["time_s"], prediction["current_A"])
    errors = model - observed
    cycle = spec.get("analysis_cycle", 1)
    model_peaks = extract_peaks(prediction, cycle_index=cycle)
    observed_peaks = extract_peaks(data, cycle_index=cycle)
    def peak_errors():
        rows = {}
        for k in ("anodic", "cathodic"):
            m, o = model_peaks[k], observed_peaks[k]
            rows[k] = {x: m[x] - o[x] if m["resolved"] and o["resolved"] else None
                       for x in ("current_A", "potential_V")}
        a, b = model_peaks["peak_separation_V"], observed_peaks["peak_separation_V"]
        rows["peak_separation_V"] = a - b if a is not None and b is not None else None
        return rows
    report = {"status": "PROSPECTIVE_COMPARISON_EXECUTED", "dataset_metadata": spec,
              "metadata_sha256": sha(dataset_path), "raw_sha256": raw_hash,
              "source": provenance(), "matched_samples": len(t),
              "metrics": {"rmse_A": float(np.sqrt(np.mean(errors**2))), "bias_A": float(np.mean(errors)),
                          "max_abs_error_A": float(np.max(abs(errors))), "signed_peaks": peak_errors()},
              "measured_peaks": observed_peaks, "model_peaks": model_peaks,
              "qualification": "Accession and independence declarations require reviewer verification. Experimental qualification also requires replicated comparisons, uncertainty and pre-registered use-specific acceptance."}
    output.mkdir(parents=True, exist_ok=True)
    (output / "comparison.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    with (output / "residuals.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["time_s", "potential_V", "observed_current_A", "predicted_current_A", "difference_A"])
        writer.writerows(zip(t, data["potential_V"], observed, model, errors))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    evaluate(args.dataset, args.output)
