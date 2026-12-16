"""Opt-in reasoning API, retaining the authenticated parent routes."""
import os
from fastapi import HTTPException
from .interpretation_app import create_app as parent
from ..interpretation_reasoning import _reason

def create_app(path,token):
    app=parent(path,token)
    diagnostics=next(r.endpoint for r in app.routes if r.path=='/v1/jobs/{key}/diagnostics/{role}')
    @app.get('/v1/jobs/{key}/reasoning/{role}')
    def reasoning(key:str,role:str):
        d=diagnostics(key,role)
        try: return _reason(d)
        except Exception: raise HTTPException(503,'reasoning evidence failure')
    return app

def factory(): return create_app(os.environ.get('PHYSIMESH_JOB_DB','physimesh-jobs.sqlite3'),os.environ.get('PHYSIMESH_API_TOKEN',''))
