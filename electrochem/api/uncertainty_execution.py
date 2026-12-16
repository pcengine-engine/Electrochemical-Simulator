"""Bounded, local uncertainty studies backed by the persistent job store."""
import contextlib
import errno
import hashlib
from importlib.metadata import version
import ipaddress
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from typing import Annotated, Literal

from fastapi import HTTPException, Request, Response
import numpy as np
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from scipy.stats import qmc

from ..uncertainty.conditional import VERSION, reduced_design
from ..nonlinear_uncertainty import NAMES, run, summarize
from ..orchestration.reference_cv_authorization import authorize_reference_cv
from ..uncertainty_qualification import sample, sobol
from . import service as s

MEMORY = 2 * 1024**3
TIMEOUT = 480
MIN_FREE = 32 * 1024**2
MAX_ATTEMPTS = 3
POLICY = "synthetic-uncertainty-execution.v1"
GATE = "QUALIFICATION_OPEN"
OUTPUTS = ("cathodic_peak_magnitude_A", "anodic_peak_A", "charge_recovery_ratio")
BLOCKS = {"independent": 1, "correlated": 1, "sobol": 8, "conditional": 6}
CORRELATION = np.eye(6)
CORRELATION[1, 2] = CORRELATION[2, 1] = .5
HEX = re.compile(r"[0-9a-f]{64}")
SOURCE_ROOT = Path(__file__).resolve().parents[1]


