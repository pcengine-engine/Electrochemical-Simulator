# PHYSIMESH Electrochemical Simulator

## Stage 8CV setup and tests

Use Python 3.12 on Linux for the complete regression suite, including the
authenticated job service.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-api.txt
.venv/bin/python -m pytest -q
```

Run the standalone simulator with `.venv/bin/python -m streamlit run app.py`.
See [Stage 7F setup](STAGE7F_README.md) for the authenticated workbench.

Open **Chemical formulation presolver** in the workbench to check identities,
compare evidence-backed candidates, and export a replayable review. See the
[formulation presolver guide](docs/formulation_intelligence.md) for the CLI,
examples, and qualification limits.

In the experimental CV panel, choose **Held-out validation** to fit on two
or more scan rates and predict a separate rate. The bundled synthetic
reference includes matched blanks and two held-out replicates.
See the [held-out CV guide](examples/heldout_cv/README.md).

The Alpha dependency lock is for the standalone simulator. Use a separate
virtual environment for that lockfile because it pins a different Uvicorn
version from `requirements-api.txt`.

The refined Stage 5D-V mesh and time studies pass the 1% waveform and peak
criteria for the synthetic common-reactant benchmark.
See the [Stage 5D-V qualification notes](STAGE5DV_README.md) for the tested resolutions.

The [Stage 8CV execution results](evidence/stage8cv/stage8cv_execution/results.json)
report 64 sampled corners. Experimental validity remains unestablished and
predictive use is unauthorized.

## Complete corrected verification release: MVP 0.3 Alpha a2

See [VERSION_STATUS.md](VERSION_STATUS.md) and [ARCHIVE_README.md](ARCHIVE_README.md). Earlier delivery history below remains historical context.

# Current release: PHYSIMESH MVP 0.3 Alpha

See [the current qualification dossier](reports/mvp03_alpha/ALPHA_QUALIFICATION_REPORT.md) for the new UI integration, selected-cycle analysis and 18 literature comparisons.

See [README_MVP03.md](README_MVP03.md), [DELIVERY_MVP03.md](DELIVERY_MVP03.md) and [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md). Earlier release documentation follows.

# Current release: PHYSIMESH MVP 0.2

See [README_MVP02.md](README_MVP02.md) for installation, coupled physics, experimental import and reproducibility. [DELIVERY_MVP02.md](DELIVERY_MVP02.md) records the acceptance evidence and limitations. The MVP 0.1 documentation below is retained as historical context.

# Electrolyte and Battery Physics Platform — Scientific Starter Package

**Version 0.1.0 — exploratory, not publication-validated.** Designed as a clean Codex starting point, not a completed multiphysics battery package.

## Quick start

```bash
python -m pip install -r requirements-api.txt
python run.py --mode single --config examples/nmpi_microemulsion.yaml --out results/single
python run.py --mode compare --config examples/nmpi_microemulsion.yaml --out results/compare
python run.py --mode inventory --config examples/nmpi_microemulsion.yaml
pytest -q
```

Fit a measured CSV with `time_s,potential_V,current_A` columns:

```bash
python run.py --mode fit --experimental measured_cv.csv --config examples/nmpi_microemulsion.yaml --out results/fit
```

**Important:** Fitting requires matching applied-potential waveform, reference scale and measurement conditions. Compare a blank-electrolyte CV and multiple scan rates before assigning an NMPI mechanism.

## Workflow and editable inputs

1. Select `electrolyte.type`: `conventional` or `microemulsion`.
2. Enter composition and concentration basis. For microemulsion, supply nominal component fractions and redox loading. The 80/5/15 example uses **provisional volume fractions**; real SLS recipes may use mass or mixed units.
3. Select electrode material and supported planar geometry. Material is metadata until kinetics are calibrated for that material.
4. Enter cell electrolyte volume, electrode dimensions, spacing and diffusion-domain thickness.
5. Set CV reference, potential limits, scan rate, cycles and numerical resolution.
6. Run `single`, `compare` or `fit`; inspect CV CSV/PNG/SVG, concentration plot, diagnostics and manifest.

## Implemented mathematics

**Planar transport:**

`∂c_Ox/∂t = D_Ox ∂²c_Ox/∂x² + exchange`  
`∂c_Red/∂t = D_Red ∂²c_Red/∂x² − k_loss c_Red + exchange`

At electrode x=0, molar reduction flux r>0:

`r = k0 [c_Ox,s exp(−α nFη/RT) − c_Red,s exp((1−α)nFη/RT)]`

`I_F = −n F A r`, `η = E_interface − E0`, `E_interface = E_applied − I_total R_u`.

Finite-volume backward-Euler diffusion with a nonlinear surface-flux root; outer boundary is zero-flux. Two accessible/inaccessible pools can exchange by exact local two-state kinetics. A first-order chemical sink acts on reduced species. An optional **phenomenological** cathodic background can illustrate missing-peak ambiguity; it is **not** a validated hydrogen-evolution model.

**Conductivity:** `κ_NE = F²/(RT) Σ z_i² D_i c_i`; optional correlation/connectivity/tortuosity factors. This function is implemented as a separate calculation helper; a coupled Poisson/Nernst–Planck or concentrated-solution solver is **not implemented**.

**Single-side redox inventory:** `Q = n F C_total V`; the output is an inventory upper bound, **not full-cell capacity**.

## Explicit limitations (must not be hidden in publications)

- `planar_disk` is a planar **1D approximation** using disk area; **disk edge effects are not solved**. `planar_rectangle` is likewise planar 1D. Cylindrical, spherical, porous and flow geometries are intentionally rejected until implemented.
- No true thermodynamic microemulsion phase prediction, micelle charge regulation, activity coefficients, or composition-derived partition coefficients. The `redox_accessible_fraction` and two-pool exchange rates are **phenomenological fit parameters**, not thermodynamic equilibrium constants.
- No spatial migration, electroneutral electrolyte potential field, membrane, full battery, charge/discharge, heat transfer or electrochemical impedance solver.
- No double-layer current, rigorous hydrogen-evolution kinetics, reference-electrode conversion, protonation chemistry, solvent breakdown, or full adsorption dynamics.
- `uncompensated_resistance_ohm` is an input and a simplified implicit correction, but it is not calculated from a spatial electrolyte potential solution.
- The diffusion domain inventory is not necessarily equal to the full-cell electrolyte inventory; bulk depletion in the entire cell is not modelled.
- Current peak detection uses simple extrema and must be replaced with blank subtraction, capacitive correction, detection limits and peak fitting for publications.
- All numerical parameters in example YAML are **illustrative**. The observed −1.5 V peak cannot be assigned to NMPI without blank CV and reference-electrode information.

## Research-grade development roadmap

See `CODEX_TASKS.md` for precise acceptance criteria and implementation priorities.

## Reproducibility

Each run exports input manifest, version, assumptions, raw CSV and vector SVG. To publish, add independent benchmarks, mesh/time-step refinement, parameter uncertainty, experimental provenance and independently held-out validation.

## Optional graphical interface

```bash
pip install streamlit
streamlit run app.py
```

The UI is a working setup form for implemented planar CV physics. It does **not** run EIS, real 3D electrode geometry, or a complete battery cycle. It exposes the equations and exports results/configuration.

## Completed MVP 0.1 application

Use Python 3.12 (tested):

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-api.txt
python -m pytest -q
streamlit run app.py
```

In the sidebar load Conventional or NMPI 80/5/15. For NMPI explicitly select the preparation basis; volume basis reproduces the provisional supplied example, while mass basis requires total prepared molarity. Work down the nine numbered sections, review equations and inventory, then run. Download the results ZIP containing raw CV and spatial CSV, figures, configuration, manifest, diagnostics and Markdown report. Reload config.json from that ZIP using the sidebar. Parameters are illustrative unless you supply documented measurements; no microemulsion stability is inferred.

The conductivity control now supports supplied values or a simplified Nernst–Einstein estimate; optional uniform-slab resistance connects conductivity and spacing to iR. Otherwise conductivity is a reported property and spacing is metadata. Volume controls total inventory, while electrode area times diffusion thickness controls simulated active volume. The two volumes need not coincide.

See [DELIVERY.md](DELIVERY.md) for the exact implemented scope, numerical checks and remaining tasks. Generated examples and test logs are in `results/`; original uploaded historical examples remain in `sample_results/`.
