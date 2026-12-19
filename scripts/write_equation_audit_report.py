"""Assemble a report from executed evidence; no simulations or parameter fitting."""
import csv,json,re,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));OUT=ROOT/'results/peng_audit'


def main():
    read=lambda f:json.loads((OUT/f).read_text())
    conv=read('convergence.json');theory=read('theory/results.json');validation=read('validation.json');extended=read('extended_grid_assessment.json');limits=read('resolution_assessment.json');status=read('execution_status.json');reference=json.loads((ROOT/'benchmarks/peng2021/reference.json').read_text());equations=read('equation_traceability.json')
    log=(OUT/'test-results.txt').read_text();suite=re.search(r'(\d+) passed[^\n]*',log);testline=suite.group(0) if suite else 'No passing full-suite result found; inspect test-results.txt'
    b=theory['metrics']['baseline'];text=f'''# PHYSIMESH MVP 0.2 — equation verification and Peng validation audit

Development branch: dev/mvp02-peng-verification-audit. No merge or deployment.

## Outcome

Numerical verification and conditional model comparison were executed. Full-suite result: **{testline}**. The original pre-audit suite passed 44 tests. A subsequent targeted run of 11 UI/equation tests also passed after the final composition-display changes. The requested study saved 72 CV runs (three cases × four time steps × three grids × two boundary formulations), plus 480-cell checks for all three cases and a 960-cell check for A. Fixed physical-config hashes are preserved across numerical refinements. **No physical parameter was optimized to improve experimental agreement. Experimental validation has not passed and is not claimed.**

There was no existing Peng A/C/E execution script, config or experimental CSV in this workspace. The existing scripts/verify_mvp02.py and its saved CSVs are synthetic/numerical examples, not Peng measurements; their hashes are saved in prior_artifact_inventory.json. A new reproducible runner was created rather than mislabeling those files as experiment.

A public accepted manuscript matching A/C/E was inspected: Peng et al., *Decoupling Conductivity and Solubility in Electrolytes Using Microemulsions* (2021), DOI [10.1149/1945-7111/ac180b](https://doi.org/10.1149/1945-7111/ac180b), [OSTI accepted manuscript](https://www.osti.gov/servlets/purl/1860729). The user indicated that a paper would be uploaded; no such upload had been received when this audit was prepared. The reference identity and data transcription should be checked against that upload. Provenance, source hash, numerical graph-reading anchors and caveats are saved separately.

## Reconstructed benchmark provenance

The recipe is preserved as **mass fractions**, with S representing the Tween20/1-butanol stock (82.5/17.5 by mass). Stock fractions are kept distinct from water/oil/interface transport environments. Three-case experimental targets use published peak-density/separation entries; D, conductivity and EIS resistance use approximate numerical readings from the manuscript figures. No full experimental current–time CSV or uncertainty data were available.

| Case | S / aqueous / oil (weight %) | Fc loading (mol/kg mixture) | D apparent (m²/s) | Conductivity (S/m) | EIS R (Ω) |
|---|---|---|---|---|---|
'''
    for row in reference['records']:
        text+=f"| {row['case']} | {row['combined_S_mass_fraction']*100:.1f} / {row['components']['aqueous_KNO3_stock']*100:.1f} / {row['components']['toluene_Fc_stock']*100:.1f} | {row['Fc_loading_mol_kg_mixture']:.4f} | {row['apparent_diffusion_m2_s']:.3g} | {row['conductivity_S_m']:.3g} | {row['resistance_ohm']:.1f} |\n"
    text+='''
D is an apparent coefficient calibrated from CV in the source, not an independent transport measurement. Conductivity and R values are graph readings, not original instrument files; ±2-pixel coordinate uncertainty is recorded, and experimental repeatability is unknown. The accepted-manuscript E anodic entry appears as `066`; the 0.66 interpretation is supported by its plotted bar. The printed peak-ratio column is inconsistent with its label, so it is not used.

Common measured protocol facts were transcribed for temperature (20°C), scan rate (0.01 V/s), glassy-carbon area (0.07065 cm²), approximate sample volume (10 mL), and SCE reference. Waveform endpoints were reconstructed from the figure. Missing inputs remain explicitly **assumed**, equally for all cases: mixture density 1000 kg/m³, E0=0.3 V vs SCE, k0=1e−4 m/s (the previous conventional-example value), D_Fc+=D_Fc, zero EC/background/capacitance, and a 500 µm finite planar domain. No assumption was adjusted case by case to match peaks. These assumptions prevent independent physical validation.

The single effective-bulk environment is an explicit model reduction. It does not invent unknown Peng partition coefficients or equate weight fractions with phase volumes. It cannot validate the multiphase physics from these cases alone.

## Phase 1: numerical verification

All requested dt values (0.5, 0.25, 0.1, 0.05 s) and grids (60, 120, 240 cells) were actually executed for A, C and E. Both the original cell-centre kinetic boundary and the new optional face reconstruction were run under identical physical configurations. Every run has config.json, metrics.json and raw cv.csv. Requested versus actual time increments are saved.

The original boundary treated the first cell centre as the surface. The optional, independently derived Fick reconstruction is:

    yO_face = yO_first − r dx/(2 DO)
    yR_face = yR_first + r dx/(2 DR)
    c_face = y_face/epsilon_contact

It modifies the numerical surface-flux bounds consistently, while leaving D, k0, partitioning and other physical parameters fixed. The old method remains the default for backwards compatibility; the new benchmark explicitly selects linear_face. It is not a physical-parameter fit.

Initial reduced fraction is now configurable in both solvers. Fc is the reduced member of Fc+/Fc, so oxidation-first cases explicitly start with initial_reduced_fraction=1. The previous default (all oxidized) is preserved. The UI now renders the actual imported stock/component names and keeps recorded mass-based cases in mass units; it does not substitute the NMPI water/toluene/SLS template. The report's faradaic material balance now subtracts the initial reduced inventory; otherwise an oxidation-first case would falsely fail charge accounting.

Peak extraction now reports first-cycle interior/resolved flags and endpoint flags, supports oxidation-first and reduction-first scans, and omits separation when both resolved peaks are not present. Extrema remain discrete and include background. The source ratio label is not treated as an independently verified physical quantity.

### Reversible and equation benchmarks

'''
    text+=f"Reversible, zero-Ru, equal-D fixture at 293.15 K: predicted separation **{b['peak_separation_V']*1000:.3f} mV**, theoretical 2.218 RT/F = **{b['theoretical_peak_separation_V']*1000:.3f} mV**. First anodic peak / Randles–Sevcik = **{b['anodic_magnitude_ratio_to_theory']:.7f}**. The fixture uses fast kinetics as a theoretical limit, not as a fitted Peng parameter.\n\n"
    text+='''The five scaling fixtures passed the saved thresholds of 3% for peak magnitude, sqrt(D) and sqrt(scan rate), and 3 mV for reversible separation. Finite-domain or resistive cases are not expected to follow those ideal limits. A separate Cottrell step and the finite-volume electrode-source integral were executed. Transfer-free-energy electrochemical-potential balance, the fast-exchange effective-diffusion limit, and detailed-balance/conservation checks were also executed in the test suite.

'''
    text+=f"Cottrell relative L2 error after 1 s: **{theory['metrics']['cottrell_step']['relative_L2_after_1s']*100:.3f}%**. Across the 72 requested runs, maximum relative Fc+ + Fc inventory error was **{max(x['mass_balance_relative_error'] for x in conv):.3g}**, maximum relative faradaic/material error **{max(x['faradaic_material_relative_error'] for x in conv):.3g}**, and maximum electrical closure residual **{max(x['electrical_residual_max_V'] for x in conv):.3g} V**. The zero-loss cases conserved both redox states together. This is redox-equivalent accounting, not a spatial electroneutrality or counter-electrode model.\n\n"
    text+='''The iR identity was tested in magnitude and sign: E_interface−E_applied=−I_total Ru. Cathodic current gives a positive shift; anodic current gives a negative shift. Measured-conductivity/slab-resistance and synthetic independent-ion Nernst–Einstein paths were actually executed. Algebraic closure verifies the implementation, not the correctness of the assumed current-path geometry or experimental compensation.

### Convergence findings

| Case | 120→240 current L2 change at 0.05 s | Interfacial separation change | 0.1→0.05 s current L2 change at 240 | Interfacial separation change |
|---|---|---|---|---|
'''
    for name in 'ACE':
        s=next(r for r in limits if r['case']==name and r['successive_refinement']=='space_120_to_240');t=next(r for r in limits if r['case']==name and r['successive_refinement']=='time_0.1_to_0.05')
        text+=f"| {name} | {s['relative_L2_current_difference']*100:.4f}% | {s['interface_peak_separation_change_V']*1000:.4f} mV | {t['relative_L2_current_difference']*100:.4f}% | {t['interface_peak_separation_change_V']*1000:.4f} mV |\n"
    text+='''
Thus 120→240 passes a 1% current-change reporting target but A and E fail a 1 mV separation-change target. These are explicit resolution assessments, not pre-registered experimental acceptance tests or exact-solution error bounds. The original cell-centre formulation still differs from the finest face result by about 3–6% in current L2 at 240 cells, demonstrating a material boundary-discretization effect.

Additional grids were executed to investigate the unresolved numerical error, not to improve physical agreement:

| Case / refinement | Current L2 change | Interfacial separation change | ≤1 mV assessment |
|---|---|---|---|
'''
    for row in extended:
        text+=f"| {row['case']} / {row['refinement']} | {row['relative_L2_current_change']*100:.4f}% | {row['interface_peak_separation_change_V']*1000:.6f} mV | {'met' if row['peak_separation_change_under_1mV'] else 'NOT met'} |\n"
    text+='''
The near-threshold A 240→480 result is not rounded into a pass. All original and extended results remain saved. Passing successive-change assessments does not prove exact grid independence. No physical input changed during refinement; SHA-256 identities are in the CSV/JSON evidence.

## Phase 2: physical model and input audit

The input table traces every leaf in three reconstructed cases plus the existing NMPI example: 293 rows, with no unclassified paths. Twenty-four perturbation probes were executed solely to test wiring. They do not alter the frozen predictions.

| Input group | Actual effect and limitation |
|---|---|
| Peng normalized weight recipe | Validation/provenance only when bulk loading, density, D and conductivity are independently supplied; the direct recipe-only probe leaves current bitwise identical. No microstructure law exists. |
| Bulk mol/kg-mixture loading and density | C_total=loading × density in mol/m³. Density must be supplied explicitly. The missing Peng density is flagged as assumed; kg-mixture loading is not silently treated as molarity. |
| Existing NMPI volume-basis oil fraction | Changes nominal total loading when total molarity is absent. Its effect is a loading conversion, not a diffusion/partition/morphology prediction. |
| Phase volume fractions, K and per-environment D | Enter initial equilibrium, phase weighting, transport and detailed-balance exchange. These are independent inputs, not feed-weight fractions. |
| Legacy D, accessible fraction and two-pool rates | Inactive in phase_resolved mode. Perturbing legacy D leaves the phase-model current unchanged; actual environment D changes it. |
| Conductivity in supplied/manual EIS mode | Reported property only for CV; explicit EIS Ru controls current. The separate conductivity/slab runs activate kappa→Ru. |
| Spacing and geometry factor | Inactive in manual Ru mode. Active only for g L/(kappa A); the 3 mm slab length here is an assumption, not a measured cell path. |
| Material/species/salt names and reference label | Metadata without automatic property lookup or reference conversion. A different name does not calibrate kinetics or add a salt transport equation. |
| Total cell volume | Changes nominal inventory, not the CV trace or simulated domain length. |
| Explicit initial redox state | Changes the actual initial O/R inventory; necessary for ferrocene oxidation-first scans. |
| Background onset/slope at zero scale; Cdl=0 | Structurally available but inactive in these fixed cases. No background or capacitance was introduced to fit disagreement. |

Two scientifically justified relationships were implemented and verified, without inventing parameters:

    phi_i = (w_i/rho_i) / sum_j(w_j/rho_j)
    D_eff = sum_alpha(epsilon_alpha K_alpha D_alpha)
            / sum_alpha(epsilon_alpha K_alpha)

The first requires actual component densities and an explicitly acknowledged additive-component-volume assumption; it does not identify transport environments. It was not used to infer unknown Peng phase volumes. The second is the long-wave, local-equilibrium, fast-exchange limit for constant fractions/partition coefficients. It was checked against a coupled diffusion eigenmode test and is not a general empirical D(composition) law. Applying it again inside the phase PDE would double-count homogenization.

No new fitted composition-dependent diffusion/partition model was installed: the benchmark does not independently identify its required parameters. Fixed-potential transfer free energies and separate neutral/charged K inputs remain available, but no unsupported Peng K values were inferred.

## Phase 3: conditional experimental comparison

Comparison below uses the requested finest discretization (240 cells, 0.05 s), the face boundary and graph-read EIS Ru. Predicted current density is converted from A using the published area. Separation is evaluated on the **model interfacial coordinate** because the paper labels its CV as iR-corrected. This is still conditional: raw applied waveform, compensation implementation and residual uncompensated resistance are unavailable.

| Case | Anodic predicted / observed (mA/cm²) | Cathodic predicted / observed (mA/cm²) | Interfacial separation predicted / observed (mV) |
|---|---|---|---|
'''
    for v in validation:
        text+=f"| {v['case']} | {v['predicted_anodic_mA_cm2']:.4f} / {v['observed_anodic_mA_cm2']:.4f} | {v['predicted_cathodic_mA_cm2']:.4f} / {v['observed_cathodic_mA_cm2']:.4f} | {v['predicted_separation_interface_V']*1000:.3f} / {v['observed_separation_iR_corrected_V']*1000:.3f} |\n"
    text+='''
An especially important diagnostic is case E: its simulated applied-coordinate separation is 252 mV, superficially close to the published 241 mV, but its interfacial separation is only about 99 mV. Comparing the uncorrected model axis to the corrected experimental axis could create misleading apparent agreement. The compensation ambiguity must be resolved with original instrument exports; the model cannot silently treat those axes as equivalent.

The conductivity-derived slab path gives Ru values of about 376, 1930 and 15549 Ω for A/C/E versus graph-read EIS values about 276, 788 and 4660 Ω. This discrepancy exposes the assumed geometry/current-path limitation. Neither geometry factor nor conductivity was adjusted to force CV agreement.

Residual bars use the published scalar peaks and separations. **No pointwise experimental CV residual, waveform RMSE, statistical goodness-of-fit, confidence interval or blank correction is claimed**, because raw curves, measurement uncertainty and matched blanks were not available. The plotted experimental horizontal lines are published peak levels; they are not raw experimental traces.

## Verified, calibrated and unvalidated

**Verified on executed fixtures:** discrete transport/source balances, zero-loss Fc+/Fc inventory, redox-equivalent charge accounting with nonzero initial reduced inventory, BV reversible/Cottrell limits within stated tolerances, sqrt(D)/sqrt(scan-rate) scaling, half-cell Fick closure, detailed-balance and fast-exchange limit, conductivity/resistance formulas, iR sign/magnitude and peak extraction. Successive grid/time changes and remaining resolution limits are reported rather than hidden.

**Calibrated or conditional:** D in the manuscript was CV-derived. Graph-read conductivity/R are approximate measurements; density, kinetics, equal species D, waveform, E0 and effective single-environment reduction contain explicit assumptions. No new parameter fit occurred in this audit. Synthetic fitting examples from MVP 0.2 are not experimental validation.

**Unvalidated:** independent Peng peak predictions, full experimental current–potential traces, exact compensation, measured density/loading conversion, case-dependent Fc/Fc+ diffusion and partition, exchange kinetics, true phase fractions/morphology, background/capacitance parameters and a predictive feed-composition law. The NMPI water/toluene/SLS formulation is a different system and has not been validated by this Tween20/butanol ferrocene comparison.

## Deliverables and reproduction

- scripts/prepare_peng_reference.py: documented table/graph extraction using an already-downloaded public accepted DOCX. Primary paper binaries are kept local and excluded from redistribution.
- scripts/audit_equations.py: theory checks and complete 72-run requested factorial study, with fixed physical hashes.
- scripts/audit_inputs.py: all-input traceability, wiring perturbations and equation-to-code matrix.
- scripts/summarize_equation_audit.py: post-processing, BV residuals, successive changes and resistance-path comparison.
- scripts/extend_grid_audit.py and scripts/refine_case_A.py: additional resolution investigations without physical changes.
- tests/test_equation_audit.py: seven new equation/initial-state/peak/unit/limiting-case/UI tests.
- results/peng_audit/: every raw numerical CSV/config, plots, concentration profiles, diagnostic JSON and executed test logs.
- equation_traceability.csv/.json: each governing relationship linked to source function/line, inputs, outputs, executed checks and remaining errors.

Reproduce from the project root using the existing Python 3.12 environment:

    .venv/bin/python -m pytest -q
    .venv/bin/python scripts/audit_equations.py
    .venv/bin/python scripts/audit_inputs.py
    .venv/bin/python scripts/summarize_equation_audit.py
    .venv/bin/python scripts/extend_grid_audit.py
    .venv/bin/python scripts/refine_case_A.py
    .venv/bin/python scripts/write_equation_audit_report.py

The committed benchmark JSON files permit numerical replay without downloading the manuscript again. Preparing a new source transcription requires the original DOCX and checking its identity/hash. All scripts preserve the previous MVP 0.2 examples and outputs.

To complete experimental validation, obtain the promised paper/SI and original A/C/E CSVs, densities, uncorrected voltage/current plus instrument compensation settings, and independent transport/partition or kinetic measurements. Freeze those supplied values with provenance before re-running the same protocol. Do not retune parameters solely to match these three peak values.
'''
    (ROOT/'docs/PENG_EQUATION_AUDIT.md').write_text(text)
    table=['# Equation-to-code verification table','', '| Equation / relation | Implementation | Inputs | Outputs | Executed checks / evidence | Remaining errors |','|---|---|---|---|---|---|']
    for eq in equations:
        cells=[eq['equation']+' — '+eq['relation'],eq['implementation'],eq['inputs'],eq['outputs'],eq['executed_test_or_evidence'],eq['remaining_errors_or_limits']]
        table.append('| '+' | '.join(x.replace('|','/') for x in cells)+' |')
    (ROOT/'docs/PENG_EQUATION_TABLE.md').write_text('\n'.join(table)+'\n')
    print('Audit report generated from executed evidence:',testline)

if __name__=='__main__':main()