class Study(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    study: Literal["independent", "correlated", "sobol", "conditional"]
    draws: Annotated[int, Field(ge=2, le=16)]
    seed: Annotated[int, Field(ge=0, le=2**32 - 1)]
    raw: Annotated[str, Field(max_length=s.MAX_BODY)]
    expected_sha256: Annotated[str, Field(pattern=HEX.pattern, min_length=64, max_length=64)]
    expected_source_sha256: Annotated[str, Field(pattern=HEX.pattern, min_length=64, max_length=64)]
    exploratory_consent: bool
    assumed_consent: bool
    qualification_consent: bool

    @model_validator(mode="after")
    def power_of_two(self):
        if self.study in ("sobol", "conditional") and self.draws & (self.draws - 1):
            raise ValueError("scrambled studies require a power-of-two draw count")
        return self

    @property
    def target(self):
        return BLOCKS[self.study] * self.draws


class StorageFailure(Exception):
    """Expected storage failure with a public operational error code."""


class IntegrityFailure(ValueError):
    """A persisted checkpoint or binding failed verification."""


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(raw):
    return hashlib.sha256(raw.encode()).hexdigest()


def source_sha256():
    source = hashlib.sha256()
    for path in sorted(SOURCE_ROOT.rglob("*.py")):
        source.update(path.relative_to(SOURCE_ROOT).as_posix().encode() + b"\0")
        source.update(hashlib.sha256(path.read_bytes()).digest())
    source.update(canonical([platform.python_version(), platform.machine(),
                             version("numpy"), version("scipy")]).encode())
    return source.hexdigest()


def authorized_payload(study):
    if study.expected_source_sha256 != source_sha256():
        raise HTTPException(409, "uncertainty source binding differs")
    decision = authorize_reference_cv(study.raw, expected_sha256=study.expected_sha256,
                                      exploratory_consent=study.exploratory_consent,
                                      assumed_consent=study.assumed_consent)
    if not study.qualification_consent or decision.status != "EXPLORATORY_READY":
        raise HTTPException(422, "scientific authorization blocked")
    return study.model_copy(update={"raw": decision.configuration_json}).model_dump()


def check_space(path):
    if shutil.disk_usage(Path(path).parent).free < MIN_FREE:
        raise StorageFailure("insufficient_disk_space")


def configure(db):
    if db.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
        raise StorageFailure("wal_unavailable")
    db.execute("PRAGMA synchronous=FULL")
    if db.execute("PRAGMA synchronous").fetchone()[0] != 2:
        raise StorageFailure("full_sync_unavailable")


def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS uncertainty_jobs (
        job_id TEXT PRIMARY KEY, binding TEXT NOT NULL UNIQUE,
        target INTEGER NOT NULL, payload_sha256 TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS uncertainty_rows (
        job_id TEXT, idx INTEGER, raw TEXT NOT NULL, sha256 TEXT NOT NULL,
        PRIMARY KEY(job_id, idx))""")
    db.execute("""CREATE TABLE IF NOT EXISTS uncertainty_attempts (
        job_id TEXT, number INTEGER, state TEXT NOT NULL,
        elapsed_seconds REAL, cpu_seconds REAL, failure TEXT,
        PRIMARY KEY(job_id, number))""")
    db.commit()


def storage_error(error):
    if isinstance(error, sqlite3.Error):
        return getattr(error, "sqlite_errorname", "sqlite_storage_error")
    if isinstance(error, StorageFailure):
        return str(error)
    return errno.errorcode.get(getattr(error, "errno", None), "filesystem_error")


def submit(store, payload):
    check_space(store.path)
    study = Study.model_validate(payload)
    binding = digest(canonical(payload))
    with store.lock:
        existing = store.db.execute(
            "SELECT job_id FROM uncertainty_jobs WHERE binding=?", (binding,)).fetchone()
        if existing:
            return public(store, store.get(existing[0], uncertainty=True))
        with store.db:
            job = store.enqueue(payload)
            store.db.execute("INSERT INTO uncertainty_jobs VALUES (?,?,?,?)",
                             (job, binding, study.target, binding))
        return public(store, store.get(job, uncertainty=True))


def binding_row(db, job):
    row = db.execute("SELECT target,payload_sha256 FROM uncertainty_jobs WHERE job_id=?",
                     (job,)).fetchone()
    if row is None:
        raise IntegrityFailure("missing campaign binding")
    return row


def verify_binding(db, job, payload, target):
    stored = binding_row(db, job)
    if tuple(stored) != (target, digest(canonical(payload))):
        raise IntegrityFailure("campaign binding mismatch")


def persisted(db, job, target):
    rows = db.execute("""SELECT idx,CASE WHEN length(raw)<=65536 THEN raw END,sha256
                         FROM uncertainty_rows WHERE job_id=? ORDER BY idx LIMIT ?""",
                      (job, target+1)).fetchall()
    for expected, (idx, raw, checksum) in enumerate(rows):
        if raw is None or idx != expected or idx >= target or digest(raw) != checksum:
            raise IntegrityFailure("checkpoint row integrity failure")
    return rows


def validate_row(row, factors):
    try:
        valid = (row["factors"] == factors.tolist() and row["level"] == [100, .1]
                 and digest(row["configuration_json"]) == row["configuration_sha256"]
                 and HEX.fullmatch(row["result_sha256"]) and row["physics"]["passed"] is True
                 and len(row["metrics"]) == 3
                 and all(math.isfinite(value) and value > 0 for value in row["metrics"]))
    except (KeyError, TypeError):
        valid = False
    if not valid:
        raise IntegrityFailure("invalid numerical evidence")


def model_results(db, job, factors, path, evaluator):
    previous = persisted(db, job, len(factors))
    metrics = []
    for idx, coords in enumerate(factors):
        if idx < len(previous):
            row = json.loads(previous[idx][1])
            validate_row(row, coords)
        else:
            check_space(path)
            row = evaluator(coords)
            row["level"] = list(row["level"])
            validate_row(row, coords)
            raw = canonical(row)
            # A failed commit leaves no accepted progress. Replays verify the
            # existing prefix first and continue from the first missing row.
            with db:
                db.execute("INSERT INTO uncertainty_rows VALUES (?,?,?,?)",
                           (job, idx, raw, digest(raw)))
        metrics.append(row["metrics"])
    return np.asarray(metrics)


def campaign(path, job, payload, evaluator=run):
    study = Study.model_validate(payload)
    if authorized_payload(study) != payload:
        raise IntegrityFailure("campaign authorization differs")
    check_space(path)
    with contextlib.closing(sqlite3.connect(path, timeout=2)) as db:
        configure(db)
        verify_binding(db, job, payload, study.target)

        def model(factors):
            return model_results(db, job, factors, path, evaluator)

        name, n, seed = study.study, study.draws, study.seed
        if name == "conditional":
            points = qmc.Sobol(8, scramble=True, rng=np.random.default_rng(seed)).random_base2(
                n.bit_length() - 1)
            first, total = reduced_design(points, model, invariant=(2,))
            estimate = dict(first=first.tolist(), total=total.tolist(), estimator=VERSION)
        elif name == "sobol":
            points = qmc.Sobol(12, scramble=True, rng=np.random.default_rng(seed)).random_base2(
                n.bit_length() - 1)
            a, b = np.split(.95 + .1*points, 2, axis=1)
            hybrids = np.repeat(a[None], 6, axis=0)
            for index in range(6):
                hybrids[index, :, index] = b[:, index]
            values = model(np.concatenate((a, b, *hybrids))).reshape(8, n, 3)
            estimate = dict(sobol(*values[:2], values[2:]), estimator="jansen-pick-freeze")
        else:
            correlation = CORRELATION if name == "correlated" else None
            factors = sample(n, seed, correlation)
            estimate = dict(statistics=summarize(model(factors)),
                            realized_pearson=np.corrcoef(factors, rowvar=False).tolist(),
                            latent_correlation=None if correlation is None else correlation.tolist(),
                            interval_status="SAMPLED_NOT_GUARANTEED")
        rows = persisted(db, job, study.target)
        if len(rows) != study.target:
            raise IntegrityFailure("incomplete evidence")
        return dict(policy=POLICY, study=name, seed=seed, draws=n, evaluations=len(rows),
                    configuration_sha256=study.expected_sha256,
                    source_sha256=study.expected_source_sha256,
                    rows_sha256=digest(canonical([row[2] for row in rows])),
                    parameters=NAMES, outputs=OUTPUTS, qualification_status=GATE,
                    estimate=estimate, **s.FLAGS)


def retry_campaign(operation):
    for attempt in range(3):
        try:
            return operation()
        except sqlite3.OperationalError as error:
            base_code = getattr(error, "sqlite_errorcode", 0) & 0xff
            if attempt == 2 or base_code not in {
                    sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED, sqlite3.SQLITE_IOERR}:
                raise
            time.sleep(2**attempt)


def run_worker(path, job, payload):
    import resource

    if resource.getrlimit(resource.RLIMIT_AS) != (MEMORY, MEMORY):
        raise RuntimeError("missing worker memory limit")
    start = time.process_time()
    try:
        result = retry_campaign(lambda: campaign(path, job, payload))
        return dict(result=result, cpu_seconds=time.process_time()-start)
    except (sqlite3.Error, StorageFailure, OSError) as error:
        return dict(failure=storage_error(error), cpu_seconds=time.process_time()-start)
    except HTTPException as error:
        failure = "source_binding_mismatch" if error.status_code == 409 else "scientific_authorization_blocked"
        return dict(failure=failure, cpu_seconds=time.process_time()-start)
    except (IntegrityFailure, ValidationError):
        return dict(failure="checkpoint_integrity_failure", cpu_seconds=time.process_time()-start)


def execute(store, job, payload):
    """Dispatch through the existing fenced worker and cancellation slot."""
    start = time.monotonic()
    with tempfile.TemporaryDirectory() as directory:
        output = Path(directory) / "worker-result.json"
        with store.lock:
            state = store.get(job, uncertainty=True)["state"]
            if state == "cancelling" or store.stop.is_set():
                store.finish(job, "cancelled" if state == "cancelling" else "interrupted",
                             uncertainty_timing=(0, None, None))
                return
            store.proc = subprocess.Popen(
                [sys.executable, "-m", "electrochem.orchestration.worker_guard",
                 str(os.getpid()), "prlimit", f"--as={MEMORY}:{MEMORY}", "--",
                 sys.executable, "-m", __name__, str(store.path.resolve()), job, str(output)],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                text=True, start_new_session=True,
                env=dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1",
                         MKL_NUM_THREADS="1"))
            proc = store.proc
        timed_out = False
        try:
            proc.communicate(canonical(payload), timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            timed_out = True
        finally:
            with store.lock:
                store.kill()
            proc.wait()
        elapsed = time.monotonic() - start
        with store.lock:
            if store.get(job, uncertainty=True)["state"] == "cancelling" or store.stop.is_set():
                store.finish(job, "cancelled" if store.get(job, uncertainty=True)["state"] == "cancelling" else "interrupted",
                             uncertainty_timing=(elapsed, None, None))
                return
            if timed_out or proc.returncode:
                failure = "wall_clock_limit" if timed_out else "worker_exit"
                state = "interrupted" if proc.returncode < 0 and not timed_out else "failed"
                store.finish(job, state, uncertainty_timing=(elapsed, None, failure))
                return
            envelope = json.loads(output.read_text())
            cpu = envelope["cpu_seconds"]
            if not math.isfinite(cpu) or cpu < 0:
                raise IntegrityFailure("invalid CPU measurement")
            if "failure" in envelope:
                store.finish(job, "failed", uncertainty_timing=(elapsed, cpu, envelope["failure"]))
                return
            result = envelope["result"]
            verify_result(store.db, job, payload, result)
            store.finish(job, "succeeded", result, uncertainty_timing=(elapsed, cpu, None))


def verify_result(db, job, payload, result):
    target = Study.model_validate(payload).target
    verify_binding(db, job, payload, target)
    rows = persisted(db, job, target)
    expected = dict(policy=POLICY, study=payload["study"], seed=payload["seed"],
                    draws=payload["draws"], evaluations=target,
                    configuration_sha256=payload["expected_sha256"],
                    source_sha256=payload["expected_source_sha256"],
                    rows_sha256=digest(canonical([r[2] for r in rows])),
                    qualification_status=GATE, **s.FLAGS)
    if len(rows) != target or any(result.get(k) != v for k, v in expected.items()):
        raise IntegrityFailure("result integrity failure")
    return rows


def public(store, row):
    job = row["id"]
    target, _ = binding_row(store.db, job)
    payload = json.loads(row["payload"])
    verify_binding(store.db, job, payload, target)
    progress = len(persisted(store.db, job, target))
    attempts = [dict(a) for a in store.db.execute(
        """SELECT number,state,elapsed_seconds,cpu_seconds,failure FROM uncertainty_attempts
           WHERE job_id=? ORDER BY number""", (job,))]
    return dict(id=job, state=row["state"], study=payload["study"],
                configuration_sha256=payload["expected_sha256"],
                source_sha256=payload["expected_source_sha256"],
                completed_evaluations=progress, total_evaluations=target,
                qualification_status=GATE, attempts=attempts,
                storage_error=store.storage_fault, **s.FLAGS)


def attach(app):
    app.state.uncertainty_jobs = True

    @app.middleware("http")
    async def local_peer(request, call_next):
        if request.url.path.startswith("/v1/uncertainty/"):
            peer = request.client
            try:
                local = peer is not None and ipaddress.ip_address(peer.host).is_loopback
            except ValueError:
                local = False
            if not local:
                return JSONResponse({"detail": "local peer required"}, status_code=403)
        return await call_next(request)

    def lookup(store, job):
        return store.get(job, uncertainty=True)

    def checked(operation):
        try:
            return operation()
        except (sqlite3.Error, StorageFailure) as error:
            raise HTTPException(503, storage_error(error)) from error
        except (IntegrityFailure, ValueError, KeyError, TypeError) as error:
            raise HTTPException(503, "uncertainty evidence integrity failure") from error

    @app.get("/v1/uncertainty/execution-policy")
    def policy():
        return dict(policy=POLICY, source_sha256=source_sha256(), studies=BLOCKS,
                    max_draws=16, wall_seconds=TIMEOUT, max_address_space_bytes=MEMORY,
                    qualification_status=GATE, **s.FLAGS)

    @app.post("/v1/uncertainty/jobs", status_code=202,
              openapi_extra={"requestBody": {"required": True, "content": {
                  "application/json": {"schema": Study.model_json_schema()}}}})
    async def create(request: Request):
        fields = dict(study=str, draws=int, seed=int, raw=str, expected_sha256=str,
                      expected_source_sha256=str, exploratory_consent=bool,
                      assumed_consent=bool, qualification_consent=bool)
        raw = await s.body(request, fields)
        try:
            study = Study.model_validate(raw)
        except ValidationError as error:
            raise HTTPException(422, "unsupported uncertainty request") from error
        if sys.platform != "linux":
            raise HTTPException(503, "resource enforcement unavailable")
        return await run_in_threadpool(
            lambda: checked(lambda: submit(app.state.store, authorized_payload(study))))

    @app.get("/v1/uncertainty/jobs/{job}")
    def status(job: str):
        store = app.state.store
        with store.lock:
            return checked(lambda: public(store, lookup(store, job)))

    @app.post("/v1/uncertainty/jobs/{job}/cancel")
    def cancel(job: str):
        store = app.state.store
        with store.lock:
            return checked(lambda: public(store, store.cancel_row(lookup(store, job), uncertainty=True)))

    @app.post("/v1/uncertainty/jobs/{job}/resume", status_code=202)
    def resume(job: str):
        store = app.state.store

        def requeue():
            row = lookup(store, job)
            record = public(store, row)
            attempts = record["attempts"]
            failure = (attempts[-1]["failure"] or "") if attempts else ""
            storage_recoverable = (failure.startswith(("SQLITE_IOERR", "SQLITE_BUSY", "SQLITE_LOCKED"))
                                   or failure in {"SQLITE_FULL", "ENOSPC", "EIO", "insufficient_disk_space",
                                                  "wal_unavailable", "full_sync_unavailable"})
            if (len(attempts) >= MAX_ATTEMPTS or
                    not (row["state"] == "interrupted" or row["state"] == "failed" and storage_recoverable)):
                raise HTTPException(409, "job cannot resume")
            if store.storage_fault:
                raise HTTPException(503, store.storage_fault)
            check_space(store.path)
            payload = json.loads(row["payload"])
            if authorized_payload(Study.model_validate(payload)) != payload:
                raise IntegrityFailure("campaign authorization differs")
            with store.db:
                store.db.execute("UPDATE jobs SET state='queued',finished=NULL WHERE id=?", (job,))
            return public(store, store.get(job, uncertainty=True))

        with store.lock:
            return checked(requeue)

    @app.delete("/v1/uncertainty/jobs/{job}")
    def delete(job: str):
        return checked(lambda: app.state.store.delete(job, uncertainty=True))

    def result_or_export(job, export):
        store = app.state.store
        with store.lock:
            row = lookup(store, job)
            if row["state"] != "succeeded":
                raise HTTPException(409, "result unavailable")
            raw = row["result"]
            if not raw or digest(raw) != row["result_hash"]:
                raise IntegrityFailure("result hash mismatch")
            result = json.loads(raw)
            payload = json.loads(row["payload"])
            rows = verify_result(store.db, job, payload, result)
            if not export:
                return result
            data = canonical(dict(result=result, result_sha256=row["result_hash"],
                                  rows=[dict(index=i, sha256=h, record=json.loads(r))
                                        for i, r, h in rows]))
            return Response(data, media_type="application/json", headers={
                "Content-Disposition": 'attachment; filename="uncertainty-evidence.json"',
                "X-Evidence-SHA256": digest(data)})

    @app.get("/v1/uncertainty/jobs/{job}/result")
    def result(job: str):
        return checked(lambda: result_or_export(job, False))

    @app.get("/v1/uncertainty/jobs/{job}/evidence")
    def evidence(job: str):
        return checked(lambda: result_or_export(job, True))


if __name__ == "__main__":
    destination = Path(sys.argv[3])
    outcome = run_worker(sys.argv[1], sys.argv[2], json.load(sys.stdin))
    destination.write_text(canonical(outcome))
