# PHYSIMESH Electrochemical MVP 0.3 Alpha — Codex handoff

**Target:** aggressive 48-hour implementation sprint, not a promise of scientific validation. **Status:** planning package; MVP 0.3 code has not been implemented in this handoff.

## How to start
1. Extract this archive in a fresh working directory. Read `CODEX_MASTER_PROMPT.md`, `TECHNICAL_SPEC.md`, `ACCEPTANCE_TESTS.md`, and `SPRINT_BOARD.csv`.
2. Extract `reference/MVP02_original.zip` to inspect the baseline; if working in an existing Git repository, use the repository as source of truth and use the archive only for comparison. Never overwrite uncommitted work.
3. Record current commit, Python version, dependencies, baseline tests, benchmark outputs, and discrepancies before editing code.
4. Create an isolated branch `codex/mvp03-numerical-verification-alpha` (or a unique name if occupied). Do not merge or deploy.
5. Implement in the dependency order in `SPRINT_BOARD.csv`, executing tests after each bounded change.
6. Maintain `IMPLEMENTATION_STATUS.md` with observed evidence, failures, and remaining work. Never mark a test passed without executing it.

## Included references
- `reference/MVP02_original.zip`: original packaged MVP 0.2 code and examples.
- `reference/diagnostic_matrix.csv` and `reference/AUDIT.md`: earlier numerical findings; not new MVP 0.3 verification.
- `reference/ferrocene_initial_state_patch.py`: previous benchmark patch for reduced initial state; integrate through configuration instead of monkey-patching.

## Release gates
**Alpha:** corrected solver + independent verification + deterministic mesh selection + reproducible reports, all with passing evidence. **Not in mandatory 48-hour scope:** validated microemulsion property prediction, probabilistic uncertainty bands, automated laboratory design. Stubs or limited demonstrations must be labeled as such.
