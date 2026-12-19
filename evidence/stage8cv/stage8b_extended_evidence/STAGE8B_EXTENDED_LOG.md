# Stage 8B extended interpretation

Added final-sample thermodynamic and kinetic claims, transport timescale and depletion claims, unresolved hypotheses, proposed experimental evidence and authenticated interpretation endpoint. Existing source unchanged. Six focused tests and one integrated API test passed. Initial combined attempt timed out and is not counted. Stage 8A qualification remains open; no regime classification, experimental validation, predictive authorization or quantified confidence. Full regression pending.

Launch locally with PHYSIMESH_API_TOKEN and PHYSIMESH_JOB_DB set: `python -m uvicorn electrochem.api.interpretation_app:factory --factory --host 127.0.0.1 --port 8000 --workers 1`.
