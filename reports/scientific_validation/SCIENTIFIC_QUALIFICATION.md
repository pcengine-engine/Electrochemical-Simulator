# PHYSIMESH MVP 0.3 Alpha scientific qualification

**Decision.** Qualified for configuration-specific numerical studies of planar CV in the tested envelope. The Borah figure replays can be used for scientific comparison and diagnosing model discrepancy. Independent experimental predictive accuracy, validated microemulsion property prediction, an NMPI mechanism assignment and full-cell battery prediction remain unavailable.

This audit starts from `8477e3fe6df271d16c0d14f77da9c681c15c03bd` on the branch `codex/mvp03-scientific-validation`. The numerical core has the same bytes as the starting revision. The workbench input correction was tested at `da2fb738b65a9b6fe7dbca3f34bbc49d70e7ebad`. Git has no configured remote. The original handoff revision `a5028e5002d386bedcc8a039a92312012f2302d5` and corrected evidence remain accessible. The preservation check reread and SHA-256 verified 902 + 912 prior manifest entries with zero discrepancies.

## Repository and software verification

- The tracked starting inventory has 3,220 paths. The Streamlit frontend is `app.py`. Its backend is the Python solver and orchestration, with entry points in `electrochem/alpha.py`, `qualification_workflow.py`, `run.py` and `verify.py`. There is no separate HTTP application backend. The inventory distinguishes source, tests, configs, installers, benchmarks and archived evidence. See `repository_inventory.json` and `repository_provenance.json`.
- The applicable repository and ancestor instruction search found no `AGENTS.md`, `AGENTS.override.md`, `CLAUDE.md` or `SYSTEM.md` and no nested tracked equivalents. No repository Codex policy file was present. The user-level `~/.codex/config.toml` existed and was empty. Historical `CODEX_MVP01_HANDOFF.md`, `CODEX_MVP02_HANDOFF.md`, `CODEX_TASKS.md` and `docs/MVP03_HANDOFF/` describe earlier tasks rather than active agent policy. The solver, public routes, test code, specifications, benchmark inputs and previous evidence summaries were inspected. Batch inventory and hash checks handled the thousands of archived data products.
- The alpha handoff baseline predates the corrected method metadata, public diagnostics signature, cycle scopes and mesh control gates. Fresh regression tests exercised the legacy/phase metadata path, rejected the unsupported diagnostics keyword, compared generic cycle 1 with selected cycle 3 and made each intentionally invalid mesh control block selection.
- Fresh Linux x86-64 environment with Python 3.12.14 and all 46 locked dependencies. Dependency consistency passed. Initial suite returned 130 passed and one skipped. Final run returned **131 passed, zero failed, one skipped**. A15 is skipped because graded meshes are unimplemented. The 19 mandatory executed acceptance IDs passed. Browser/device verification was not part of this clean test run. Streamlit AppTest and CLI simulations ran through the real numerical solver.
- The audit found that the workbench dropped a supplied total molarity when a volume-fraction recipe was confirmed. The UI now defaults to the supplied total and offers explicit stock-molarity conversion where toluene is present. The new regression verifies the model's initial inventory for an imported volume recipe.

The same numerical policy remained in effect throughout. Numerical output, config, provenance, recorded logs, solver traces and plots are included with this audit.

## Numerical qualification

All 18 ME2, ME2h and ME3 fixed-parameter simulations at 10, 25, 50, 100, 250 and 500 mV/s passed the Alpha numerical policy after the spatial extensions. The original four-level study produced 16 passes and two inconclusive spatial orders. The two ME3 addenda at 50 and 100 mV/s used 240, 480, 960 and 1920 cells to establish stable order and assessed coarse-side GCI at the original 960-cell grid. The original reports are retained. Time, domain and physical parameters remained frozen in each spatial comparison.

| Diagnostic | Worst value across 18 runs | Acceptance reference |
|---|---:|---:|
| Peak-current spatial GCI | 0.0118% | 1% |
| Full-waveform spatial GCI | 0.0285% | 1% |
| Peak-current temporal GCI | 0.0113% | 0.5% |
| Full-waveform temporal GCI | 0.0303% | 0.5% |
| Peak-current domain difference | 1.68 × 10⁻¹¹ relative | 0.5% |
| Full-waveform domain difference | 1.04 × 10⁻¹¹ relative L2 | 0.5% |
| Peak-potential spatial and temporal GCI | 0.0313 mV and 0.0317 mV | 1 mV per axis |
| Independently recomputed reference inventory residual | 1.23 × 10⁻¹¹ relative | 10⁻⁶ |
| Independently recomputed reference charge residual | 1.17 × 10⁻¹¹ relative | 10⁻⁶ |
| Independently reconstructed sampled face concentration mismatch | 3.55 × 10⁻¹⁵ mol/m³ | Floating-point closure of discrete formula |
| Direct reference BV normalized mismatch | 3.61 × 10⁻¹⁵ | Closure check alongside the established BV residual gate |

