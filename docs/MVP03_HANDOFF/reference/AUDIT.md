# PHYSIMESH MVP 0.2 numerical diagnostic — 16 November 2026

Original archived solver and patched ferrocene initial-state code examined. Grid, time, k0, D, Ru and domain sensitivity runs executed; see diagnostic_matrix.csv. Run log values for the newest runs are rounded to four decimals, so extrapolated order and GCI are approximate.

## Confirmed findings
1. Coarse-grid artifact: delta Ep grows from 22 mV (30 cells) to 58 mV (1920 cells), approaching reversible one-electron limit 56.1 mV at 293.15 K. A fixed 40 mV result is not a physical property of the three electrolytes.
2. Peak oxidation current drops from 0.72879 at 60 cells to 0.5948 mA/cm2 at 1920 cells, a 22.5% relative overestimate.
3. First-cell-center vs electrode-face concentration is a likely root cause. The solver uses a[0] and b[0] as surface concentrations, while the electrode face is half a cell from the center. A half-cell diffusion resistance/reconstruction must be verified and corrected; not yet implemented.
4. Refining grid also changes separation. At 480 cells 56 mV, 960 cells 57 mV, 1920 cells 58 mV. Differences of ~1 mV are within 0.1 s sampling resolution.
5. The benchmark assumes identical D, k0, E0, zero Ru, zero exchange for all three cases. Therefore it cannot reproduce the composition trend.
6. The original packaged solver initializes oxidized species; the prior benchmark patched it to initialize reduced ferrocene.
7. No direct measurement-derived uncertainty or independently validated numerical reference is available. The paper data are reported peak metrics, not raw numerical CV curves.

## Approximate fine-grid error estimate
Observed Richardson order p=1.04; extrapolated oxidation peak=0.59129 mA/cm2; fine-grid GCI (safety factor 1.25)=0.74%. These are discretization estimates under assumptions of asymptotic convergence, not experimental accuracy guarantees.

## Statistical comparison (480 cells, 0.1 s)
Oxidation MAE=0.1854 mA/cm2; RMSE=0.2094; MAPE=31.8%. Delta Ep MAE=75.3 mV; RMSE=108.9 mV. N=3; no reliable statistical confidence interval can be inferred.

## Caveats
* Benchmarks use assumed ferrocene concentration conversion density 1 kg/L, D=3e-11 m2/s, k0=1e-4 m/s, E0=0.25 V vs SCE, Ru=0.
* Experimental oxidation values A=0.39, C=0.90, E=0.66 mA/cm2; separations A=60, C=93, E=241 mV.
* Conductivity, phase transport, iR correction and full CV shape not validated.
* Convergence on a fixed 500 um domain is not proof of infinite-domain adequacy. Domain length must be changed while holding dx fixed; the L sweep in this package holds N fixed, so confounds domain and grid spacing.
* Conservation near machine precision is not sufficient to validate electrode kinetics.
* The coarse-grid source-face issue is a hypothesis requiring independent benchmark and corrected implementation.
