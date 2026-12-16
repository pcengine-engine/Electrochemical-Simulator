"""Opt-in authenticated interpretation endpoint over audited stored diagnostics."""
import os
from fastapi import HTTPException
from .diagnostics_app import create_app as parent
from ..interpretation_extended import _extend


def create_app(path,token):
    app=parent(path,token)
    diagnostics=next(r.endpoint for r in app.routes if r.path=='/v1/jobs/{key}/diagnostics/{role}')
    @app.get('/v1/jobs/{key}/interpretation/{role}')
    def interpretation(key:str,role:str):
        d=diagnostics(key,role)
        try: return _extend(d)
        except Exception: raise HTTPException(503,'interpretation evidence failure')
    return app


def factory():
    return create_app(os.environ.get('PHYSIMESH_JOB_DB','physimesh-jobs.sqlite3'),os.environ.get('PHYSIMESH_API_TOKEN',''))