For Borah, zero residual R_u is a frozen physical assumption. With R_u = 0, the voltage is algebraic and there is no scalar voltage root to tighten. A separate 75 Ω and 0.2 F/m² test changed root tolerances at fixed physics, grid and time step. Root, space, domain and temporal peak metrics met policy. Overall status was **inconclusive** because successive full-waveform time error cosines were 0.917 and 0.845 against the 0.95 alignment requirement. The raw differences decrease in norm. The policy does not admit an asymptotic temporal waveform estimate from those differences. Independently recomputed electrical closure is 4.18 × 10⁻¹⁴ V. See `nonzero_ir_convergence/`.

Fresh Cottrell mismatch is 0.332% relative L2 over 0.5–8 s. All five fast-kinetic current and separation probes meet the theoretical fixture tolerances. The two-environment loss probe matches discrete backward Euler inventory decay to 3.13 × 10⁻¹⁵ relative and maintains the specified reduced-species partition ratio. The independent blank RC recurrence agrees to 4.17 × 10⁻¹⁶ V. The supplied thermodynamic partition and fast-exchange diffusion formulations close in their declared limits. See [the equation audit](EQUATION_AUDIT.md).

## Literature comparisons and limits

Borah–Hughson–Nann Table 2 reports apparent D and apparent k0 derived using the source CV series. The model uses those frozen values and mass recipes. The PDF checksum matches the repository digitization record. Parameter conversion was checked against the study. [Source manuscript](https://arxiv.org/abs/2106.10791)

| Case | Apparent D (m²/s) | Apparent k0 (m/s) | Waveform RMSE (µA) | Anodic magnitude error | Peak separation error (mV) |
|---|---:|---:|---:|---:|---:|
| ME2 | 3.74 × 10⁻¹¹ | 1.23 × 10⁻⁵ | 1.14 to 9.99 | −17.7% to +7.2% | +12.5 to +75.4 |
| ME2h | 3.53 × 10⁻¹⁰ | 1.43 × 10⁻⁵ | 11.49 to 62.48 | −36.0% to −31.1% | −7.1 to +16.9 |
| ME3 | 5.35 × 10⁻¹² | 6.80 × 10⁻⁵ | 0.69 to 7.01 | −25.4% to −13.9% | −3.9 to +6.8 |

RMSE uses digitized samples within the simulated potential support, compares each scan direction separately and applies no shift or scale fit. The observed current density is converted using the source disk area. ME2h's modest separation error coexists with both model peak potentials displaced by roughly −84 to −107 mV. ME2's separation discrepancy increases at the higher rates. These differences greatly exceed the resolution estimates in the tested numerical model. The apparent anodic scan-rate exponent for ME2 is 0.467 in model output and 0.544 in the digitized traces. The corresponding ME2h pair is 0.456 and 0.447. The ME3 pair is 0.496 and 0.525. The exponents describe the six discrete rates and carry no source measurement confidence intervals.

The source reports 10 mM Fc, third cycle, a 3 mm glassy carbon disk, Ag/AgCl with saturated KCl and 85% ZIR compensation. The model assigns one effective phase, one common 0.30 V E0, equal diffusivities for Ox and Red, transfer coefficient 0.5, zero residual R_u, zero Cdl and zero chemical loss. These are frozen, uncalibrated assumptions. Reported conductivity is carried as an input but does not change the CV with manual zero R_u. An initial wholly reduced state is a ferrocene preparation hypothesis. The raw applied and compensated potential records, independently measured E0, separate species transport, residual resistance, electrode-specific kinetics, blank, replicate scatter and digitization uncertainties are not available.

The model charge uses the saved right-endpoint time integral, split by current sign. The figure charge is an estimate of path integral divided by nominal scan rate. It cannot recover raw clock time or integration holds. See `borah_metrics.csv`, `scan_rate_exponents.json`, the per-case `overlay.png`, `branch_residuals.csv`, `convergence.png`, and the unchanged published vector data in `benchmarks/borah2021/digitized/`.

Peng A/C/E is a separate comparison against a public manuscript candidate and transcribed peaks. The study identification has not been confirmed by an uploaded user paper. The model uses mass-based inputs and an assumed density to turn mol/kg into mol/m³. Apparent D was CV-derived and the model cannot reconstruct instrument compensation from the graph. Signed anodic discrepancies were +0.041, −0.210 and −0.391 mA/cm², and separation discrepancies were +4.0, −11.9 and −142.8 mV, respectively. All three runs preserved mass and both peaks were resolved in the simulated traces. These are peak-only conditional replays at 960 cells and 0.05 s using the saved physical configurations. No independent time-stamped curves are present for Peng. [Public manuscript](https://www.osti.gov/servlets/purl/1860729)

## NMPI hypotheses and sensitivity

The example uses water/toluene/SLS 80/5/15 on the illustrative volume basis and 0.01 M NMPI in its toluene stock, equivalent to 0.5 mol/m³ in total if that volume basis is correct. The transport environment fractions, coefficient values, Tr, E0, nominal conductivity and EC rate hypotheses are model inputs. No phase diagram, physical stability assignment or experimental peak assignment follows from that recipe.

The 0.05 V/s base run produced 0.789 µA anodic current and 6.29 µC positive faradaic charge. In the exploratory 0.5 s⁻¹ loss trial the anodic current fell to 0.0373 µA and the positive faradaic charge to 0.0830 µC. Suppressed transfer, slow interphase exchange and preferential product partition into the illustrative interface domain reduced the return feature to varying degrees; only the shortened potential window turned it into an endpoint in this grid of variants. An empirical cathodic background reduced the total anodic feature to 0.160 µA while retaining 6.12 µC positive faradaic charge. The background-only blank carried zero model redox charge and still gave a current response. These outcomes support competing hypotheses about loss, access, sweep limits and signal overlap. They do not identify the experimental mechanism, establish stability or distinguish degradation from trapping without new observations.

The 66 central perturbation solves, at 25, 50 and 100 mV/s, use ±log(1.1) multipliers and ±10 mV for E0. In the per-rate L2-normalized waveform scaling used here, concentration, formal potential, oil K_Ox and water D had the largest sensitivity columns. Conductivity was much weaker in this particular setting. The 11 columns have local rank 10 at the stated relative floor of 10⁻⁷. The k0 and active fraction columns are identical because the solver uses their product. The weakest retained singular value is 1.72 × 10⁻⁴, with a largest singular value of 0.193. The conditioning depends on chosen perturbation scales, physical operating point and observation weighting. The perturbations are deterministic, with no measured priors or experimental noise model. See `nmpi/hypotheses.png`, `nmpi/sensitivity.png`, `nmpi/sensitivity.json` and the saved runs.

Discrimination requires matched analyte-free and solvent blanks, scan rate and switching potential variations, product recovery or identification, independent phase partition and exchange estimates and controlled electrode/interface conditions. Composition prediction would additionally require independently measured D and ion mobilities for each relevant environment, phase volumes and morphology as functions of composition and temperature, independent conductivity and resistance, formal potentials and activities on a common scale, and validated kinetic and chemical stability models. Multi-step kinetics, film formation, proton coupling, migration, electric fields, full-cell geometry, membrane crossover, porous electrodes and convection require additional governing equations and dedicated data.

## Independent experiment and uncertainty

There are **zero independent experimental datasets** in the workspace that can support the proposed prospective comparison. The holdout runner validates provenance, compares raw matched waveforms using the frozen configuration and reports current, potential and peak errors. Its software contract and four rejection gates were executed on an explicitly synthetic fixture. The raw comparison has no validation data result. See [the prospective protocol](HELD_OUT_PROTOCOL.md).

| Uncertainty source | Evidence and remaining scope |
|---|---|
| Spatial and temporal discretization | Per-case GCI under the observed-order and error-shape guards. Domain and nonlinear comparisons are separate deterministic diagnostics. Where the asymptotic guard fails, report inconclusive. |
| Parameters and correlations | Local NMPI sensitivity and rank only. No measured input distributions, covariance or comparable independent D/k0 uncertainty for the literature runs. |
| Experiment and digitization | Paths and source checksums are documented. Replicate variability, raw noise, acquisition parameters, compensation semantics and blank uncertainty are unavailable. Figure sample RMSE is a point comparison. |
| Missing physics | Includes potentially significant interfacial, morphological, reference/circuit, chemistry and geometry effects. Current discrepancy cannot be decomposed quantitatively among them with the available observations. |

Use the platform for exploratory model calculations and controlled numerical reproductions within the evidenced settings. Any changed configuration needs its own numerical assessment. An experimentally validated operating envelope requires independently measured properties and held-out replicated raw data with decision limits defined before comparison.
