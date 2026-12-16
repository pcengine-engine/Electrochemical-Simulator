import os
from .advanced_postprocess import create_app
app=create_app(os.environ.get('PHYSIMESH_JOB_DB','physimesh-jobs.sqlite3'))
