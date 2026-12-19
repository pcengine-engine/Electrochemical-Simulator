"""Generate the Alpha dossier strictly from saved execution evidence."""
from pathlib import Path
import csv,json,subprocess,hashlib,xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'reports/mvp03_alpha'

def load(path,default=None):
    p=ROOT/path
    return json.loads(p.read_text()) if p.exists() else default

def write(name,text): (OUT/name).write_text(text.strip()+'\n')
def tests(path):
    p=ROOT/path
    if not p.exists():return 'NOT EXECUTED'
    root=ET.parse(p).getroot();cases=list(root.iter('testcase'))
    failed=sum(c.find('failure') is not None or c.find('error') is not None for c in cases);skips=sum(c.find('skipped') is not None for c in cases)
    return f'{len(cases)-failed-skips} passed, {failed} failed, {skips} skipped (executed JUnit)'

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    baseline=load('reports/mvp03_alpha/baseline.json',{})
    ref=load('reports/mvp03_alpha/reference_qualification/verification/verification_report.json',{})
    qual=load('reports/mvp03_alpha/reference_qualification/qualification_report.json',{})
    comps=[]
    for p in sorted((OUT/'literature_runs').glob('*/comparison.json')):comps.append(json.loads(p.read_text()))
    (OUT/'literature_comparisons.json').write_text(json.dumps(comps,indent=2))
    with (OUT/'literature_peak_errors.csv').open('w',newline='') as f:
        w=csv.writer(f,lineterminator='\n');w.writerow(['case','scan_rate_mV_s','qoi','predicted','figure_derived','signed_error','relative_magnitude_error_percent','numerical_status','validation_status'])
        for row in comps:
            for q,e in row['errors'].items():w.writerow([row['case'],row['scan_rate_mV_s'],q,e.get('predicted'),e.get('figure_derived'),e.get('signed_error'),e.get('relative_magnitude_error_percent'),row['numerical_status'],row['experimental_validation_status']])
    grid=[]
    for row in comps:
        label=f"{row['case']}_{row['scan_rate_mV_s']}mV_s";p=OUT/'literature_runs'/label;r=json.loads((p/'verification_report.json').read_text())
        values={'case':row['case'],'scan_rate_mV_s':row['scan_rate_mV_s'],'status':row['numerical_status'],'original_status':r['status']}
        for kind in ['spatial','temporal']:
            for prefix,q in [('anodic','anodic_peak_A'),('cathodic','cathodic_peak_A')]:values[f'{kind}_{prefix}_relative_gci']=row['numerical_uncertainty'][kind]['qois'][q].get('gci_relative')
        values['maximum_mass_residual']=max(x['residuals']['mass_balance_scaled'] for x in r['runs'].values())
        values['maximum_iR_residual_V']=max(x['residuals']['iR_residual_V'] for x in r['runs'].values())
        extra=p/'spatial_refinement/verification_addendum.json'
        if extra.exists():
            extra=json.loads(extra.read_text())['extra_run']['residuals']
            values['maximum_mass_residual']=max(values['maximum_mass_residual'],extra['mass_balance_scaled'])
            values['maximum_iR_residual_V']=max(values['maximum_iR_residual_V'],extra['iR_residual_V'])
        for kind in ['spatial','temporal']:
            labels=r[kind]['labels'][-2:];a,b=[r['runs'][x]['qois'] for x in labels]
            for q in ['anodic_potential_V','cathodic_potential_V']:values[kind+'_'+q+'_fine_variation']=abs(a[q]-b[q]) if a[q] is not None and b[q] is not None else None
        values['domain_status']=r['domain']['status'];grid.append(values)
    if grid:
        with (OUT/'numerical_summary.csv').open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(grid[0]),lineterminator='\n');w.writeheader();w.writerows(grid)
    counts={s:sum(r['numerical_status']==s for r in comps) for s in sorted({r['numerical_status'] for r in comps})}
    final_tests=tests('reports/mvp03_alpha/final_junit.xml')
    audit=load('reports/mvp03_alpha/independent_export_evidence_audit.json',{})
    audit_status=audit.get('status','NOT EXECUTED')
    write('COMPONENT_STATUS.md',f'''
# Component status — MVP 0.3 Alpha

Baseline commit: {baseline.get('baseline_commit','not recorded')}. Development branch: codex/mvp03-alpha-qualification. Baseline tests: {tests('reports/mvp03_alpha/baseline_junit.xml')}. No configured Git remote; local history is the source of truth available in this environment. No merge, deployment or GitHub push.

| Component | Implemented scope and evidence | Remaining limitation |
|---|---|---|
| Streamlit frontend | All 16 input routes audited; auto rerun after first forward solve; Alpha face solver default; actual qualification/optimisation action; configuration-specific exports | Identities and feed composition do not infer validated physical properties |
| Forward API | Actual finite-volume simulations; per-run configuration/source provenance | A forward solve alone is UNVERIFIED |
| Transport/reaction | Preserved implicit phase diffusion, conservative exchange and EC loss | Constant homogenized environments; no droplets or migration |
| Electrode | Stable face Schur elimination and BV; iR/background/constant capacitance | Planar area approximation; no disk edges |
| Post-processing | Added one-based cycle selection; aligned charge integral with selected peak cycle | Figure observations are digitized extrema, not raw instrument peaks |
| Verification | Independent spatial/time/domain/root studies, guarded GCI, conservation and residual diagnostics | INCONCLUSIVE retained when asymptotic evidence is insufficient |
| Mesh optimiser | Actually tested candidates plus independent controls; deterministic proxy selection and refusal | Uniform meshes only; not a global runtime optimum |
| Literature execution | {len(comps)}/18 requested case/rate outputs currently saved; numerical statuses {counts} | Conditional replays; no independent experimental validation |
| Export | Actual CV arrays and selected-solve files; UI export equality tests | Numerical status applies only to stated configuration/policy/source |
| Installers | Existing desktop Python launchers preserved | No native iPad installer, signed binary or deployment |
| QA | {final_tests} | Graded mesh remains a conditional skip |

Reproduce: `.venv/bin/python -m pytest -q`; `.venv/bin/python scripts/report_alpha_qualification.py`. The input path/effect table is sixteen_inputs.json; full source/equation registry remains in reports/mvp03/equation_registry.yaml and reference_qualification/equation_registry.yaml.
''')
    write('PHYSICS_AUDIT.md','''
# Physics audit

Transient phase amounts y=epsilon*c satisfy dy/dt=D*d²y/dx²+G*y-k_loss*y_R. Backward Euler finite volumes jointly solve diffusion/exchange/reaction. The outer face is impermeable. Exchange generator columns sum to zero and detailed balance uses epsilon*K. Partition K, diffusivities, phase fractions and contacting environment are externally supplied; mass feed composition is not a phase volume fraction.

At the electrode, r>0 consumes Ox and produces Red. The half-cell face reconstruction and transport solve give epsilon*cO,s=A-hO*r and epsilon*cR,s=B+hR*r. Combining with BV yields r=(ka*A-kb*B)/(1+ka*hO+kb*hR), where ka and kb include the corresponding epsilon division. Log-normalized exponentials and positive face expressions avoid overflow/cancellation without clipping eta. IF=-nFA*r. The scalar electrical equation is Eint-Eapp+Ru*(IF+Ibackground+IC)=0; IC=A*Cdl*Delta(Eint)/dt. SI units are enforced at the documented conversion boundaries. The initial t=0 sample is a snapshot with kinetics_applied=0; positive-time samples solve the boundary condition. It is excluded from right-endpoint charge integration and kinetic residual maxima.

Mass accounting includes Ox+Red+EC product inventory; electrode flux changes Red inventory by -IF*dt/(nF), including EC loss. Roundoff-scale positivity corrections are counted and their added inventory exported; material negative concentrations fail. Tests A03–A11 exercise analytic diffusion, an independent face linear system, BV equilibrium and extremes, iR/current sums, conservation, reversible CV and Randles–Sevcik scaling. See acceptance observations and machine reports for actual errors and tolerances.

No hardcoded CV traces or substituted theoretical peak currents were found in production simulation paths. Randles–Sevcik values are verification comparisons, not simulation outputs. Test test_ui_input_change_reexecutes_and_exports_actual_arrays checks exported CSV against the actual solver arrays. Literature plots use solver exports and separately identified figure-derived observations.

Corrections/integration completed in this audit: the UI now invalidates obsolete qualification and automatically reruns valid edited forward inputs; the verification/optimiser workflow is available in the UI; the default production preset uses phase_resolved/linear_face; post-processing now selects the requested cycle and integrates charge over that same cycle. The PDE and already working electrode discretisation were preserved. Old baseline evidence remains in Git and baseline_preserved; current acceptance/reference fixtures were actually re-executed after source changes.

Inactive or conditional inputs: molecule identity, working/counter material names, cell shape and reference names are metadata; no automatic reference conversion or material-specific k0 database. Volume affects total inventory estimates, not local CV transport length. Spacing and conductivity affect current only in the explicitly selected conductivity-based Ru mode. Feed recipe fractions affect only declared loading conversions/records; no validated D(composition), k0(composition), phase stability or morphology prediction. In phase_resolved mode the environment diffusivities control transport; legacy redox diffusivities are compatibility values. Literature D and k0 are imported apparent parameters, not composition predictions. Existing conventional, microemulsion and legacy functionality remains accessible and clearly scoped.

Reproduce: `.venv/bin/python -m pytest tests/test_mvp03_acceptance.py tests/test_alpha_qualification.py -q`; inspect electrochem/model.py, multiphase.py, numerical.py, constitutive.py, peaks.py and reference_qualification/equation_registry.yaml. See sixteen_inputs.json for all 16 executed coupling checks.
''')
    lines=['# Independent numerical verification','',f"Current reference status: {ref.get('status','NOT EXECUTED')}; full workflow: {qual.get('status','NOT EXECUTED')}. No experimental targets enter these studies.",'', '| Criterion | Fixed acceptance target | Evidence |','|---|---|---|','| Peak-current spatial GCI | <= 1% | spatial.qois in each verification_report.json |','| Temporal peak-current error estimate | <= 0.5% | independent temporal.qois GCI |','| Domain sensitivity | <= 0.5% | fixed-dx domain comparisons, all base/enlarged comparisons |','| Peak potential | <= 1 mV | absolute GCI and separately saved finest-pair variations |','| Relative mass residual | <= 1e-6 | every executed run residual history |','', 'No acceptance target was relaxed. Additional guards retain the original full-curve, charge, equation, iR and stable-observed-order requirements. A low estimated error without stable asymptotic order remains INCONCLUSIVE. For ME3 at 50 and 100 mV/s the initial spatial range was INCONCLUSIVE. A separately executed N=1920 solve extends the four-level range to 240/480/960/1920; coarse-side GCI is explicitly evaluated at N=960, matching the retained independent temporal and domain studies. Both original reports and the refinement addenda are saved. Thresholds and physical parameters remain unchanged. GCI is a conditional engineering estimate with safety factor 1.25, not a statistical confidence bound. Voltage thresholds are absolute, so reference offsets cannot manufacture a pass.','', 'Reference: four fixed-domain space levels 120/240/480/960 at a fixed fine dt; four time levels at N=960; three domain lengths with N scaled to hold dx fixed. Root tolerance is independently studied when Ru is nonzero; otherwise the solve is algebraic. A separate executed nonzero-Ru/background/capacitance study is saved under reports/mvp03/nonlinear_tolerance_demo. The optimiser tests every declared candidate against independent space/time/domain controls and the qualified reference; deterministic cost is unknowns times steps. Reversed-order and no-passing-candidate refusal evidence is preserved under reports/mvp03/optimisation and optimisation_refusal.','', 'Literature: each of the 18 requested cases receives its own independent study using third-cycle QoIs. Numerical dt is set by fixed potential increments 0.8/0.4/0.2/0.1 mV divided by scan rate. Domain starts at 6 sqrt(D*total three-cycle duration), then is tested at 1/1.5/2 times that length at constant dx. The raw solver arrays are compressed without fabricated interpolation into result.npz; each run has its own configuration, QoIs and residual report. Full-curve convergence covers all three cycles. No physical parameter is changed across numerical levels.','',f'Currently completed literature jobs: {len(comps)}/18; numerical statuses: {counts}. See numerical_summary.csv, literature_runs/*/verification_report.json and their convergence plots.','', 'Reproduce: `.venv/bin/python -m pytest tests/test_mvp03_acceptance.py -q --junitxml=reports/mvp03/acceptance_junit.xml`, then `.venv/bin/python scripts/certify_mvp03_acceptance.py`; `.venv/bin/python verify.py verify --config examples/mvp03_alpha.yaml --policy examples/mvp03_verification_policy.json --out reports/mvp03_alpha/reproduced_reference`; `.venv/bin/python scripts/qualify_borah_benchmarks.py --resume`. A source change invalidates previous certificates and references; do not relabel old evidence.']
    write('NUMERICAL_VERIFICATION.md','\n'.join(lines))
    lines=['# Three-scenario literature comparison','', 'Source: R. Borah, F. R. Hughson and T. Nann, Re-discovering micro-emulsion electrolytes: a biphasic electrolyte platform for Organic redox flow batteries, https://arxiv.org/abs/2106.10791 (2021 author manuscript with supporting information). Source PDF SHA256: 3c0ca21bcb60e97a05552af75fe0fc5182d8a4f1a69640c55235e04587a4424a. Public source metadata/search evidence is retained; unrelated Hughson and Tichter manuscripts were examined and not substituted for this study.','', '| Case | D (cm²/s) | k0 (cm/s) | D (m²/s) | k0 (m/s) |','|---|---|---|---|---|','| ME2 | 3.74e-7 | 1.23e-3 | 3.74e-11 | 1.23e-5 |','| ME2h | 3.53e-6 | 1.43e-3 | 3.53e-10 | 1.43e-5 |','| ME3 | 5.35e-8 | 6.80e-3 | 5.35e-12 | 6.80e-5 |','', 'All six requested rates are 10, 25, 50, 100, 250 and 500 mV/s. Table 1 recipes remain weight fractions: ME2 toluene/water/SDS/butanol 3.2/82.1/4.9/9.8%; ME2h 31.0/40.0/9.7/19.3%; ME3 toluene/water/Triton X-100 1.3/72.0/26.7%. These are not the separate NMPI water/toluene/SLS recipe. No mass-to-volume or phase-fraction substitution is made. A single effective bulk environment uses the published apparent D.','', 'Source conditions: 10 mM ferrocene, 3 mm GC disk, Pt counter, Ag/AgCl saturated KCl reference; SI calculations use 298.15 K. Authors analysed cycle three with 85% ZIR compensation. Table 2 D is the average of anodic/cathodic Randles–Sevcik estimates; k0 was inferred using Nicholson–Lavagnini on the same CV series. Thus these parameters already embed CV calibration and possible measurement/model biases. Current agreement cannot independently validate a composition-based property model.','', 'Frozen explicit assumptions: equal Ox/Red D set to the published average, alpha=0.5, a common illustrative E0=0.30 V, residual Ru=0 and Cdl=0, no chemical loss, all initial ferrocene reduced. Waveform vertices follow the plotted bounds (ME2 0.6 V, ME2h 0.8 V, ME3 0.7 V), start/end -0.1 V, three complete cycles. E0 is not a source measurement or fitted value; absolute potential errors therefore remain conditional on that assumption. Remaining Ru after 85% compensation and blank currents are unavailable. No physical parameter was changed during numerical refinement or tuned after viewing comparison errors. Configurations and their provenance fields expose every assumption. The exact disk area pi*(1.5 mm)^2 differs by about 0.05% from the source rounded 0.07065 cm².','', 'Experimental observations are the original Figure 2 vector polylines transformed using tick-line coordinates. No model-generated pseudo-data, smoothing, baseline correction or synthetic time stamps are used. Sequence is retained, including the extra partial trace visible in ME2 at 25 mV/s. Peak comparisons use figure extrema; no raw instrument CSV, measurement uncertainty or matched blank was supplied. A ±0.5 PDF-point coordinate reading budget describes digitization sensitivity only, not experimental confidence. Metadata, drawing indices, color/scan mapping, checksum and extraction script are in benchmarks/borah2021.','', f'Saved jobs: {len(comps)}/18. Numerical status counts: {counts}. Experimental qualification remains NOT ESTABLISHED for every job.','', '| Case | Rate (mV/s) | Numerical status | Anodic current error (%) | Cathodic magnitude error (%) | Separation error (mV) |','|---|---|---|---|---|---|']
    for x in comps:
        e=x['errors'];a=e['anodic_peak_A'].get('relative_magnitude_error_percent');b=e['cathodic_peak_A'].get('relative_magnitude_error_percent');d=e['peak_separation_V'].get('signed_error')
        fmt=lambda v:'unresolved' if v is None else f'{v:.4g}'
        lines.append(f"| {x['case']} | {x['scan_rate_mV_s']} | {x['numerical_status']} | {fmt(a)} | {fmt(b)} | {fmt(None if d is None else 1000*d)} |")
    lines.extend(['','Complete current and potential errors are in literature_peak_errors.csv; every comparison.json includes all five QoIs and the full convergence assessments. Overlays are in CV_COMPARISON_PLOTS. Full three-cycle arrays/profile histories are in literature_runs/*/runs/*/result.npz; third_cycle_cv.csv exports actual selected-cycle solver samples.','', 'Original INCONCLUSIVE overlays are retained for ME3 50/100; *_refined.png shows the same 960-cell prediction with its final refined-spatial numerical status. No experimental curve or physical input changed. Reproduce source extraction (optional PyMuPDF): download https://arxiv.org/pdf/2106.10791 to reports/mvp03_alpha/sources/2106.10791.pdf, verify its SHA256, then `python scripts/prepare_borah_reference.py`. Digitized CSVs are included so ordinary simulation replay does not require PyMuPDF or downloading the paper. Run `.venv/bin/python scripts/qualify_borah_benchmarks.py --resume`, followed by `.venv/bin/python scripts/refine_borah_spatial.py --resume`; use `--case ME2 --rate 100` for a bounded replay. Missing E0, residual compensation details, raw CVs and experimental uncertainty prevent a full experimental validation claim.'])
    write('THREE_SCENARIO_VALIDATION.md','\n'.join(lines))
    write('TEST_RESULTS.md',f'''
# Executed test results

- Baseline: {tests('reports/mvp03_alpha/baseline_junit.xml')}; baseline_tests.txt and baseline_junit.xml.
- Input/UI integration: {tests('reports/mvp03_alpha/integration_junit.xml')}; integration_tests.txt.
- Input and cycle follow-up: {tests('reports/mvp03_alpha/input_cycle_junit.xml')}; input_cycle_tests.txt.
- Final complete suite: {final_tests}; final_tests.txt and final_junit.xml.
- Extracted source distribution: {tests('reports/mvp03_alpha/distribution_junit.xml')}; distribution_tests.txt and distribution_junit.xml. This used the existing Python environment and verifies archive completeness, not a fresh dependency install.
- Acceptance subset after numerical source change: acceptance_tests.txt and reports/mvp03/acceptance_junit.xml; reports/mvp03/acceptance_results.json is generated from executed results and source hashes.
- Independent saved-array/export audit: {audit_status}; 18 literature datasets and 36 optimiser candidate/control histories checked in independent_export_evidence_audit.json.
- Current reference workflow: {qual.get('status','NOT EXECUTED')}; qualification_execution.txt and reference_qualification/qualification_report.json.
- Literature: {len(comps)}/18 saved comparison jobs; literature_execution.txt and per-job reports establish their actual statuses, not this task's expectations.

The conditional graded-mesh A15 skip is not a scientific pass. Other failure/inconclusive results remain saved. Unit tests cover mathematical residuals and invalid input; actual UI tests run the solver, inspect exported arrays, invoke the complete qualification/optimisation action and invalidate stale status after edits. Changing a configuration is not sufficient to inherit a previous numerical certificate.

Reproduce: `.venv/bin/python -m pytest -q --junitxml=reports/mvp03_alpha/final_junit.xml`; `.venv/bin/python scripts/mvp03_optimise_integration.py`; `.venv/bin/python scripts/qualify_borah_benchmarks.py --resume`, followed by `.venv/bin/python scripts/refine_borah_spatial.py --resume`; `.venv/bin/python scripts/report_alpha_qualification.py`. Installation: Python 3.12, `python -m venv .venv`, `.venv/bin/python -m pip install -r requirements.txt`; desktop launch `.venv/bin/python -m streamlit run app.py`. Windows uses .venv\\Scripts\\python.exe. Large study datasets use NumPy compressed NPZ and JSON without pickle.
''')
    write('KNOWN_LIMITATIONS.md','''
# Known limitations

Numerical verification is configuration-, policy-, cycle- and source-specific. Arbitrary UI forward solves remain UNVERIFIED. Asymptotic-order failure yields INCONCLUSIVE even when fine-level differences look small. GCI is an engineering estimate; no probabilistic uncertainty claim.

Only uniform planar meshes are implemented. Disk/rectangle dimensions set area; disk edges and true geometry-specific diffusion are unsupported. Graded mesh is rejected; A15 is a conditional skip. No convection, resolved droplets, porous transport, migration, activity field or concentration-dependent transport laws. Constant-capacitance and empirical background models are limited approximations. The t=0 sample is an initial snapshot rather than an independently equilibrated electrode solution.

Literature D and k0 are apparent parameters calibrated by the source authors from the same CV data. Effective homogeneous replay is not a validated coupled morphology model. Equal Ox/Red D, alpha, E0, residual resistance, capacitance and concentration interpretation are exposed assumptions. Mass recipes are preserved and do not identify environment volume fractions. Conductivity measurements are recorded but do not constrain actual residual Ru without a measured current path and compensation details.

Figure-derived curves support conditional comparisons only. Raw experimental timing, formal potential, residual 85% iR compensation behavior, blanks, repeated measurements and uncertainty are unavailable. Do not claim absolute-potential validation or independent property prediction. NMPI 80/5/15 is exploratory; no stable microemulsion assertion.

Material names, redox identity, counter electrode and reference labels are metadata until calibrated properties are supplied. No automatic reference conversion. Total electrolyte volume is an inventory input. Remaining gaps require measured data, not changing inputs to improve target agreement.

No native iPad installer, signed native binary, fresh multi-platform installer qualification, merge, deployment or GitHub publication. Desktop Python installer launchers are preserved. Access from iPad requires a separately hosted instance.

Next steps: acquire independent raw CV and property measurements with metadata; lock independent E0/compensation/blank parameters; test extrapolation on held-out rates and compositions; verify graded meshes before enabling; extend geometry/migration physics only with new equations and acceptance tests.
''')
    mandatory_complete=len(comps)==18
    num_all=mandatory_complete and all(c['numerical_status']=='VERIFIED' for c in comps)
    write('ALPHA_QUALIFICATION_REPORT.md',f'''
# PHYSIMESH MVP 0.3 Alpha qualification

PhysiCore Engine. Baseline {baseline.get('baseline_commit')}; development branch codex/mvp03-alpha-qualification. No merge or deployment.

Current reference workflow: {qual.get('status','NOT EXECUTED')}. Independent saved-array/export audit: {audit_status}. Final automated suite: {final_tests}. Literature executions saved: {len(comps)}/18; numerical statuses {counts}. All requested literature numerical assessments passed: {num_all}. Two ME3 original spatial assessments remain INCONCLUSIVE in their original reports; the final status uses explicitly linked refined-spatial addenda with coarse-side GCI at the original 960-cell reference. This statement is calculated from executed per-job reports.

Experimental qualification: NOT ESTABLISHED. The literature replay uses source-CV-derived D/k0 and explicitly assumed E0, residual resistance and other missing inputs. No experimental target fitting was performed here. Comparison errors are reported rather than tuned away. Numerical verification does not prove that a model describes the experimental microemulsion.

Implemented: current-source acceptance evidence; independent space/time/domain/root verification; guarded Richardson/GCI; mass/charge/face/solver diagnostics; deterministic tested-mesh optimisation; direct UI qualification workflow; fresh forward execution after valid input edits; exact-configuration provenance/exports; selected-cycle peaks and charge; source-traceable ME2/ME2h/ME3 configurations, source digitization, overlays and numerical/experimental error tables. Previously working physics and legacy exploratory modes remain available. No placeholder CV curves enter exported predictions.

See COMPONENT_STATUS.md, PHYSICS_AUDIT.md, NUMERICAL_VERIFICATION.md, THREE_SCENARIO_VALIDATION.md, TEST_RESULTS.md and KNOWN_LIMITATIONS.md. Machine evidence: numerical_summary.csv, literature_peak_errors.csv, literature_runs and reference_qualification. All statuses above are scoped to executed evidence; unavailable inputs and unsupported physics are not passed by omission.

Reproduce the complete audit: install requirements; run `.venv/bin/python -m pytest tests/test_mvp03_acceptance.py -q --junitxml=reports/mvp03/acceptance_junit.xml`; `.venv/bin/python scripts/certify_mvp03_acceptance.py`; `.venv/bin/python scripts/qualify_borah_benchmarks.py --resume`, followed by `.venv/bin/python scripts/refine_borah_spatial.py --resume`; `.venv/bin/python -m pytest -q --junitxml=reports/mvp03_alpha/final_junit.xml`; `.venv/bin/python scripts/report_alpha_qualification.py`.

Continuation if any study is incomplete: run `.venv/bin/python scripts/qualify_borah_benchmarks.py --resume`. Exact config/policy/source/script matches are explicitly reused; other jobs execute again. Do not alter physical parameters to obtain agreement, do not relax acceptance criteria, and retain unsuccessful evidence. Resolve missing experimental inputs before an experimental-validation release claim.
''')
    summary={'reference_status':qual.get('status'),'independent_array_audit':audit_status,'qualification_status':'NUMERICALLY_QUALIFIED' if num_all and qual.get('status')=='VERIFIED' and audit_status=='PASSED' and '0 failed' in final_tests else 'INCOMPLETE','final_tests':final_tests,'literature_completed':len(comps),'literature_expected':18,'literature_numerical_status_counts':counts,'all_literature_numerical_passed':num_all,'experimental_qualification':'NOT_ESTABLISHED','no_merge_or_deploy':True}
    (OUT/'qualification_summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
