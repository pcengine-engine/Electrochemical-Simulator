"""Authenticated persistent execution for the authorized generalized CV domain."""
import ipaddress
import json
import math
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

from fastapi import HTTPException, Request, Response
from pydantic import Field, ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

from ..api import service
from ..api.persistent_jobs import digest, encode
from ..api.uncertainty_execution import check_space, source_sha256, StorageFailure, storage_error
from ..orchestration.interpretation import pairs
from .policy import GeneralizedRequest, PropertyScreeningRequest, authorize_request, screen_property

POLICY = "generalized-cv-execution.v1"
GATE = "QUALIFICATION_OPEN"
MAX_ATTEMPTS = 2
MEMORY = 2 * 1024**3
TIMEOUT = 300
MAX_RESULT_BYTES = 64 * 1024**2
SHA256 = Annotated[str, Field(pattern="^[a-f0-9]{64}$", min_length=64, max_length=64)]


class JobRequest(GeneralizedRequest):
    expected_configuration_sha256: SHA256
    expected_source_sha256: SHA256
    expected_request_sha256: SHA256 | None = None


class IntegrityFailure(ValueError):
    pass


class AuthorizationFailure(ValueError):
    def __init__(self, reason, status="MODEL_NOT_APPLICABLE"):
        super().__init__(reason)
        self.status = status


def decision(request):
    try:
        return asdict(authorize_request(request))
    except ValueError as error:
        raise AuthorizationFailure(str(error), getattr(error, "status", "MODEL_NOT_APPLICABLE")) from error


def bound_authorization(payload):
    request = JobRequest.model_validate(payload)
    scientific_request = GeneralizedRequest.model_validate(
        request.model_dump(exclude={"expected_configuration_sha256", "expected_source_sha256", "expected_request_sha256"}))
    authorization = decision(scientific_request)
    scientific_sha = digest(encode(scientific_request.model_dump()))
    from ..microemulsion.policy import ROUTES as MICROEMULSION_ROUTES
    if authorization["model_version"] in MICROEMULSION_ROUTES and request.expected_request_sha256 is None:
        raise AuthorizationFailure("microemulsion requires the reviewed scientific request hash", "EVIDENCE_CONFLICT")
    if scientific_request.stokes_einstein and request.expected_request_sha256 is None:
        raise AuthorizationFailure("calculated diffusivity requires the reviewed scientific request hash",
                                   "EVIDENCE_CONFLICT")
    if (authorization["configuration_sha256"] != request.expected_configuration_sha256
            or source_sha256() != request.expected_source_sha256
            or request.expected_request_sha256 not in (None, scientific_sha)):
        raise AuthorizationFailure("request, normalized configuration or source binding differs", "EVIDENCE_CONFLICT")
    if digest(authorization["configuration_json"]) != authorization["configuration_sha256"]:
        raise IntegrityFailure("authorization digest differs")
    return authorization


def tagged_result(payload, authorization, result):
    if (not isinstance(result, dict)
            or result.get("status") not in {"EXECUTED_EXPLORATORY", "VERIFICATION_FAILED"}
            or result.get("configuration_sha256") != authorization["configuration_sha256"]
            or result.get("route") != authorization["model_version"]
            or any(result.get(name) != value for name, value in service.FLAGS.items())):
        raise IntegrityFailure("invalid scientific result")
    # In particular 0 and None are not accepted as predictive authorization booleans.
    if result["predictive_authorized"] is not False:
        raise IntegrityFailure("invalid scientific flags")
    return {"schema_version": POLICY, "qualification_status": GATE, **service.FLAGS,
            "configuration_sha256": payload["expected_configuration_sha256"],
            "source_sha256": payload["expected_source_sha256"],
            "request_sha256": digest(encode(payload)), "authorization": authorization,
            "authorization_sha256": digest(encode(authorization)),
            "result": result}


def failure_code(error):
    if isinstance(error, AuthorizationFailure):
        return "scientific_authorization_blocked"
    if isinstance(error, IntegrityFailure):
        return "scientific_evidence_integrity_failure"
    if isinstance(error, (sqlite3.Error, OSError, StorageFailure)):
        return storage_error(error)
    return "generalized_worker_error"


def verified_payload(store, key, raw=None):
    record = store.db.execute("SELECT * FROM generalized_jobs WHERE job_id=?", (key,)).fetchone()
    if raw is None:
        raw = store.get(key, generalized=True)["payload"]
    if record is None or digest(raw) != record["payload_sha256"]:
        raise IntegrityFailure("request checksum differs")
    return json.loads(raw), record


