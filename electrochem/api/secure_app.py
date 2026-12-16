"""Opt-in local authenticated API. Use one worker, loopback only."""
import os, secrets
from fastapi import Request
from starlette.responses import JSONResponse
from .advanced_postprocess import create_app

def secure_app(path, token):
    if not isinstance(token,str) or len(token)<32 or not token.isascii() or any(c.isspace() for c in token):
        raise RuntimeError('A strong local API token is required')
    app=create_app(path)
    @app.middleware('http')
    async def guard(request:Request, call_next):
        headers=request.headers.getlist('authorization')
        expected='Bearer '+token
        if len(headers)!=1 or not secrets.compare_digest(headers[0].encode('utf-8'),expected.encode('ascii')):
            return JSONResponse({'detail':'authentication required'},401,headers={'WWW-Authenticate':'Bearer','Cache-Control':'no-store'})
        if request.headers.get('origin') is not None:
            return JSONResponse({'detail':'cross-origin requests disabled'},403)
        response=await call_next(request)
        response.headers['Cache-Control']='no-store'
        response.headers['X-Content-Type-Options']='nosniff'
        return response
    return app

def factory():
    app = secure_app(os.environ.get('PHYSIMESH_JOB_DB','physimesh-jobs.sqlite3'),
                     os.environ.get('PHYSIMESH_API_TOKEN',''))
    if os.environ.get('PHYSIMESH_UNCERTAINTY_EXECUTION') == '1':
        from .uncertainty_execution import attach
        attach(app)
    return app
