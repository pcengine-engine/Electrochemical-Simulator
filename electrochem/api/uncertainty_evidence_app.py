"""Opt-in authenticated read-only qualification evidence; no job dispatch."""
import hashlib,json
from pathlib import Path
from fastapi import HTTPException
from .secure_app import secure_app

def create_app(path,token,evidence_path,expected_sha256):
    app=secure_app(path,token)
    @app.get('/v1/uncertainty/qualification')
    def qualification():
        try:
            raw=Path(evidence_path).read_bytes()
            if len(raw)>2_000_000 or hashlib.sha256(raw).hexdigest()!=expected_sha256: raise ValueError()
            data=json.loads(raw)
        except (OSError,ValueError): raise HTTPException(503,'qualification evidence unavailable')
        return dict(evidence=data,sha256=expected_sha256,experimental_validity='NOT_VALIDATED',predictive_authorized=False,status='QUALIFICATION_OPEN')
    return app
