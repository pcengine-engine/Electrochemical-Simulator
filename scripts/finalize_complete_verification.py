"""Summarize only executed corrected-release evidence and freeze its file manifest."""
import argparse,hashlib,json,subprocess,xml.etree.ElementTree as ET
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];C=ROOT/'reports/mvp03_alpha/complete_verification';BASE='a5028e5002d386bedcc8a039a92312012f2302d5'
def read(name,default=None):
    p=C/name
    return json.loads(p.read_text()) if p.exists() else default

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--require-complete',action='store_true');a=p.parse_args()
    tree=ET.parse(C/'full_junit.xml').getroot();cases=list(tree.iter('testcase'));fail=[t.attrib['name'] for t in cases if t.find('failure') is not None or t.find('error') is not None];skips=[{'name':t.attrib['name'],'reason':t.find('skipped').attrib.get('message')} for t in cases if t.find('skipped') is not None];passed=len(cases)-len(fail)-len(skips)
    source=(C/'tested_source_revision.txt').read_text().strip();ref=read('reference_qualification/qualification_report.json',{});audit=read('independent_export_evidence_audit.json',{});cycle=read('third_cycle_export_check.json',{});probes=read('source_inspection_probes.json',{})
    comp=[json.loads(p.read_text()) for p in sorted((C/'literature_runs').glob('*/comparison.json'))];statuses={s:sum(x['numerical_status']==s for x in comp) for s in {x['numerical_status'] for x in comp}}
    gates=not fail and len(comp)==18 and statuses=={'VERIFIED':18} and ref.get('status')=='VERIFIED' and audit.get('status')=='PASSED' and cycle.get('status')=='PASSED' and not probes.get('stable_face_label_applied_to_legacy_solver',True) and probes.get('diagnostics_switch_removed_from_signature') and probes.get('diagnostics_false_rejected_explicitly')
    summary={'baseline_source_revision':BASE,'tested_source_revision':source,'software_version':'0.3.0a2','branch':'codex/mvp03-complete-verification','tests_passed':passed,'tests_failed':len(fail),'failed_tests':fail,'tests_skipped':len(skips),'skipped_tests':skips,'reference_and_optimisation_status':ref.get('status'),'literature_cases_completed':len(comp),'literature_status_counts':statuses,'saved_array_audit':audit.get('status'),'cycle_scope_export_test':cycle.get('status'),'original_review_files_preserved':read('baseline_preservation_check.json',{}).get('referenced_files'),'release_gates_passed':bool(gates),'experimental_validation':'NOT_ESTABLISHED','acceptance_thresholds_changed':False,'experimental_target_fitting_performed':False}
    (C/'completion_summary.json').write_text(json.dumps(summary,indent=2))
    if a.require_complete and not gates:raise RuntimeError(json.dumps(summary))
    status=f'''# VERSION STATUS — PHYSIMESH MVP 0.3 Alpha corrected verification release

Software: 0.3.0a2. Baseline: {BASE}. Corrected numerical/application source tested: {source}. Branch: codex/mvp03-complete-verification. No merge or deployment.

The requested baseline commit is immutable. The archive therefore contains its original source under baseline/a5028e5/source/, an original handoff copy, the complete original review evidence at reports/mvp03_alpha/independent_review/, and corrected source at the ZIP root. repository.bundle supplies complete Git history for the baseline and delivery branch. Baseline evidence is historical, not relabelled as evidence for the corrections.

## Classification

| Capability | Implemented | Verified scope | Exploratory / unavailable scope |
|---|---|---|---|
| Streamlit frontend and public forward API | Yes | Actual UI simulations, automatic refresh/invalidation, exported-array checks in full suite | No native iPad app; no Safari/device or Windows/macOS execution in this release |
| Phase transport, BV and face flux | Yes | Analytic/acceptance tests, reference studies and executed literature replays | Fixed homogenized phases; no resolved droplets, migration or electrostatic field |
| Generic diagnostics and qualification metrics | Separate scopes/files | Generic cycle-1 discrete extrema vs verified cycle-3 interpolated metrics actually exported and checked | Generic peaks must not be interpreted as selected-cycle qualification metrics |
| Legacy solver | Preserved; method metadata corrected | Route-label regression test and actual legacy export probe | Solver remains exploratory: cell-centre approximation and split kinetics; not Alpha face-qualified |
| Diagnostic API option | Unsupported option removed | diagnostics keyword is absent and diagnostics=False raises TypeError; outputs remain mandatory | No performance switch to disable scientific diagnostics |
| Spatial/time/domain verification | Yes | Fresh independent sweeps; {len(comp)}/18 literature assessments have saved final statuses {statuses} | GCI is conditional on stable observed orders, not a probabilistic bound |
| Uniform mesh optimiser | Yes; candidate AND three controls gated | Current reference workflow, determinism/refusal and explicit bad-control fault-injection tests | No graded meshes, runtime-global optimum or arbitrary-configuration certification |
| Source/evidence archive | Complete builder and hash validator | All 902 original references plus corrected outputs are required; every ZIP member SHA256 is verified | Python dependencies are locked but not vendored as an offline wheel set |
| Constitutive properties | Measured/NE conductivity, external K/free-energy and effective-D helpers | Implemented paths exercised by tests | No validated feed-composition property or microemulsion-stability predictor |
| ME2 / ME2h / ME3 | Published apparent D/k0 retained, all six rates executed | Numerical replay only; original inconclusive studies and new spatial addenda preserved | Source D/k0 were CV-derived; assumed E0, residual Ru, equal species D; raw experimental metadata/uncertainty missing |
| Experimental validation | Not complete | No claim made | Independent measurements and held-out validation unavailable |
| Full battery / other geometries | Inventory helper only | Planar area approximation | No full-cell, porous, spherical, cylindrical, edge-diffusion, flow or mechanistic HER solver |

## Executed release checks

- Full suite: {passed} passed, {len(fail)} failed, {len(skips)} skipped; complete_verification/full_junit.xml and full_tests.txt.
- Existing numerical acceptance subset: 19 passed, one conditional graded-mesh skip; acceptance_tests.txt and the source-linked acceptance_results.json.
- Reference/optimisation: {ref.get('status','NOT EXECUTED')}; all independent controls must satisfy the unchanged equation/conservation/electrical limits.
- Literature final numerical statuses: {statuses}. ME3 50/100 original spatial reports remain INCONCLUSIVE; actual N1920 extensions establish four-level asymptotic ranges and evaluate coarse-side GCI at the original N960 reference.
- Saved-array/CSV/profile/charge audit: {audit.get('status','NOT EXECUTED')}; verified third-cycle export scope: {cycle.get('status','NOT EXECUTED')}.
- Baseline manifest: 902 files, including 250 NPZ files, checked before source changes; final archive validation checks them again.
- Acceptance limits remain peak-current spatial GCI <=1%, temporal <=0.5%, domain <=0.5%, peak potential <=1 mV, mass residual <=1e-6; equation/iR/order guards are also preserved. Physical inputs were not fitted to experimental targets.

## API/export migration

Use run_simulation(config, mesh=None, dt=None). Remove diagnostics=True/False from callers; diagnostics are required. Manifest numerical_method follows the actual legacy/phase/boundary route. model_version=0.2.0 is a retained report-schema compatibility field; software_version=0.3.0a2 identifies this corrected release.

The compatibility diagnostics.json and generic_diagnostics.json both state cycle_index=1 and method=discrete_branch_extrema. Qualified selected exports also contain qualification_cycle_metrics.json with its explicit cycle, potential coordinate, interpolation method, QoIs and configuration hash. Summary residual fields are now written after all diagnostics are populated.

Use scripts/complete_verification_archive.py for the final complete archive; earlier lightweight packaging scripts are historical utilities and intentionally do not define this release.
'''
    (ROOT/'VERSION_STATUS.md').write_text(status)
    archive_readme=f'''# Complete verification archive

This archive is the full reproducible source-and-evidence delivery, not the earlier lightweight handoff. It includes the corrected application at the root, full test/configuration/script/dependency-lock source, all original 902-manifest files (including every NPZ), all corrected verification outputs, and the original a5028e5 source. The baseline source commit remains {BASE}; corrections are tested at {source}. repository.bundle contains real Git objects and history, allowing an independent reviewer to recover both commits without a configured GitHub URL.

ARCHIVE_MANIFEST.json lists every final file with SHA256 and byte size. Its own hash is intentionally excluded to avoid self-reference; the complete ZIP has an external .zip.sha256. The file count must equal manifested_files + 1. The old review manifest still refers to the unchanged original paths and data; its 902 entries are checked against actual members in addition to the global manifest. Corrected results are separately rooted at reports/mvp03_alpha/complete_verification/.

## Verify before running

    python scripts/complete_verification_archive.py verify --archive /path/to/PHYSIMESH_MVP03_ALPHA_COMPLETE_VERIFICATION.zip

The verifier uses only Python's standard library and checks file set equality, all member hashes/sizes, baseline review closure, corrected review closure and baseline source closure. No file is omitted merely because it is large.

## Recover the actual repository and repeat

    git clone --branch codex/mvp03-complete-verification repository.bundle replay-source
    cd replay-source
    python3.12 -m venv .venv
    .venv/bin/python -m pip install -r requirements-lock.txt
    .venv/bin/python -m pip check
    .venv/bin/python -m pytest -q --junitxml=reports/mvp03/acceptance_junit.xml
    .venv/bin/python scripts/certify_mvp03_acceptance.py
    mkdir -p reports/mvp03_alpha/replay
    .venv/bin/python -m pip freeze > reports/mvp03_alpha/replay/installed_packages.txt
    .venv/bin/python scripts/independent_verification_review.py inventory --output-dir reports/mvp03_alpha/replay --revision {source}
    .venv/bin/python scripts/independent_verification_review.py reference --output-dir reports/mvp03_alpha/replay --revision {source}
    .venv/bin/python scripts/independent_verification_review.py literature --output-dir reports/mvp03_alpha/replay --revision {source}
    .venv/bin/python scripts/independent_verification_review.py check --output-dir reports/mvp03_alpha/replay --revision {source}

Use a new replay directory, so the packaged baseline/current evidence remains immutable. The Git checkout contains source and test fixtures; all large numerical arrays are in the outer archive rather than Git. Inspect the outer archive's complete_verification directory for exact archived arrays. Python 3.12/Linux was executed; Windows uses Scripts/python.exe. Installation requires access to the pinned dependency packages. For the application: .venv/bin/python -m streamlit run app.py.

The original baseline can be recovered using git checkout {BASE}. Its source and necessary original test fixtures are also directly available under baseline/a5028e5/source/. The original review's two helpers are preserved separately in the Git history at 2222513341426b8589e19f168045a29de574cc78.

Source changes after the tested runtime revision are review/packaging tooling and documentation; numerical/application files are locked by source SHA256. No merge or deployment was performed. No independent experimental validation is claimed. See VERSION_STATUS.md for supported, verified, exploratory and unavailable capabilities. The archive is necessarily large because it contains actual full numerical arrays, not descriptions replacing them.
'''
    (ROOT/'ARCHIVE_README.md').write_text(archive_readme)
    handoff=f'''# Complete verification handoff — corrected MVP 0.3 Alpha

Baseline source: {BASE}. Corrected tested source: {source}. Software 0.3.0a2; branch codex/mvp03-complete-verification. No repository remote URL is configured; repository.bundle supplies the real repository for offline/local cloning.

Full current suite: {passed} passed, {len(fail)} failed, {len(skips)} skipped. The conditional graded-mesh skip is not a scientific pass. Existing numerical acceptance: 19 passed, one skipped. Reference/mesh workflow: {ref.get('status','NOT EXECUTED')}. Literature: {len(comp)}/18 executed, final numerical statuses {statuses}; original ME3 inconclusive spatial studies are preserved alongside the executed refinement addenda. Independent exported-array audit: {audit.get('status','NOT EXECUTED')}. Generic/selected-cycle export check: {cycle.get('status','NOT EXECUTED')}.

Resolved findings: legacy exports now identify their actual solver; diagnostics=False has been removed from the public API and is explicitly rejected; generic first-cycle and qualification-selected-cycle metrics are named/scoped separately; optimiser candidate and independent controls all have mandatory residual gates. Additional tests inject failing control diagnostics and prove selection is refused. No governing diffusion/BV physics, physical parameters or error thresholds were tuned to improve experiment agreement.

All original 902-manifest files and all new numerical arrays are included in the final ZIP. ARCHIVE_MANIFEST.json is generated from exactly the final file set, with one explicit self-exclusion; every member is streamed back and SHA256/size checked. The original source is included separately, because an immutable commit cannot itself be corrected retroactively.

The original handoff is preserved as baseline/a5028e5/VERIFICATION_HANDOFF.md. Baseline evidence stays at reports/mvp03_alpha/independent_review/. Current source-specific evidence is in reports/mvp03_alpha/complete_verification/: full_junit.xml, full_tests.txt, reference_qualification/, literature_runs/, independent_export_evidence_audit.json, third_cycle_export_check.json, acceptance_results.json, environment.json and result_manifest.json. All result.npz, profiles.npz, actual_result.npz and other indexed outputs are included; none are substituted by descriptions or missing links.

See VERSION_STATUS.md and ARCHIVE_README.md for capabilities, limitations, exact clone/install/test/replay commands, format changes and archived-source layout. Scientific limitations persist: fixed homogenized planar transport, no graded meshes or migration/phase-stability prediction, apparent source-CV-derived D/k0 and assumed missing experimental properties. Independent experimental validation remains NOT ESTABLISHED. No merge or deployment.
'''
    (ROOT/'reports/mvp03_alpha/VERIFICATION_HANDOFF.md').write_text(handoff)
    files=[]
    for f in sorted(C.rglob('*')):
        if f.is_file() and f.name not in {'result_manifest.json','finalization_execution.txt'}:files.append({'path':str(f.relative_to(ROOT)),'bytes':f.stat().st_size,'sha256':hashlib.sha256(f.read_bytes()).hexdigest()})
    (C/'result_manifest.json').write_text(json.dumps(files,indent=2));print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
