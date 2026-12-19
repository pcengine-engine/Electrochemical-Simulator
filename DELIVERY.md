# PHYSIMESH MVP 0.1 delivery

## Scope and initial findings

The uploaded source is preserved in the main branch baseline commit. Development is on dev/mvp01-completion. Original six tests passed after dependency installation. Initial review found missing finite/integer/time-step validation, discontinuous multi-cycle waveforms when end differed from start, an inconsistent coupled iR/background calculation, transient UI results and incomplete exports. These were addressed without replacing the planar transport or kinetic models.

## Implemented

Nine-stage Streamlit workflow; conventional and nominal microemulsion composition; explicit recipe basis gate; mass-basis total concentration input; configurable planar disk/rectangle area, kinetics, diffusion, CV, EC loss and phenomenological exchange; conductivity input or symmetric-salt Nernst–Einstein/morphology estimate; optional slab resistance estimate; explicit metadata labels; immutable last-run results; configuration save/reload; time response, CV branches, concentration profiles and downloadable reproducibility bundle. CLI single/compare/inventory/fit modes retained; fitting now rejects mismatched waveforms before optimization.

The numerical method remains finite-volume backward Euler diffusion with bounded Butler–Volmer flux and exact local exchange/decay splitting. Surface concentrations use the first volume cell: spatial refinement is essential for fast kinetics. Reversible behavior is the fast-k0 limit, not an imposed Nernst boundary.

## Verification

Run `.venv/bin/python -m pytest -q`. Results are recorded in results/test-results.txt. Tests include original regression cases, nonfinite/invalid inputs, multi-cycle waveform continuity, analytic cosine diffusion decay with insulating boundaries, reversible peak separation and Randles–Sevcik magnitude, square-root scan-rate scaling, independent mesh/time refinement, EC/exchange mass and charge conservation, nonnegative concentrations, implicit iR/background consistency, zero-analyte blank, CSV/config consistency, both Streamlit electrolyte workflows and persisted exports.

Example CLI runs: results/nmpi, results/conventional, results/comparison. The nominal NMPI volume-basis example has 0.0005 M total loading and 0.2680148 mAh single-side inventory upper bound. Numerical conservation errors are in each summary.json. This is numerical verification on selected cases, not comprehensive mathematical proof or experimental validation.

## Limitations and remaining tasks

- No experimental validation of NMPI, kinetics, partitioning, conductivity or microemulsion stability. 80/5/15 basis must be established during preparation; mass fractions cannot yield phase volumes without density/preparation information.
- No disk-edge, radial, porous, flow, migration, double-layer, full-cell, thermodynamic phase or HER solver.
- No material-specific parameter database or automatic reference conversion. Salt/species names, counter electrode and cell shape are metadata; measured conductivity and transport/kinetics must be supplied. Volume affects full-cell inventory only.
- Finite impermeable domain can deplete; choose a larger thickness and refine when approximating semi-infinite transport. Initial condition is all oxidized; oxidizing-first CV starts without reduced analyte. First output is the initial condition, with zero faradaic flux before the first time step.
- EC product is tracked as cumulative inventory rather than a spatial product field. Reservoir pools are immobile. Operator splitting is first order; calibrate exchange and refine time steps.
- Peak diagnostics use first-cycle extrema, possibly endpoints. A missing peak is not a mechanism assignment; compare blank/background and EC hypotheses with independent measurements.
- Conductivity estimate assumes symmetric monovalent salt with equal diffusivities; morphology factors require calibration. Slab resistance assumes uniform current over electrode area.
- Measured-data fitting is CLI only, limited and potentially nonidentifiable. Uncertainty analysis, measured-curve overlays and automated inference are not delivered.
- Configuration/report exports record versions and parameters; requirements-lock.txt records this tested Python 3.12 environment. Cross-platform bitwise identity is not guaranteed.

No MVP 0.2/0.3 work, merge or deployment was performed.

## Final recorded outcome

21 automated tests passed. A real Chromium browser also ran the conventional simulation, rendered results and downloaded the ZIP without page errors; artifacts are in results/browser. Both CLI electrolyte examples and all six comparison scenarios completed. The illustrative NMPI mass-balance relative error was approximately 2.93e-15. Browser checks require Playwright and Chromium separately from runtime dependencies; `tests/browser_smoke.py` assumes the local server on port 8501 and system Chromium at /usr/bin/chromium.
