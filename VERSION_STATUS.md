# VERSION STATUS — PHYSIMESH MVP 0.3 Alpha corrected verification release

Software: 0.3.0a2. Baseline: a5028e5002d386bedcc8a039a92312012f2302d5. Corrected numerical/application source tested: c27d50fba23ad9dc2f15db74c139f728b2db2041. Branch: codex/mvp03-complete-verification. No merge or deployment.

The requested baseline commit is immutable. The archive therefore contains its original source under baseline/a5028e5/source/, an original handoff copy, the complete original review evidence at reports/mvp03_alpha/independent_review/, and corrected source at the ZIP root. repository.bundle supplies complete Git history for the baseline and delivery branch. Baseline evidence is historical, not relabelled as evidence for the corrections.

## Classification

| Capability | Implemented | Verified scope | Exploratory / unavailable scope |
|---|---|---|---|
| Streamlit frontend and public forward API | Yes | Actual UI simulations, automatic refresh/invalidation, exported-array checks in full suite | No native iPad app; no Safari/device or Windows/macOS execution in this release |
| Phase transport, BV and face flux | Yes | Analytic/acceptance tests, reference studies and executed literature replays | Fixed homogenized phases; no resolved droplets, migration or electrostatic field |
| Generic diagnostics and qualification metrics | Separate scopes/files | Generic cycle-1 discrete extrema vs verified cycle-3 interpolated metrics actually exported and checked | Generic peaks must not be interpreted as selected-cycle qualification metrics |
| Legacy solver | Preserved; method metadata corrected | Route-label regression test and actual legacy export probe | Solver remains exploratory: cell-centre approximation and split kinetics; not Alpha face-qualified |
| Diagnostic API option | Unsupported option removed | diagnostics keyword is absent and diagnostics=False raises TypeError; outputs remain mandatory | No performance switch to disable scientific diagnostics |
| Spatial/time/domain verification | Yes | Fresh independent sweeps; 18/18 literature assessments have saved final statuses {'VERIFIED': 18} | GCI is conditional on stable observed orders, not a probabilistic bound |
| Uniform mesh optimiser | Yes; candidate AND three controls gated | Current reference workflow, determinism/refusal and explicit bad-control fault-injection tests | No graded meshes, runtime-global optimum or arbitrary-configuration certification |
| Source/evidence archive | Complete builder and hash validator | All 902 original references plus corrected outputs are required; every ZIP member SHA256 is verified | Python dependencies are locked but not vendored as an offline wheel set |
| Constitutive properties | Measured/NE conductivity, external K/free-energy and effective-D helpers | Implemented paths exercised by tests | No validated feed-composition property or microemulsion-stability predictor |
| ME2 / ME2h / ME3 | Published apparent D/k0 retained, all six rates executed | Numerical replay only; original inconclusive studies and new spatial addenda preserved | Source D/k0 were CV-derived; assumed E0, residual Ru, equal species D; raw experimental metadata/uncertainty missing |
| Experimental validation | Not complete | No claim made | Independent measurements and held-out validation unavailable |
| Full battery / other geometries | Inventory helper only | Planar area approximation | No full-cell, porous, spherical, cylindrical, edge-diffusion, flow or mechanistic HER solver |

## Executed release checks

- Full suite: 130 passed, 0 failed, 1 skipped; complete_verification/full_junit.xml and full_tests.txt.
- Existing numerical acceptance subset: 19 passed, one conditional graded-mesh skip; acceptance_tests.txt and the source-linked acceptance_results.json.
- Reference/optimisation: VERIFIED; all independent controls must satisfy the unchanged equation/conservation/electrical limits.
- Literature final numerical statuses: {'VERIFIED': 18}. ME3 50/100 original spatial reports remain INCONCLUSIVE; actual N1920 extensions establish four-level asymptotic ranges and evaluate coarse-side GCI at the original N960 reference.
- Saved-array/CSV/profile/charge audit: PASSED; verified third-cycle export scope: PASSED.
- Baseline manifest: 902 files, including 250 NPZ files, checked before source changes; final archive validation checks them again.
- Acceptance limits remain peak-current spatial GCI <=1%, temporal <=0.5%, domain <=0.5%, peak potential <=1 mV, mass residual <=1e-6; equation/iR/order guards are also preserved. Physical inputs were not fitted to experimental targets.

## API/export migration

Use run_simulation(config, mesh=None, dt=None). Remove diagnostics=True/False from callers; diagnostics are required. Manifest numerical_method follows the actual legacy/phase/boundary route. model_version=0.2.0 is a retained report-schema compatibility field; software_version=0.3.0a2 identifies this corrected release.

The compatibility diagnostics.json and generic_diagnostics.json both state cycle_index=1 and method=discrete_branch_extrema. Qualified selected exports also contain qualification_cycle_metrics.json with its explicit cycle, potential coordinate, interpolation method, QoIs and configuration hash. Summary residual fields are now written after all diagnostics are populated.

Use scripts/complete_verification_archive.py for the final complete archive; earlier lightweight packaging scripts are historical utilities and intentionally do not define this release.
