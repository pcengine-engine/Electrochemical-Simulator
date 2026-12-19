# Executable acceptance and benchmark plan

Every test needs a stable ID, command, input file, expected criterion, actual output, pass/fail, and recorded code commit. These are **required future tests**, not tests already run by this package.

| ID | Test | Pass criterion |
|---|---|---|
| A01 | Baseline snapshot | Original test suite and representative outputs captured before edits |
| A02 | Initial redox state | Ox, Red and mixed configurations preserve initial total inventory |
| A03 | Zero-gradient diffusion | Constant concentration remains constant under no-flux boundaries |
| A04 | Pure diffusion benchmark | Compare to an independently derived analytic transient solution, with refinement trend |
| A05 | Electrode face flux | Signed Ox and Red fluxes obey stoichiometry and face reconstruction |
| A06 | BV equilibrium | Zero reaction flux at equilibrium with appropriate concentration ratio |
| A07 | BV kinetic limiting cases | Expected response at fast and slow transfer; no overflow/hidden clipping |
| A08 | iR and background coupling | Residual of E_int = E_app - Ru*(iF+i_bg(E_int)) within declared tolerance |
| A09 | Conservation | Inventory change = electrode transfer + sources - sinks; normalized residual <= 1e-6 when applicable |
| A10 | Reversible CV | Asymptotic ΔEp near 2.218 RT/(nF) for applicable planar reversible one-electron case, accounting for scan resolution |
| A11 | Randles-Sevcik | Peak-current scaling against 0.4463 n F A C sqrt(n F ν D/(RT)) under applicable assumptions |
| A12 | Spatial convergence | At least 3 systematically refined grids, observed order/GCI valid or clearly INCONCLUSIVE |
| A13 | Temporal convergence | At least 3 time-step levels, peak extraction stable and independent of spatial study |
| A14 | Domain independence | L sweep holds near-electrode spacing fixed; boundary effect estimated |
| A15 | Graded mesh | If implemented, matches verified uniform reference and passes conservation |
| A16 | Peak extraction | Synthetic waveforms, flat extrema, turning points, nonuniform sampling |
| A17 | Deterministic optimiser | Chooses least-cost tested passing candidate; refuses when none pass |
| A18 | Configuration provenance | Same config+version+seed gives reproducible outputs and hashes |
| A19 | Existing regression | No unreported break in existing CLI and tests |
| A20 | Error handling | Non-asymptotic, divergent, negative concentration, missing property handled visibly |

## Experimental reference — NOT numerical pass criteria
Peng 2021 reported cases: A (surfactant/water/toluene 36.8/55.2/8.0 wt%, 0.0400 mol/kg ferrocene, ox 0.39 mA/cm2, red -0.30, ΔEp 60 mV); C (55.2/36.7/8.1, 0.0405, 0.90, -0.72, 93 mV); E (73.6/18.4/8.0, 0.0400, 0.66, -0.48, 241 mV). Earlier diagnostics used assumed density 1 kg/L and common D=3e-11 m2/s, k0=1e-4 m/s, E0=0.25 V, Ru=0; this cannot explain composition dependence. These cases must not be used to pass grid-convergence checks.

## Evidence artifact structure
`reports/baseline.json`, `reports/equation_registry.yaml`, `reports/verification_report.json`, `reports/optimisation_report.json`, `reports/test_results.txt`, `reports/known_limitations.md`, `plots/grid_convergence.png`, `plots/time_convergence.png`, `plots/domain_independence.png`, `reports/IMPLEMENTATION_STATUS.md`. Generate only from executed runs; missing outputs must be reported, not fabricated.
