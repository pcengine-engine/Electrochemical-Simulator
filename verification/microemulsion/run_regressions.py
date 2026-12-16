"""Regression smoke checks that use the real isolated workers."""
import argparse
import json
import os
from pathlib import Path
import secrets
import tempfile
import time

from run_workflows import FIXTURES, obj


def completed(get, path):
    start = time.monotonic()
    while time.monotonic() - start < 900:
        job = get(path)
        if job["state"] not in {"queued", "running", "cancelling"}:
            assert job["state"] == "succeeded", job
            return job
        time.sleep(1.5)
    raise TimeoutError(path)


def generalized(base):
    jobs = {}
    for name in ("hypothetical-activity", "hypothetical-calculated-diffusivity"):
        data = json.loads((FIXTURES.parent / "generalized" / (name + ".json")).read_bytes())
        review = obj(base, "/v1/generalized/authorize", data)
        body = dict(data, expected_configuration_sha256=review["configuration_sha256"],
                    expected_source_sha256=review["source_sha256"],
                    expected_request_sha256=review["scientific_request_sha256"])
        job = obj(base, "/v1/generalized/jobs", body)
        jobs[name] = "/v1/generalized/jobs/" + job["id"]
    result = {}
    for name, path in jobs.items():
        job = completed(lambda path: obj(base, path), path)
        detail = obj(base, path + "/result")["result"]
        assert detail["status"] == "EXECUTED_EXPLORATORY"
        assert detail["verification"]["status"] == "EMPIRICAL_REFINEMENT_SCREEN_PASS"
        result[name] = {"status": detail["status"], "refinement": detail["verification"]["status"], "job": job}
        print(name, detail["status"], flush=True)
    return result


def reference():
    """Exercise the authenticated reference endpoint excluded by the browser gateway."""
    from fastapi.testclient import TestClient
    from electrochem.api.beta_app import factory
    token = secrets.token_hex(32)
    with tempfile.TemporaryDirectory(prefix="physimesh-reference-regression-") as target:
        os.environ["PHYSIMESH_JOB_DB"] = str(Path(target) / "jobs.sqlite")
        os.environ["PHYSIMESH_API_TOKEN"] = token
        with TestClient(factory(), client=("127.0.0.1", 50000),
                        headers={"Authorization": "Bearer " + token}) as client:
            def get(path):
                response = client.get(path)
                response.raise_for_status()
                return response.json()

            ref = get("/v1/reference")
            response = client.post("/v1/jobs", json=dict(
                raw=ref["raw"], expected_sha256=ref["configuration_sha256"],
                exploratory_consent=True, assumed_consent=True, qualification_consent=True))
            response.raise_for_status()
            path = "/v1/jobs/" + response.json()["id"]
            job = completed(get, path)
            detail = get(path + "/result")
            assert detail["status"] == "BOUNDED_INTEGRATION_PASS", detail
            for role in ("baseline", "optimized"):
                solution = get(path + "/solutions/" + role)
                assert solution
            print("original synthetic reference", detail["status"], flush=True)
            return {"original-synthetic-reference": {"status": detail["status"], "job": job}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=("reference", "generalized"))
    parser.add_argument("--base", default="http://127.0.0.1:5183")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    records = reference() if args.kind == "reference" else generalized(args.base)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(records, stream, indent=2)
        stream.write("\n")