def public(store, row):
    payload, record = verified_payload(store, row["id"], row["payload"])
    return {"id": row["id"], "state": row["state"], "created_at": row["created"],
            "finished_at": row["finished"], "qualification_status": GATE, **service.FLAGS,
            "configuration_sha256": payload["expected_configuration_sha256"],
            "source_sha256": payload["expected_source_sha256"],
            "request_sha256": record["payload_sha256"], "result_sha256": row["result_hash"],
            "milestones": json.loads(row["events"]), "attempts": record["attempts"],
            "elapsed_seconds": record["elapsed_seconds"], "worker_cpu_seconds": record["cpu_seconds"],
            "failure": record["failure"]}


def result_for(store, key):
    """Return verified historical output and its digest without reauthorizing against new source."""
    with store.lock:
        row = store.get(key, generalized=True)
        if row["state"] != "succeeded":
            raise HTTPException(409, "result unavailable")
        payload, _ = verified_payload(store, key, row["payload"])
        raw = row["result"]
        if not raw or digest(raw) != row["result_hash"]:
            raise IntegrityFailure("result checksum differs")
        out = json.loads(raw)
        authorization = out["authorization"]
        if (authorization["configuration_sha256"] != payload["expected_configuration_sha256"]
                or digest(authorization["configuration_json"]) != authorization["configuration_sha256"]
                or tagged_result(payload, authorization, out["result"]) != out):
            raise IntegrityFailure("result provenance differs")
        return out, row["result_hash"]


