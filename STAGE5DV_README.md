# Stage 5D-V qualification (partial scientific qualification)
Route cv.shared_species.formal.1. Synthetic inputs only. Chain, common reactant and common product networks use charges 3,2,0; D=1e-9,0.7e-9,1.3e-9 m²/s; initial concentrations 1,0.2,0.1 mol/m³; E0=0,-0.07 V; T=298.15 K; alpha=0.5; k=1e-6,0.01,1 m/s. The slow limit uses 1e-20 m/s. The existing one-reaction and independent-pair reductions are retained. The equilibrium fixture sets both formal potentials to the first solved potential and concentrations to 1. No chemical identity or experimental validity is inferred.

The initial fast common-product permutation test failed at rtol 1e-8. A canonical physical ordering of the small linear solve corrects the observed discrepancy without changing equations or tolerances. This is not a proof for tied physical ordering keys or arbitrary relabelings. The original Stage 5D manifest remains historical. Source coverage is a conservative package-wide hash inventory and installed distribution versions, not binary attestation or a legacy certificate.

The original coarse common-reactant studies missed the 1% waveform and peak criteria. The largest waveform discrepancies were at the first nonzero sample. The refined studies retain the same physics, complete waveform, and 1% criteria for both reaction currents and the total current. Peak comparisons use the extrema of each run's native samples, including startup.

| Study | Tested resolutions |
| --- | --- |
| Mesh | 1,024, 2,048, and 4,096 cells with a fixed 5 ms step |
| Time | 20, 10, and 5 ms steps on a fixed 240-cell mesh, paired with 50, 25, and 12.5 µs steps over the first 100 ms |
| Domain | 0.3, 0.6, and 1.2 mm using 120, 240, and 480 cells with a fixed 10 ms step |

The mesh study's finest pair differs by at most 0.0274% for the waveform and 0.2287% for the peaks. The corresponding time-study differences are 0.1396% and 0.5107%. Domain differences also pass both 1% criteria. The mesh and time studies vary resolution in separate runs. This evidence applies to the sampled waveform for those runs. The continuum startup limit and broader readiness remain open.

The test records configurations, startup steps, raw arrays, and audit metrics under `STAGE5DV_OUTPUT` (default `/tmp/stage5dv_raw`). The audit checks the scaled boundary system, conservation, charge, and positivity. For bounded runs it replays the bulk state from the reported fluxes and verifies the inventory at each step and the final bulk profile. It uses the existing diffusion operator and excludes the initial sample from boundary residual checks.

No activity-aware shared kinetics, migration, multiphase, property estimation, or full-cell physics. Python 3.12 locked runtime and frontend remain unqualified; experimental validation and predictive readiness unclaimed.
