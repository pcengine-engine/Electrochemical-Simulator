"""Local single-server FIFO scheduler. SQLite is authoritative; interrupted jobs fail closed."""
import contextlib, fcntl, hashlib, json, os, re, signal, sqlite3, subprocess, sys, tempfile, threading, time, uuid
import shutil
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from . import service as s
from ..orchestration.integrated_qualification import MEMORY,TIMEOUT

TERMINAL=('succeeded','failed','cancelled','interrupted')
JOB_TABLES=('binary_arrays','binary_records','scientific_results','uncertainty_rows','uncertainty_attempts','uncertainty_jobs','generalized_jobs','jobs')
DEFAULT_STORAGE_BYTES=2 * 1024**3
JOB_RESERVE_BYTES=128 * 1024**2
MIN_FREE_BYTES=256 * 1024**2
MILESTONES=('authorization_verified','solver_completed','physics_verified','convergence_verified','refinement_completed')
def encode(x): return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False)
def digest(x): return hashlib.sha256(x.encode()).hexdigest()
class Store:
    def __init__(self,path,scientific=False,uncertainty=False,generalized=False):
        self.scientific=scientific
        self.uncertainty=uncertainty
        self.generalized=generalized
        self.storage_fault=None
        self.path=Path(path); self.path.parent.mkdir(parents=True,exist_ok=True)
        self.owner=open(str(path)+'.lock','a')
        try:fcntl.flock(self.owner,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except Exception:self.owner.close();raise
        self.lock=threading.RLock(); self.stop=threading.Event(); self.proc=None; self.active=None
        self.db=sqlite3.connect(path,check_same_thread=False); self.db.row_factory=sqlite3.Row
        self.db.execute('PRAGMA journal_mode=WAL'); self.db.execute('PRAGMA synchronous=FULL')
        self.db.execute('CREATE TABLE IF NOT EXISTS jobs (seq INTEGER PRIMARY KEY AUTOINCREMENT,id TEXT UNIQUE,state TEXT,payload TEXT,created REAL,finished REAL,events TEXT,result TEXT,result_hash TEXT)')
        from . import uncertainty_execution as u
        if uncertainty or generalized:u.configure(self.db)
        u.schema(self.db)
        self.db.execute('''CREATE TABLE IF NOT EXISTS generalized_jobs (
            job_id TEXT PRIMARY KEY, payload_sha256 TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
            elapsed_seconds REAL, cpu_seconds REAL, failure TEXT)''')
        with self.db:
            self.db.execute("""UPDATE jobs SET state='cancelled',finished=?
                WHERE state='cancelling' AND (id IN (SELECT job_id FROM uncertainty_jobs)
                                             OR id IN (SELECT job_id FROM generalized_jobs))""",
                (time.time(),))
            self.db.execute("UPDATE jobs SET state='interrupted',finished=? WHERE state IN ('running','cancelling')",
                            (time.time(),))
            self.db.execute("""UPDATE uncertainty_attempts SET state='interrupted',failure='server_restart'
                WHERE state='running'""")
            if uncertainty:
                self.db.execute("""UPDATE jobs SET state='queued',finished=NULL WHERE state='interrupted'
                    AND EXISTS (SELECT 1 FROM uncertainty_jobs WHERE job_id=jobs.id)
                    AND (SELECT count(*) FROM uncertainty_attempts WHERE job_id=jobs.id)<?""",
                    (u.MAX_ATTEMPTS,))
            self.db.execute("""UPDATE generalized_jobs SET failure='server_restart'
                WHERE job_id IN (SELECT id FROM jobs WHERE state='interrupted') AND failure IS NULL""")
            if generalized:
                from ..generalized.api import MAX_ATTEMPTS
                self.db.execute("""UPDATE jobs SET state='queued',finished=NULL,events='[]' WHERE state='interrupted'
                    AND id IN (SELECT job_id FROM generalized_jobs WHERE attempts<?)""", (MAX_ATTEMPTS,))
        self.db.execute('CREATE TABLE IF NOT EXISTS scientific_results (job_id TEXT PRIMARY KEY, raw TEXT NOT NULL, sha256 TEXT NOT NULL)'); self.db.commit()
        from .binary_results import schema
        schema(self.db)
        self.thread=threading.Thread(target=self.loop,daemon=True); self.thread.start()
    def get(self,k,*,uncertainty=False,generalized=False):
        r=self.db.execute("""SELECT jobs.* FROM jobs WHERE id=? AND
            EXISTS (SELECT 1 FROM uncertainty_jobs WHERE job_id=jobs.id)=? AND
            EXISTS (SELECT 1 FROM generalized_jobs WHERE job_id=jobs.id)=?""",
                          (k,uncertainty,generalized)).fetchone()
        if r is None: raise HTTPException(404,'unknown job')
        return r
    def public(self,r):
        return dict(id=r['id'],state=r['state'],created_at=r['created'],finished_at=r['finished'],configuration_sha256=json.loads(r['payload'])['expected_sha256'],milestones=json.loads(r['events']),**s.FLAGS)
    def enqueue(self,p):
        if self.storage_fault:raise HTTPException(503,self.storage_fault)
        storage=self.storage()
        reserve=(storage['pending_jobs']+1)*JOB_RESERVE_BYTES
        if storage['used_bytes']+reserve>storage['budget_bytes']:
            raise HTTPException(429,'Simulation storage budget reached. Archive completed simulations to make room.')
        if storage['free_bytes']<MIN_FREE_BYTES+reserve:
            raise HTTPException(507,'Insufficient free disk space for a new simulation.')
        k=uuid.uuid4().hex
        self.db.execute('INSERT INTO jobs(id,state,payload,created,events) VALUES(?,?,?,?,?)',(k,'queued',encode(p),time.time(),'[]'))
        return k
    def storage(self):
        size=self.db.execute('PRAGMA page_size').fetchone()[0]
        pages=self.db.execute('PRAGMA page_count').fetchone()[0]
        free_pages=self.db.execute('PRAGMA freelist_count').fetchone()[0]
        pending=self.db.execute("SELECT count(*) FROM jobs WHERE state IN ('queued','running','cancelling')").fetchone()[0]
        budget=int(os.environ.get('PHYSIMESH_JOB_STORAGE_BYTES') or DEFAULT_STORAGE_BYTES)
        return dict(used_bytes=(pages-free_pages)*size,budget_bytes=budget,
                    free_bytes=shutil.disk_usage(self.path.parent).free,
                    pending_jobs=pending,reserve_bytes=JOB_RESERVE_BYTES,
                    min_free_bytes=MIN_FREE_BYTES)
    def job_kind(self,key):
        return dict(uncertainty=bool(self.db.execute('SELECT 1 FROM uncertainty_jobs WHERE job_id=?',(key,)).fetchone()),
                    generalized=bool(self.db.execute('SELECT 1 FROM generalized_jobs WHERE job_id=?',(key,)).fetchone()))
    def archive(self,key):
        with self.lock:
            kind=self.job_kind(key)
            row=self.get(key,**kind)
            if row['state']!='succeeded':raise HTTPException(409,'Only completed simulations can be archived')
            directory=self.path.parent/'archives'
            directory.mkdir(exist_ok=True)
            target=directory/(key+'.sqlite')
            if not target.exists():
                fd,temporary=tempfile.mkstemp(prefix=key+'.',suffix='.tmp',dir=directory)
                os.close(fd)
                try:
                    with contextlib.closing(sqlite3.connect(temporary)) as archive, archive:
                        for table in JOB_TABLES:
                            schema=self.db.execute('SELECT sql FROM sqlite_master WHERE type=? AND name=?',('table',table)).fetchone()[0]
                            archive.execute(schema)
                            column='id' if table=='jobs' else 'job_id'
                            rows=self.db.execute(f'SELECT * FROM {table} WHERE {column}=?',(key,))
                            placeholders=','.join('?' for _ in rows.description)
                            archive.executemany(f'INSERT INTO {table} VALUES ({placeholders})',rows)
                        if archive.execute('PRAGMA integrity_check').fetchone()[0]!='ok':
                            raise HTTPException(503,'Archive integrity check failed')
                    os.replace(temporary,target)
                finally:
                    if os.path.exists(temporary):os.unlink(temporary)
            with contextlib.closing(sqlite3.connect(f'{target.resolve().as_uri()}?mode=ro',uri=True)) as verified:
                saved=verified.execute('SELECT state,payload,result_hash FROM jobs WHERE id=?',(key,)).fetchone()
                if saved!=tuple(row[column] for column in ('state','payload','result_hash')) or verified.execute('PRAGMA integrity_check').fetchone()[0]!='ok':
                    raise HTTPException(503,'Archive does not match the saved simulation')
            self.delete(key,**kind)
            return {'id':key,'bytes':target.stat().st_size}
    def purge_failed(self):
        with self.lock:
            keys=[r[0] for r in self.db.execute("SELECT id FROM jobs WHERE state IN ('failed','cancelled')")]
            for key in keys:self.delete(key,**self.job_kind(key))
            return {'deleted':keys}
    def submit(self,p):
        with self.lock:
            with self.db:k=self.enqueue(p)
            return self.public(self.get(k))
    def finish(self,k,state,out=None,scientific=None,optimized=None,uncertainty_timing=None,
               generalized_timing=None):
        raw=encode(out) if out is not None else None
        with self.db:
            if scientific is not None:
                self.db.execute('INSERT INTO scientific_results VALUES(?,?,?)',(k,scientific,digest(scientific)))
            if optimized is not None:
                from .binary_results import save
                save(self.db,k,scientific,optimized,out)
            if uncertainty_timing is not None:
                self.db.execute("""UPDATE uncertainty_attempts
                    SET state=?,elapsed_seconds=?,cpu_seconds=?,failure=? WHERE job_id=? AND state='running'""",
                    (state,*uncertainty_timing,k))
            if generalized_timing is not None:
                self.db.execute('''UPDATE generalized_jobs SET elapsed_seconds=?,cpu_seconds=?,failure=?
                    WHERE job_id=?''', (*generalized_timing,k))
            self.db.execute('UPDATE jobs SET state=?,finished=?,result=?,result_hash=? WHERE id=?',(state,time.time(),raw,digest(raw) if raw else None,k))
    def cancel_row(self,r,*,uncertainty=False,generalized=False):
        k=r['id']
        if r['state']=='queued':self.finish(k,'cancelled')
        elif r['state']=='running':
            with self.db:self.db.execute("UPDATE jobs SET state='cancelling' WHERE id=?",(k,))
            self.kill()
        return self.get(k,uncertainty=uncertainty,generalized=generalized)
    def cancel(self,k):
        with self.lock:
            return self.public(self.cancel_row(self.get(k)))
    def delete(self,key,*,uncertainty=False,generalized=False):
        with self.lock:
            if self.get(key,uncertainty=uncertainty,generalized=generalized)['state'] not in TERMINAL:raise HTTPException(409,'job active')
            with self.db:
                self.db.execute('DELETE FROM binary_arrays WHERE job_id=?',(key,))
                self.db.execute('DELETE FROM binary_records WHERE job_id=?',(key,))
                self.db.execute('DELETE FROM scientific_results WHERE job_id=?',(key,))
                self.db.execute('DELETE FROM uncertainty_rows WHERE job_id=?',(key,))
                self.db.execute('DELETE FROM uncertainty_attempts WHERE job_id=?',(key,))
                self.db.execute('DELETE FROM uncertainty_jobs WHERE job_id=?',(key,))
                self.db.execute('DELETE FROM generalized_jobs WHERE job_id=?',(key,))
                self.db.execute('DELETE FROM jobs WHERE id=?',(key,))
            return {'deleted':True}
    def kill(self):
        if self.proc and self.proc.poll() is None:
            try:os.killpg(self.proc.pid,signal.SIGKILL)
            except ProcessLookupError:pass
    def loop(self):
        from . import uncertainty_execution as u
        if self.generalized:
            from ..generalized import api as g
        while not self.stop.wait(.05):
            with self.lock:
                if self.storage_fault:
                    continue
                try:
                    r=self.db.execute("""SELECT jobs.*, uncertainty_jobs.job_id IS NOT NULL AS is_uncertainty,
                        generalized_jobs.job_id IS NOT NULL AS is_generalized
                        FROM jobs LEFT JOIN uncertainty_jobs ON jobs.id=uncertainty_jobs.job_id
                        LEFT JOIN generalized_jobs ON jobs.id=generalized_jobs.job_id
                        WHERE state='queued' AND (? OR uncertainty_jobs.job_id IS NULL)
                        AND (? OR generalized_jobs.job_id IS NULL)
                        ORDER BY seq LIMIT 1""",(self.uncertainty,self.generalized)).fetchone()
                except sqlite3.Error as error:
                    self.storage_fault=u.storage_error(error)
                    continue
                if r is None or not s.slot.acquire(False):
                    continue
                k=r['id']
                try:
                    with self.db:
                        self.db.execute("UPDATE jobs SET state='running' WHERE id=?",(k,))
                        if r['is_uncertainty']:
                            self.db.execute("""INSERT INTO uncertainty_attempts(job_id,number,state)
                                SELECT ?,count(*)+1,'running' FROM uncertainty_attempts WHERE job_id=?""",(k,k))
                        if r['is_generalized']:
                            self.db.execute('''UPDATE generalized_jobs SET attempts=attempts+1,
                                elapsed_seconds=NULL,cpu_seconds=NULL,failure=NULL WHERE job_id=?''',(k,))
                except sqlite3.Error as error:
                    self.storage_fault=u.storage_error(error)
                    s.slot.release()
                    continue
                self.active=k
            try:
                if r['is_uncertainty']:
                    u.execute(self,k,json.loads(r['payload']))
                elif r['is_generalized']:
                    g.execute_job(self,k,r['payload'])
                else:
                    self.run(k,json.loads(r['payload']))
            except Exception as error:
                try:
                    with self.lock:
                        state=('cancelled' if self.get(k,uncertainty=bool(r['is_uncertainty']),
                                                       generalized=bool(r['is_generalized']))['state']=='cancelling'
                               else 'interrupted' if self.stop.is_set() else 'failed')
                        timing=None
                        if r['is_uncertainty']:
                            if isinstance(error,(sqlite3.Error,OSError,u.StorageFailure)):
                                failure=u.storage_error(error)
                            elif isinstance(error,u.IntegrityFailure):
                                failure='checkpoint_integrity_failure'
                            else:
                                failure='worker_error'
                            timing=(None,None,failure)
                        generalized_timing=(None,None,g.failure_code(error)) if r['is_generalized'] else None
                        self.finish(k,state,uncertainty_timing=timing,generalized_timing=generalized_timing)
                except sqlite3.Error as storage:
                    with self.lock:
                        self.storage_fault=u.storage_error(storage)
            finally:
                with self.lock:
                    self.proc=None
                    self.active=None
                    s.slot.release()
    def run(self,k,p):
        a=authorize(p)
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'out'; events=Path(d)/'events'; scientific=Path(d)/'scientific'
            with self.lock:
                if self.stop.is_set() or self.get(k)['state']=='cancelling':self.finish(k,'cancelled' if self.get(k)['state']=='cancelling' else 'interrupted');return
                self.proc=subprocess.Popen([sys.executable,'-m','electrochem.orchestration.worker_guard',str(os.getpid()),'prlimit',f'--as={MEMORY}:{MEMORY}','--',sys.executable,'-m','electrochem.orchestration.integrated_qualification',str(out),str(events)]+([str(scientific),str(Path(d)/'optimized')] if self.scientific=='binary' else [str(scientific)] if self.scientific else []),stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,text=True,start_new_session=True,env=dict(os.environ,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1'))
                proc=self.proc
            proc.stdin.write(encode([a.configuration_json,p['expected_sha256']]));proc.stdin.close(); start=time.monotonic()
            try:
                while True:
                    names=events.read_text().splitlines() if events.exists() else []
                    if names!=list(MILESTONES[:len(names)]):raise ValueError('invalid milestone sequence')
                    with self.lock:
                        with self.db:self.db.execute('UPDATE jobs SET events=? WHERE id=?',(encode(names),k))
                        if self.stop.is_set() or time.monotonic()-start>TIMEOUT:self.kill();raise TimeoutError()
                    if proc.poll() is not None:
                        # Read once more after exit to avoid missing the final event.
                        names=events.read_text().splitlines() if events.exists() else []
                        with self.lock:
                            with self.db:self.db.execute('UPDATE jobs SET events=? WHERE id=?',(encode(names),k))
                        break
                    time.sleep(.05)
                with self.lock:
                    if self.get(k)['state']=='cancelling':self.finish(k,'cancelled');return
                    result=json.loads(out.read_text())
                    if proc.returncode or names!=list(MILESTONES) or result.get('status')!='BOUNDED_INTEGRATION_PASS' or result.get('configuration_sha256')!=p['expected_sha256']:raise ValueError('qualification failed')
                    raw=None
                    if self.scientific:
                        from .scientific_results import validate
                        if scientific.stat().st_size>64*1024**2:raise ValueError('scientific output too large')
                        raw=scientific.read_text(); validate(raw,result,p['expected_sha256'])
                    optimized=None
                    if self.scientific=='binary':
                        op=Path(d)/'optimized'
                        if op.stat().st_size>64*1024**2:raise ValueError('optimized output too large')
                        optimized=op.read_text()
                    self.finish(k,'succeeded',dict(result,**s.FLAGS),raw,optimized)
            finally:
                with self.lock:self.kill()
                proc.wait()
    def close(self):
        self.stop.set()
        with self.lock:self.kill()
        self.thread.join();self.db.close();self.owner.close()

def authorize(p):
    if not re.fullmatch('[0-9a-f]{64}',p['expected_sha256']):raise HTTPException(400,'invalid fingerprint')
    a=s.authorize_reference_cv(p['raw'],expected_sha256=p['expected_sha256'],exploratory_consent=p['exploratory_consent'],assumed_consent=p['assumed_consent'])
    if a.status!='EXPLORATORY_READY' or p['qualification_consent'] is not True:raise HTTPException(422,'scientific authorization blocked')
    return a

def create_app(path,scientific=False):
    @contextlib.asynccontextmanager
    async def lifespan(app):
        app.state.store=Store(path,scientific=scientific,uncertainty=getattr(app.state,"uncertainty_jobs",False),
                              generalized=getattr(app.state,"generalized_jobs",False))
        try:yield
        finally:app.state.store.close()
    app=FastAPI(title='PHYSIMESH persistent local API',version='1.2',lifespan=lifespan)
    app.include_router(s.app.router)
    def store():return app.state.store
    @app.post('/v1/jobs',status_code=202)
    async def submit(request:Request):
        p=await s.body(request,s.FIELDS);authorize(p)
        if sys.platform!='linux':raise HTTPException(503,'resource enforcement unavailable')
        return store().submit(p)
    @app.get('/v1/jobs/{key}')
    def status(key:str):
        x=store()
        with x.lock:return x.public(x.get(key))
    @app.get('/v1/jobs/{key}/result')
    def result(key:str):
        x=store()
        with x.lock:
            r=x.get(key)
            if r['state']!='succeeded':raise HTTPException(409,'result unavailable')
            if digest(r['result'])!=r['result_hash']:raise HTTPException(503,'result integrity failure')
            return json.loads(r['result'])
    @app.post('/v1/jobs/{key}/cancel')
    def cancel(key:str):return store().cancel(key)
    @app.delete('/v1/jobs/{key}')
    def delete(key:str):
        return store().delete(key)
    @app.get('/v1/storage')
    def storage():
        x=store()
        with x.lock:
            jobs=[dict(row,kind=x.job_kind(row['id'])) for row in x.db.execute('SELECT id,state,created,finished FROM jobs ORDER BY seq DESC')]
            archives=[{'id':p.stem,'bytes':p.stat().st_size} for p in sorted((x.path.parent/'archives').glob('*.sqlite'))]
            return {**x.storage(),'jobs':jobs,'archives':archives}
    @app.post('/v1/storage/purge-failed')
    def purge_failed():
        return store().purge_failed()
    @app.post('/v1/storage/archive/{key}')
    def archive(key:str):
        if not re.fullmatch('[a-f0-9]{32}',key):raise HTTPException(404,'Unknown job')
        return store().archive(key)
    @app.get('/v1/storage/archive/{key}')
    def archived_file(key:str):
        from fastapi.responses import FileResponse
        if not re.fullmatch('[a-f0-9]{32}',key):raise HTTPException(404,'Unknown archive')
        path=store().path.parent/'archives'/(key+'.sqlite')
        if not path.is_file():raise HTTPException(404,'Unknown archive')
        return FileResponse(path,filename=key+'.sqlite',media_type='application/vnd.sqlite3')
    if scientific:
        from .scientific_results import attach
        attach(app,store)
    if scientific=='binary':
        from .binary_results import attach
        attach(app,store)
    return app
app=create_app(os.environ.get('PHYSIMESH_JOB_DB','physimesh-jobs.sqlite3'))
