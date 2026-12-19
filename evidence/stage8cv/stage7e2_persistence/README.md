Run from source: PHYSIMESH_JOB_DB=/absolute/path/jobs.sqlite3 python -m uvicorn electrochem.api.persistent_jobs:app --host 127.0.0.1 --port 8000 --workers 1
Local Linux only. FIFO, 16 retained jobs. Queued jobs resume; running jobs marked interrupted on restart. Do not restart after abrupt death until old worker has exited. No public deployment.
