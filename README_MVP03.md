# PHYSIMESH MVP 0.3 Alpha

Developed by PhysiCore Engine. This release adds numerical verification and deterministic uniform-mesh selection to the preserved MVP 0.2 application.

## Install and launch

Python 3.12 is recommended. Extract the complete source ZIP, open a terminal in its directory, then run:

    python install_physimesh.py --help
    python -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
    .venv/bin/python -m streamlit run app.py

Windows: use `.venv\Scripts\python.exe` instead of `.venv/bin/python`; desktop installer launchers are also in `installers/`. Installation requires network access to dependency packages. The Python installer is source-based, not a signed native application. On an iPad, access an instance hosted on a computer/server in Safari; this release has not been deployed and does not install Python/Streamlit natively on iPad.

## Reproduce numerical evidence

On the Stage 8CV source tree, install the API requirements in a fresh Python
environment before collecting the full test suite. Use Linux for the
authenticated job-service tests.

    .venv/bin/python -m pip install -r requirements-api.txt
    .venv/bin/python -m pytest -q
    .venv/bin/python verify.py simulate --config examples/mvp03_alpha.yaml --out results/alpha
    .venv/bin/python -m pytest tests/test_mvp03_acceptance.py --junitxml=reports/mvp03/acceptance_junit.xml
    .venv/bin/python scripts/certify_mvp03_acceptance.py
    .venv/bin/python verify.py verify --config examples/mvp03_alpha.yaml --policy examples/mvp03_verification_policy.json --out results/verification
    .venv/bin/python verify.py optimise --config examples/mvp03_alpha.yaml --policy examples/mvp03_verification_policy.json --candidates examples/mvp03_mesh_candidates.json --reference reports/mvp03/verified_reference/verification_report.json --out results/optimisation

Saved evidence is under `reports/mvp03/`; the acceptance certificate is tied to numerical source hashes. Changing source requires re-executing acceptance and verification. A forward solve alone is UNVERIFIED. Consult verify.py --help for command options.

See DELIVERY_MVP03.md for equations, evidence, numerical scope and limitations; IMPLEMENTATION_STATUS.md for sprint status. Previous mathematical dossiers and MVP 0.2 documentation remain available. The report schema retains model_version 0.2.0 for compatibility and separately identifies software_version 0.3.0a2.

## Current Alpha qualification audit

Read reports/mvp03_alpha/ALPHA_QUALIFICATION_REPORT.md. The app now starts in the corrected Alpha face solver, automatically refreshes valid edited inputs after a first run, and can execute independent verification/mesh selection. Select the peak cycle for multi-cycle qualification. A changed input invalidates its previous qualification; ordinary forward output remains UNVERIFIED.

Borah–Hughson–Nann ME2/ME2h/ME3 cases cover all six requested scan rates and third-cycle analysis. Reproduce with `.venv/bin/python scripts/qualify_borah_benchmarks.py --resume`, then `.venv/bin/python scripts/refine_borah_spatial.py --resume`, `.venv/bin/python scripts/check_alpha_evidence.py`, `.venv/bin/python scripts/plot_alpha_profiles.py`, and `.venv/bin/python scripts/report_alpha_qualification.py`. Two initially inconclusive ME3 spatial studies retain their original reports and use explicit coarse-side GCI addenda. No physical target fitting is performed. All 18 final numerical assessments pass; experimental validation is not established.

The compact qualified source package includes the test fixtures, digitized observations, all 18 third-cycle CV CSVs, numerical reports, overlays and desktop installers. Large all-level NPZ histories are available in the separate raw numerical evidence archive. Optional source extraction requires PyMuPDF; normal replay uses the included CSVs and requirements.txt alone.

## Complete verification archive (corrected Alpha a2)

Use VERSION_STATUS.md and ARCHIVE_README.md. This release removes the unsupported diagnostics keyword, fixes route-specific method metadata, separates generic/qualified-cycle metrics, and gates candidate plus all control residuals. The complete ZIP includes all original 902-manifest files, all corrected numerical arrays, the dependency lock, full runtime/test/configuration source and a Git bundle. Earlier lightweight archives are not the complete verification delivery. The original a5028e5 source and evidence remain separately preserved; experimental validation is not established.
