Stage 7F initial opt-in workbench. Existing backend and legacy UI unchanged.
Linux, local single user only. Install requirements-api.txt (includes requirements.txt).
Set PHYSIMESH_API_TOKEN to a strong random token in both terminals; set PHYSIMESH_JOB_DB in backend terminal.
Backend: python -m uvicorn electrochem.api.secure_app:factory --factory --host 127.0.0.1 --port 8000 --workers 1
Frontend: python -m streamlit run app_stage7f.py --server.address 127.0.0.1 --server.port 8501
Optional PHYSIMESH_API_PORT selects local backend port. Never expose either service publicly.
Load synthetic reference, interpret, inspect findings, explicitly consent, submit, refresh history, inspect results and export CSV. No predictive authorization. Streamlit unavailable in qualification environment; actual client-to-live-backend tested, browser UI not qualified.
