# Codex master implementation instruction

Act as a numerical electrochemistry engineer and rigorous code maintainer for PHYSIMESH. Implement **MVP 0.3 Alpha**, focusing on reliable forward prediction before experiments. The numerical verification engine must not use experimental results to tune physical parameters. Existing experimental A/C/E cases are **external validation references**, not target outputs to fit.

## Work rules
- Inspect all source, tests, CLI, schemas, examples, and current Git status. Record a reproducible baseline. Do not replace working code wholesale.
- Work on a separate branch; make small reviewable commits. Do not merge/deploy without approval.
- Use Python, NumPy/SciPy and existing libraries; avoid paid API dependencies and training models.
- Preserve the existing CLI/configuration or provide explicit backwards-compatible migration.
- Every new numerical equation requires derivation, sign convention, units, assumptions, residual and independent benchmark.
- Implement robust failures: never hide negative concentrations with silent clipping; never call an unverified solution verified.
- Do not change D, k0, E0, Ru, partition or experimental values to make benchmarks pass.
- If a test fails, diagnose and report it. If time runs out, stop at a coherent tested checkpoint and list incomplete tasks. Do not claim full completion.
- Provide an implementation report including commands executed, runtime, tests passed/failed, convergence tables, plots, changes, limitations, and recommended next actions.

## Phase A — preserve and correct (hours 0–12, estimate)
1. Run baseline test suite and sample cases; capture environment and numerical outputs.
2. Add equation registry and explicit configuration for initial redox state (oxidized/reduced/mixed).
3. Derive and implement finite-volume electrode-face concentrations with correct face-to-centre distance and flux sign. Use the existing positive-reduction flux convention and negative cathodic current; independently test both directions.
4. Ensure current, background current and iR potential are solved self-consistently when Ru is nonzero; bound the nonlinear solve and expose failures.
5. Introduce concentration positivity checks and complete species/inventory conservation accounting including chemical sinks and electrode transfer.

## Phase B — verify (hours 12–28, estimate)
6. Implement `VerificationRunner` which accepts immutable physical configuration and generates independent grid, time-step, domain and nonlinear-tolerance studies. Maintain identical physics across runs.
7. Add robust peak extraction (interpolation and resolution reporting), full-curve norms, charge integration and residual histories.
8. Implement observed-order, Richardson and GCI estimators only when convergence is asymptotic and well-conditioned; otherwise emit `INCONCLUSIVE` with reasons. Do not treat grid-to-grid difference alone as a verified absolute error.
9. Run diffusion analytic tests, mass-balance tests, reversible CV limiting tests, and existing regression tests.

## Phase C — optimise and integrate (hours 28–48, estimate)
10. Add deterministic `MeshOptimizer` that chooses the least expensive *tested* configuration satisfying all required quantities of interest. Start with uniform grid; graded grid only if verified against a uniform reference.
11. Integrate CLI and JSON/CSV/PNG outputs. Provide machine-readable `verification_report.json` and `numerical_quality.json` with explicit status.
12. Add lightweight deterministic finite-difference sensitivity demo and candidate scan-rate comparison only after core gates pass; label as prototypes, not validated experiment design.
13. Execute full tests, compare runtime and results, document limitations and generate handoff report.

## Stop/go
If electrode-face correction fails analytic benchmarks, do **not** proceed to claim grid independence or enable optimiser as production-ready. If convergence assumptions fail, return `INCONCLUSIVE`. If the requested 48-hour scope exceeds resources, prioritise numerical correctness and verification over UI and experimental optimisation.

## Definition of done
All mandatory acceptance cases in `ACCEPTANCE_TESTS.md` have executable tests and documented observed results; failing cases prevent `NUMERICALLY_VERIFIED` status. The 48-hour deadline does not override correctness.
