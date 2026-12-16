"""Run the shipped configurations through the local gateway and save evidence."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "examples" / "microemulsion"
ACTIVE = {"queued", "running", "cancelling"}


def request(base, path, body=None):
    headers = {"X-PHYSIMESH-Client": "workbench", "Content-Type": "application/json"}
    with urlopen(Request(base + "/api" + path, data=json.dumps(body).encode() if body is not None else None,
                         headers=headers), timeout=90) as response:
        raw = response.read()
        for header in ("X-Report-SHA256", "X-Evidence-SHA256"):
            if header in response.headers:
                assert hashlib.sha256(raw).hexdigest() == response.headers[header]
        return raw, response.headers


def obj(base, path, body=None):
    raw, _ = request(base, path, body)
    return json.loads(raw)


def diagnostics(path, name, arrays):
    time = arrays["time_s"]
    x = np.asarray(arrays["x_m"]) * 1e6
    profiles = np.array(arrays["phase_profiles_mol_m3"])
    colors = ["#197b77", "#a45e17"]
    figure, ax = plt.subplots(3, 2, figsize=(11, 9), layout="constrained")
    figure.suptitle(name.replace("_", " ").title() + " | Hypothetical homogenized CV")
    ax[0, 0].plot(arrays["potential_V"], np.asarray(arrays["current_A"]) * 1e6)
    ax[0, 0].set(xlabel="Potential (V)", ylabel="Current (µA)", title="Cyclic voltammogram")
    ax[0, 1].plot(time, np.asarray(arrays["current_A"]) * 1e6)
    ax[0, 1].set(xlabel="Time (s)", ylabel="Current (µA)", title="Current over time")
    vertex = int(np.argmin(arrays["potential_V"]))
    for p, phase in enumerate(arrays["phase_names"]):
        for s, species in enumerate(("Ox", "Red")):
            ax[1, 0].plot(x, profiles[vertex, p, s], color=colors[p], linestyle=["-", "--"][s],
                          label=f"{phase} {species}")
    ax[1, 0].set(xlabel="Electrode distance (µm)", ylabel="Concentration (mol/m³)", title="Profiles at scan vertex")
    ax[1, 0].legend()
    ax[1, 1].plot(time, np.array(arrays["integrated_interphase_rate_mol_s"]) * 1e9, label=["Ox", "Red"])
    ax[1, 1].set(xlabel="Time (s)", ylabel="Transfer (nmol/s)", title="Net water → oil exchange")
    ax[1, 1].legend()
    for p, phase in enumerate(arrays["phase_names"]):
        image = ax[2, p].pcolormesh(x, time, profiles[:, p, 0], shading="auto",
                                    cmap=["viridis", "cividis"][p], vmin=0, vmax=profiles[:, :, 0].max())
        ax[2, p].set(xlabel="Distance (µm)", ylabel="Time (s)", title=f"{phase.title()} Ox concentration")
        figure.colorbar(image, ax=ax[2, p], label="mol/m³")
    figure.savefig(path / "diagnostics.png", dpi=148)
    plt.close(figure)

    figure, axes = plt.subplots(1, 2, figsize=(10, 5), subplot_kw={"projection": "3d"}, layout="constrained")
    xx, tt = np.meshgrid(x, time)
    maximum = profiles[:, :, 0].max()
    for p, axis in enumerate(axes):
        axis.plot_surface(xx, tt, profiles[:, p, 0], color=colors[p], rcount=85, ccount=64)
        axis.set(xlabel="Distance (µm)", ylabel="Time (s)", zlabel="Ox (mol/m³)",
                 zlim=(0, maximum * 1.05), title=arrays["phase_names"][p].title())
    figure.suptitle("Homogenized concentration fields")
    figure.savefig(path / "concentration-3d.png", dpi=148, bbox_inches="tight", pad_inches=.22)
    plt.close(figure)


def run(base, root):
    auth_path = "/v1/generalized/authorize"
    queue = "/v1/generalized/jobs"
    root.mkdir(parents=True, exist_ok=False)
    jobs = {}
    for fixture in sorted(FIXTURES.glob("*.json")):
        payload = json.loads(fixture.read_bytes())
        auth = obj(base, auth_path, payload)
        assert auth["status"] == "EXPLORATORY_READY"
        body = dict(payload, expected_configuration_sha256=auth["configuration_sha256"],
                    expected_source_sha256=auth["source_sha256"],
                    expected_request_sha256=auth["scientific_request_sha256"])
        job = obj(base, queue, body)
        assert obj(base, queue, body)["id"] == job["id"]
        try:
            obj(base, queue, dict(body, expected_request_sha256="0" * 64))
        except HTTPError as error:
            assert error.code == 422
        else:
            raise AssertionError("Accepted incorrect request hash")
        jobs[fixture.stem] = (job, auth)
        print(f"{fixture.stem} {job['state']} {job['id']}", flush=True)

    summary = {}
    for name, (job, auth) in jobs.items():
        start = time.monotonic()
        path = queue + "/" + job["id"]
        while job["state"] in ACTIVE and time.monotonic() - start < 900:
            time.sleep(1)
            job = obj(base, path)
        target = root / name
        target.mkdir()
        (target / "job.json").write_text(json.dumps(job, indent=2) + "\n", encoding="utf-8")
        assert job["state"] == "succeeded", job
        raw, evidence_headers = request(base, path + "/evidence")
        evidence = json.loads(raw)
        assert evidence["result_sha256"] == evidence_headers["X-Result-SHA256"]
        raw_result, _ = request(base, path + "/result")
        assert hashlib.sha256(raw_result).hexdigest() == evidence["result_sha256"]
        assert evidence["evidence"] == json.loads(raw_result)
        (target / "evidence.json.gz").write_bytes(gzip.compress(raw, mtime=0))
        result = evidence["evidence"]["result"]
        assert result["configuration_sha256"] == auth["configuration_sha256"]
        assert result["predictive_authorized"] is False
        assert result["verification"]["baseline"]["passed"]
        assert result["status"] == "EXECUTED_EXPLORATORY"
        report, _ = request(base, path + "/report/json")
        (target / "report.json").write_bytes(report)
        report_json = json.loads(report)
        assert report_json["provenance"]["result_sha256"] == evidence["result_sha256"]
        assert report_json["schema_version"] == "microemulsion.cv.report.1"
        pdf, _ = request(base, path + "/report/pdf")
        assert pdf.startswith(b"%PDF-")
        (target / "report.pdf").write_bytes(pdf)
        diagnostics(target, name, result["arrays"])
        summary[name] = {
            "authorization": auth["status"], "execution": result["status"], "job": job,
            "physics": result["verification"]["baseline"], "refinement": result["verification"]["status"],
            "axis_studies": result["verification"]["axis_studies"],
            "sensitivity": result["verification"]["morphology_sensitivity"],
            "peaks": result["metrics"]["peaks"], "charge_C": result["metrics"]["net_charge_backward_euler_C"],
            "area_density_m2_m3": result["morphology"]["total_area_density_m2_m3"],
            "maximum_species_balance_mol": float(np.abs(result["arrays"]["species_balance_residual_mol"]).max()),
        }
        (root / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        print(name, result["status"], summary[name]["refinement"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:5173")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.base, args.output)