def execute_job(store, key, raw):
    with store.lock:
        payload, _ = verified_payload(store, key, raw)
    authorization = bound_authorization(payload)
    check_space(store.path)
    with tempfile.TemporaryDirectory(dir=store.path.parent) as temporary:
        destination = Path(temporary) / "result.json"
        start = time.monotonic()
        with store.lock:
            if store.get(key, generalized=True)["state"] == "cancelling":
                store.finish(key, "cancelled")
                return
            if store.stop.is_set():
                store.finish(key, "interrupted")
                return
            with store.db:
                store.db.execute("UPDATE jobs SET events=? WHERE id=?",
                                 (encode(["authorization_rechecked"]), key))
            store.proc = subprocess.Popen(
                [sys.executable, "-m", "electrochem.orchestration.worker_guard", str(os.getpid()),
                 "prlimit", f"--as={MEMORY}:{MEMORY}", f"--fsize={MAX_RESULT_BYTES}:{MAX_RESULT_BYTES}",
                 "--", sys.executable, "-m", "electrochem.generalized.worker", str(destination)],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                text=True, start_new_session=True,
                env=dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1"))
            proc = store.proc
        timeout = False
        try:
            proc.communicate(input=raw, timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            timeout = True
        finally:
            with store.lock:
                store.kill()
            proc.wait()
        elapsed = time.monotonic() - start
        with store.lock:
            if store.get(key, generalized=True)["state"] == "cancelling":
                store.finish(key, "cancelled", generalized_timing=(elapsed, None, None))
                return
            if store.stop.is_set():
                store.finish(key, "interrupted", generalized_timing=(elapsed, None, "server_shutdown"))
                return
            if timeout or proc.returncode or not destination.is_file():
                failure = "wall_clock_limit" if timeout else "subprocess_failed"
                store.finish(key, "failed", generalized_timing=(elapsed, None, failure))
                return
            wrapper = json.loads(destination.read_bytes())
            cpu = wrapper["cpu_seconds"]
            if (type(cpu) not in (float, int) or not math.isfinite(cpu) or cpu < 0
                    or wrapper["authorization"] != json.loads(encode(authorization))):
                raise IntegrityFailure("worker authorization or timing differs")
            output = tagged_result(payload, authorization, wrapper["result"])
            with store.db:
                store.db.execute("UPDATE jobs SET events=? WHERE id=?",
                                 (encode(["authorization_rechecked", "worker_finished"]), key))
                store.finish(key, "succeeded", output, generalized_timing=(elapsed, cpu, None))


async def read_request(request, model):
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise HTTPException(415, "JSON required")
    data = bytearray()
    async for chunk in request.stream():
        if len(chunk) > service.MAX_BODY - len(data):
            raise HTTPException(413, "request too large")
        data.extend(chunk)
    try:
        json.loads(data, object_pairs_hook=pairs, parse_constant=reject_constant)
        return model.model_validate_json(data)
    except ValidationError as error:
        raise HTTPException(422, error.errors(include_url=False, include_context=False, include_input=False)) from error
    except (ValueError, UnicodeError, RecursionError) as error:
        raise HTTPException(400, "invalid generalized JSON") from error


def reject_constant(value):
    raise ValueError(value)


def checked(operation):
    try:
        return operation()
    except AuthorizationFailure as error:
        raise HTTPException(422, {"status": error.status, "reason": str(error)}) from error
    except (IntegrityFailure, KeyError, ValueError, TypeError) as error:
        raise HTTPException(503, "generalized evidence integrity failure") from error
    except (sqlite3.Error, StorageFailure, OSError) as error:
        raise HTTPException(503, storage_error(error)) from error


def attach(app):
    app.state.generalized_jobs = True

    @app.middleware("http")
    async def local_peer(request, call_next):
        if request.url.path.startswith("/v1/generalized/"):
            try:
                local = request.client and ipaddress.ip_address(request.client.host).is_loopback
            except ValueError:
                local = False
            if not local:
                return JSONResponse({"detail": "local peer required"}, status_code=403)
        return await call_next(request)

    def schema(model):
        return {"requestBody": {"required": True, "content": {"application/json": {
            "schema": model.model_json_schema()}}}}

    @app.get("/v1/generalized/policy")
    def policy():
        return {"policy": POLICY, "qualification_status": GATE, "source_sha256": source_sha256(),
                "wall_seconds": TIMEOUT, "max_address_space_bytes": MEMORY,
                "maximum_attempts": MAX_ATTEMPTS, **service.FLAGS}

    @app.post("/v1/generalized/authorize", openapi_extra=schema(GeneralizedRequest))
    async def authorize(request: Request):
        submitted = await read_request(request, GeneralizedRequest)
        return await run_in_threadpool(lambda: checked(
            lambda: {**decision(submitted), "source_sha256": source_sha256(),
                     "scientific_request_sha256": digest(encode(submitted.model_dump())),
                     "qualification_status": GATE, **service.FLAGS}))

    @app.post("/v1/generalized/property-screening", openapi_extra=schema(PropertyScreeningRequest))
    async def property_screening(request: Request):
        submitted = await read_request(request, PropertyScreeningRequest)
        try:
            return await run_in_threadpool(screen_property, submitted)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @app.post("/v1/generalized/jobs", status_code=202, openapi_extra=schema(JobRequest))
    async def submit(request: Request):
        submitted = await read_request(request, JobRequest)
        if sys.platform != "linux":
            raise HTTPException(503, "resource enforcement unavailable")
        store = app.state.store
        payload = submitted.model_dump()

        def enqueue():
            bound_authorization(payload)
            with store.lock:
                check_space(store.path)
                if store.storage_fault:
                    raise HTTPException(503, store.storage_fault)
                with store.db:
                    existing = store.db.execute(
                        "SELECT job_id FROM generalized_jobs WHERE payload_sha256=?",
                        (digest(encode(payload)),)).fetchone()
                    if existing is None:
                        key = store.enqueue(payload)
                        store.db.execute("INSERT INTO generalized_jobs(job_id,payload_sha256) VALUES(?,?)",
                                         (key, digest(encode(payload))))
                    else:
                        key = existing["job_id"]
                return public(store, store.get(key, generalized=True))
        return await run_in_threadpool(lambda: checked(enqueue))

    @app.get("/v1/generalized/jobs/{key}")
    def status(key: str):
        store = app.state.store
        with store.lock:
            return checked(lambda: public(store, store.get(key, generalized=True)))

    @app.post("/v1/generalized/jobs/{key}/cancel")
    def cancel(key: str):
        store = app.state.store
        with store.lock:
            def cancel_verified():
                row = store.get(key, generalized=True)
                verified_payload(store, key, row["payload"])
                return public(store, store.cancel_row(row, generalized=True))
            return checked(cancel_verified)

    @app.delete("/v1/generalized/jobs/{key}")
    def delete(key: str):
        return checked(lambda: app.state.store.delete(key, generalized=True))

    @app.get("/v1/generalized/jobs/{key}/result")
    def result(key: str):
        out, fingerprint = checked(lambda: result_for(app.state.store, key))
        return Response(encode(out), media_type="application/json", headers={"X-Result-SHA256": fingerprint})

    @app.get("/v1/generalized/jobs/{key}/evidence")
    def evidence(key: str):
        store = app.state.store
        with store.lock:
            out, fingerprint = checked(lambda: result_for(store, key))
            job = checked(lambda: public(store, store.get(key, generalized=True)))
            request, _ = checked(lambda: verified_payload(store, key))
        export = encode({"job": job, "request": request, "result_sha256": fingerprint, "evidence": out})
        return Response(export, media_type="application/json", headers={
            "Content-Disposition": 'attachment; filename="generalized-cv-evidence.json"',
            "X-Evidence-SHA256": digest(export), "X-Result-SHA256": fingerprint})

    return app
