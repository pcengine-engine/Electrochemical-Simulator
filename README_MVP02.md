# PHYSIMESH Electrochemical Simulation — MVP 0.2

PhysiCore Engine. Exploratory scientific simulation; no experimental validation of the NMPI formulation or parameters.

## Install and launch

The delivery ZIP includes a Python-assisted desktop installer; it is not an iPad app or a signed native executable. Install Python **3.12**, extract the entire ZIP, then run the launcher in `installers/` for Windows, macOS or Linux. See `installers/INSTALL_README.md`.

Manual installation from the extracted project directory:

```bash
python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows PowerShell instead: .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-lock.txt
python -m pytest -q
streamlit run app.py
```

Open http://localhost:8501. On iPad, access an authorized hosted instance in Safari; the desktop installer cannot run on iPadOS. No hosting or deployment is included or performed.

## Guided coupled NMPI example

1. Sidebar: choose **NMPI MVP 0.2 coupled**, then **Load example**.
2. Explicitly select the recipe percent basis. The example uses provisional volume fractions, not an established SLS preparation basis. Mass basis requires total prepared redox molarity.
3. Review supplied/NE conductivity and its provenance. The default 0.3 S/m is illustrative, not measured NMPI conductivity. Slab resistance is an explicitly approximate current-path model.
4. Keep `phase_resolved` transport to use the new coupled equations. Review separate environment fractions, diffusivities, Ox/Red partition coefficients and exchange edges. Environment fractions are not inferred from 80/5/15 feed percentages.
5. Select the reference and electrode-contacting environment. Supply the formal potential on the selected reference scale and for that contacting environment. No automatic reference/formal-potential conversion is performed.
6. Set E or EC mechanism, waveform, resolution and optional constant capacitance. Review equations and inventory, run, then download the complete report ZIP.
7. Reload `config.json` through the sidebar. For the NMPI preset, explicitly reconfirm the recipe basis. Results persist until the next run and are labeled when inputs have changed.

All material/species names marked metadata require independently supplied kinetic/transport parameters. Supported geometry remains planar disk-area or rectangle-area approximation; no disk-edge, porous, radial or flow solver is implied.

## CLI and reproducible examples

```bash
python run.py --mode single --config examples/nmpi_mvp02.yaml --out results/mvp02/nmpi
python run.py --mode compare --config examples/nmpi_mvp02.yaml --out results/mvp02/comparison
python run.py --mode single --config examples/conventional.yaml --out results/mvp02/conventional
python scripts/verify_mvp02.py
python inference_cli.py joint-fit examples/synthetic_mvp02/joint_fit_input.json --out results/mvp02/joint_fit_cli.json
python inference_cli.py conductivity examples/synthetic_mvp02/conductivity_records.json --out results/mvp02/conductivity_cli.json
```

`examples/nmpi_mvp02_package.yaml` preserves the uploaded package's conductivity-coupled legacy example. `examples/nmpi_mvp02.yaml` selects the completed phase solver. Older MVP 0.1 configurations and CLI modes remain supported.

The comparison command varies EC loss, exchange relaxation, k0, kinetic activity, empirical background and a zero-analyte background blank. These generate mechanistic hypotheses, not unique NMPI assignments.

## Experimental CV import and joint inference

CSV columns: `time_s,potential_V,current_A`, at least ten finite rows with strictly increasing times. In the UI experimental section, upload one file per scan rate and enter its rate. Optional matched blanks must cover the measurement range and match potentials to 0.1 mV. Reference, chemistry, electrode and temperature must be matched experimentally. Blank correction does not establish that an observed feature is NMPI.

Joint fitting needs two distinct scan rates and fits **only shared k0 and first-order EC loss**, keeping partition/transport and other supplied inputs fixed. It exports corrected observations, predictions, fitted configurations, covariance, conditional normal 95% intervals, Jacobian rank/condition and bound warnings. Full rank is not proof of global identifiability. Background and capacitance are disabled for the blank-corrected faradaic-only hypothesis. If original current times Ru exceeds 0.1 mV, blank-subtracted fitting is rejected: current subtraction cannot undo nonlinear iR. Use raw-current fitting with a justified background model or compensated measurements.

CLI joint-fit manifest structure:

```json
{"datasets":[
  {"config":"scan0.json","csv":"scan0.csv","blank":"blank0.csv","noise_sigma_A":1e-9},
  {"config":"scan1.json","csv":"scan1.csv","blank":"blank1.csv","noise_sigma_A":1e-9}
]}
```

Paths are relative to the manifest. Optional `blank` and `noise_sigma_A` can be omitted. With no supplied noise estimate, each trace is scaled by its current standard deviation (floored at 1e-10 A); uncertainty then uses residual-estimated variance.

## Conductivity calibration

The UI and CLI accept a JSON list containing `composition_id`, `temperature_K`, `measured_S_m`, `ions` (charge, diffusion_m2_s, concentration_mol_m3), plus optional `conducting_fraction` and `tortuosity`. A single positive global correlation factor H is fitted to supplied compositions/temperatures, with residuals and conditional normal uncertainty. Enter the fitted factor in the conductivity controls to apply it. No Arrhenius law, ion binding or phase stability is inferred. Supplied diffusivities must be appropriate to each measurement temperature.

All supplied CV and conductivity calibration datasets in `examples/synthetic_mvp02/` are **synthetic verification examples**, not measurements.

## Reports and numerical meaning

Each simulation exports raw currents, phase concentrations, aggregate concentrations, PNG/SVG figures, diagnostics, equations/assumptions, config, parameter provenance, source hashes, dependency versions, mass/faradaic/capacitive balances and electrical-closure residuals. Phase concentration is mol per environment volume; aggregate concentration is mol per total mixture volume.

The phase solver jointly advances diffusion, exchange and EC sink by backward Euler; species-specific exchange obeys detailed balance. It remains a homogenized 1D model with first-cell kinetic boundary concentrations. Stability does not ensure accuracy: independently refine mesh/time and enlarge the finite insulating domain before quantitative interpretation. See `DELIVERY_MVP02.md` and `docs/MATHEMATICAL_DOSSIER_MVP02.md`.

## Peng equation verification and validation audit

A separate development-branch audit adds explicit initial redox fraction, optional half-cell Fick boundary reconstruction and resolved-peak flags while preserving legacy defaults. See [the audit report](docs/PENG_EQUATION_AUDIT.md) and [benchmark reproduction notes](benchmarks/peng2021/README.md). The A/C/E comparison is conditional, not independently validated; source data/assumptions and unchanged physical hashes are recorded. Feed weight fractions are not silently converted to phase volume fractions.
