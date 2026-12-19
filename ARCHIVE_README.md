# Complete verification archive

This archive is the full reproducible source-and-evidence delivery, not the earlier lightweight handoff. It includes the corrected application at the root, full test/configuration/script/dependency-lock source, all original 902-manifest files (including every NPZ), all corrected verification outputs, and the original a5028e5 source. The baseline source commit remains a5028e5002d386bedcc8a039a92312012f2302d5; corrections are tested at c27d50fba23ad9dc2f15db74c139f728b2db2041. repository.bundle contains real Git objects and history, allowing an independent reviewer to recover both commits without a configured GitHub URL.

ARCHIVE_MANIFEST.json lists every final file with SHA256 and byte size. Its own hash is intentionally excluded to avoid self-reference; the complete ZIP has an external .zip.sha256. The file count must equal manifested_files + 1. The old review manifest still refers to the unchanged original paths and data; its 902 entries are checked against actual members in addition to the global manifest. Corrected results are separately rooted at reports/mvp03_alpha/complete_verification/.

## Verify before running

    python scripts/complete_verification_archive.py verify --archive /path/to/PHYSIMESH_MVP03_ALPHA_COMPLETE_VERIFICATION.zip

The verifier uses only Python's standard library and checks file set equality, all member hashes/sizes, baseline review closure, corrected review closure and baseline source closure. No file is omitted merely because it is large.

## Recover the actual repository and repeat

    git clone --branch codex/mvp03-complete-verification repository.bundle replay-source
    cd replay-source
    python3.12 -m venv .venv
    .venv/bin/python -m pip install -r requirements-lock.txt
    .venv/bin/python -m pip check
    .venv/bin/python -m pytest -q --junitxml=reports/mvp03/acceptance_junit.xml
    .venv/bin/python scripts/certify_mvp03_acceptance.py
    mkdir -p reports/mvp03_alpha/replay
    .venv/bin/python -m pip freeze > reports/mvp03_alpha/replay/installed_packages.txt
    .venv/bin/python scripts/independent_verification_review.py inventory --output-dir reports/mvp03_alpha/replay --revision c27d50fba23ad9dc2f15db74c139f728b2db2041
    .venv/bin/python scripts/independent_verification_review.py reference --output-dir reports/mvp03_alpha/replay --revision c27d50fba23ad9dc2f15db74c139f728b2db2041
    .venv/bin/python scripts/independent_verification_review.py literature --output-dir reports/mvp03_alpha/replay --revision c27d50fba23ad9dc2f15db74c139f728b2db2041
    .venv/bin/python scripts/independent_verification_review.py check --output-dir reports/mvp03_alpha/replay --revision c27d50fba23ad9dc2f15db74c139f728b2db2041

Use a new replay directory, so the packaged baseline/current evidence remains immutable. The Git checkout contains source and test fixtures; all large numerical arrays are in the outer archive rather than Git. Inspect the outer archive's complete_verification directory for exact archived arrays. Python 3.12/Linux was executed; Windows uses Scripts/python.exe. Installation requires access to the pinned dependency packages. For the application: .venv/bin/python -m streamlit run app.py.

The original baseline can be recovered using git checkout a5028e5002d386bedcc8a039a92312012f2302d5. Its source and necessary original test fixtures are also directly available under baseline/a5028e5/source/. The original review's two helpers are preserved separately in the Git history at 2222513341426b8589e19f168045a29de574cc78.

Source changes after the tested runtime revision are review/packaging tooling and documentation; numerical/application files are locked by source SHA256. No merge or deployment was performed. No independent experimental validation is claimed. See VERSION_STATUS.md for supported, verified, exploratory and unavailable capabilities. The archive is necessarily large because it contains actual full numerical arrays, not descriptions replacing them.
