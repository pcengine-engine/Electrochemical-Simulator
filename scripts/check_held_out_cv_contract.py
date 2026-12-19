"""Exercise the comparison workflow with a synthetic contract fixture."""
import copy
import csv
import hashlib
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from electrochem.model import load_config, simulate
from electrochem.verification import provenance
from scripts.compare_held_out_cv import evaluate


def check(output):
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        cfg = load_config(ROOT / "examples/mvp03_alpha.yaml")
        cfg["numerics"].update(grid_points=24, time_step_s=.1)
        config = folder / "config.json"
        config.write_text(json.dumps(cfg))
        r = simulate(cfg)
        raw = folder / "synthetic.csv"
        with raw.open("w", newline="") as stream:
            writer = csv.writer(stream)
            names = ("time_s", "potential_V", "current_A")
            writer.writerow(names)
            writer.writerows(zip(*(r[n] for n in names)))
        metadata = {"sample_id": "synthetic-contract-fixture", "batch_id": "software-only",
                    "raw_cv": raw.name, "frozen_configuration": config.name,
                    "configuration_sha256": hashlib.sha256(config.read_bytes()).hexdigest(),
                    "frozen_at": "2000-01-01T00:00:00+00:00", "acquired_at": "2000-01-02T00:00:00+00:00",
                    "confirm_independent_of_model_development": True,
                    "parameter_sources": {"all": "synthetic contract fixture"},
                    "instrument_metadata": {"reference_electrode": cfg["cv"]["reference_electrode"],
                        "electrode_material": cfg["electrode"]["material"],
                        "temperature_K": cfg["electrolyte"]["temperature_K"],
                        "scan_rate_V_s": cfg["cv"]["scan_rate_V_s"],
                        "applied_voltage_convention": "synthetic applied ramp", "compensation": "disabled"},
                    "replicate_group": "software-only", "experimental_uncertainty": "not an experiment",
                    "calibration_data_sha256": []}
        spec = folder / "provenance.json"
        spec.write_text(json.dumps(metadata))
        compare = folder / "result"
        evaluate(spec, compare)
        value = json.loads((compare / "comparison.json").read_text())["metrics"]["rmse_A"]
        assert value == 0.
        rejections = {}
        for key, fields in {
            "missing_attestation": {"confirm_independent_of_model_development": False},
            "calibration_reuse": {"calibration_data_sha256": [hashlib.sha256(raw.read_bytes()).hexdigest()]},
            "changed_config": {"configuration_sha256": "0" * 64},
            "wrong_instrument": {"instrument_metadata": {**metadata["instrument_metadata"], "temperature_K": 303.15}},
        }.items():
            spec.write_text(json.dumps({**metadata, **fields}))
            try:
                evaluate(spec, compare)
            except ValueError as exc:
                rejections[key] = str(exc)
            else:
                raise AssertionError(f"Gate failed to refuse {key}")
        result = {"classification": "SOFTWARE_VERIFICATION_WITH_SYNTHETIC_DATA", "source": provenance(),
                  "fixture_config": cfg, "fixture_metadata": metadata, "synthetic_self_rmse_A": value,
                  "synthetic_csv_sha256": hashlib.sha256(raw.read_bytes()).hexdigest(), "rejections": rejections,
                  "actual_held_out_experimental_datasets": 0}
        output.mkdir(parents=True, exist_ok=True)
        (output / "held_out_contract_check.json").write_text(json.dumps(result, indent=2) + "\n")
        print("Synthetic workflow and four rejection gates passed.")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
