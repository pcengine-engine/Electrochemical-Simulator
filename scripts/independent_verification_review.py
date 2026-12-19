"""Fresh execution driver for independent review of source revision a5028e5.

Only output-directory routing is changed when invoking the existing literature
scripts. No physics, source parameters, error targets or solver functions are
patched. No --resume flag is used; prior numerical outputs are never reused.
"""
import argparse,ast,datetime,hashlib,importlib.metadata,json,os,platform,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
OUT=ROOT/'reports/mvp03_alpha/independent_review'
REVISION='a5028e5002d386bedcc8a039a92312012f2302d5'

def write(name,data):
    OUT.mkdir(parents=True,exist_ok=True);(OUT/name).write_text(json.dumps(data,indent=2,allow_nan=False))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT,text=True).strip()

def inventory():
    from electrochem.registry import save_registry
    from electrochem.verification import source_hashes
    files=git('ls-files').splitlines();write('repository_files.json',files)
    modules=[]
    for name in ['app.py','run.py','verify.py','qualification_workflow.py']+[str(p.relative_to(ROOT)) for p in sorted((ROOT/'electrochem').glob('*.py'))]:
        p=ROOT/name;tree=ast.parse(p.read_text());nodes=[{'name':n.name,'kind':type(n).__name__,'line':n.lineno} for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))]
        modules.append({'file':name,'sha256':sha(p),'definitions':nodes})
    write('module_inventory.json',modules);save_registry(OUT/'equation_registry.yaml')
    pins=(ROOT/'requirements-lock.txt').read_text().splitlines();actual=(OUT/'installed_packages.txt').read_text().splitlines()
    norm=lambda rows:sorted(x.strip().lower().replace('_','-') for x in rows if x.strip() and not x.startswith('#'))
    data={'repository_url':None,'url_status':'No configured Git remote; not independently publishable or cloneable by URL','remotes':git('remote','-v'),'tested_source_revision':REVISION,'head_at_inventory':git('rev-parse','HEAD'),'review_branch':git('branch','--show-current'),'original_branch':'codex/mvp03-alpha-qualification','worktree':str(ROOT),'python':sys.version,'executable':sys.executable,'prefix':sys.prefix,'platform':platform.platform(),'machine':platform.machine(),'cpu_count':os.cpu_count(),'venv_configuration':Path(sys.prefix,'pyvenv.cfg').read_text(),'requirements_lock_sha256':sha(ROOT/'requirements-lock.txt'),'installed_freeze_matches_lock':norm(pins)==norm(actual),'numerical_source_sha256':source_hashes(),'numerical_sources_unchanged_from_tested_revision':all(hashlib.sha256(subprocess.check_output(['git','show',REVISION+':'+name],cwd=ROOT)).hexdigest()==digest for name,digest in source_hashes().items()),'dependencies':{k:importlib.metadata.version(k) for k in ['numpy','scipy','matplotlib','streamlit','pytest','PyYAML']}}
    write('environment.json',data);print(json.dumps(data,indent=2))

def reference():
    import copy,numpy as np
    from qualification_workflow import forward_export,qualify
    from electrochem.model import load_config,simulate,save_outputs,F
    from electrochem.verification import run_record,persist_run
    from electrochem.numerical import face_kinetics
    from electrochem.alpha import run_simulation
    c=load_config(ROOT/'examples/mvp03_alpha.yaml');r=forward_export(c,OUT/'end_to_end')
    raw=np.genfromtxt(OUT/'end_to_end/cv.csv',delimiter=',',names=True)
    balance=float(np.max(abs(r['total_inventory_mol']+r['chemical_loss_inventory_mol']-r['total_inventory_mol'][0]))/r['total_inventory_mol'][0])
    check={'configuration':c,'all_exported_trace_columns_match_actual_solver':all(np.array_equal(raw[k],r[k]) for k in raw.dtype.names),'mass_balance_independent_readback':balance,'surface_O_nonnegative':bool(np.min(r['surface_oxidized_mol_m3'])>=0),'surface_R_nonnegative':bool(np.min(r['surface_reduced_mol_m3'])>=0),'maximum_residuals':{k:float(np.max(abs(r[k][1:]))) for k in ['bv_residual_scaled','face_residual_scaled','linear_residual_scaled','iR_residual_V','mass_balance_scaled','redox_charge_residual_scaled']}}
    np.savez_compressed(OUT/'end_to_end/actual_result.npz',**{k:np.asarray(v) for k,v in r.items()});write('end_to_end_check.json',check)
    if not check['all_exported_trace_columns_match_actual_solver'] or balance>1e-6:raise RuntimeError('End-to-end export/conservation check failed')
    result=qualify(c,OUT/'reference_qualification');print(json.dumps(result,indent=2),flush=True)
    # Small additional actually executed probes; these are not substitutes for tests.
    face=[]
    for A,B,eta in [(2.,.1,-.2),(.1,2.,.2)]:
        hO,hR,k,eps,alpha,beta=.7,1.2,.2,.8,.4,38.
        flux,ca,cb,res=face_kinetics(A,B,hO,hR,k,eps,alpha,beta,eta)
        ka=k*np.exp(-alpha*beta*eta);kb=k*np.exp((1-alpha)*beta*eta)
        independent=np.linalg.solve([[eps,0,hO],[0,eps,-hR],[-ka,kb,1.]],[A,B,0.])
        face.append({'eta_V':eta,'computed':[ca,cb,flux],'independent_linear_solution':independent.tolist(),'maximum_absolute_difference':float(np.max(abs(independent-[ca,cb,flux]))),'scaled_BV_residual':res})
    write('independent_face_flux.json',face)
    q=copy.deepcopy(c);q['numerics'].update(grid_points=40,time_step_s=.1);q['cell']['uncompensated_resistance_ohm']=500.;q['electrolyte']['background'].update(cathodic_onset_V=0.,cathodic_scale_A_m2=.1);q['electrode']['double_layer_capacitance_F_m2']=.2
    record,data=run_record(q,'nonzero_iR_capacitance');persist_run(OUT/'probes/nonzero_iR_capacitance',record,data)
    q=load_config(ROOT/'examples/nmpi_mvp02.yaml');q['numerics'].update(grid_points=40,time_step_s=.2,electrode_boundary='linear_face');q['redox'].update(initial_state='mixed',initial_reduced_fraction=.3);q['electrolyte']['chemical_loss_rate_s']=.3
    record,data=run_record(q,'coupled_EC');persist_run(OUT/'probes/coupled_EC',record,data)
    legacy=load_config(ROOT/'examples/conventional.yaml');legacy['numerics'].update(grid_points=40,time_step_s=.1);data=simulate(legacy);save_outputs(data,OUT/'probes/legacy_export',legacy)
    meta=json.loads((OUT/'probes/legacy_export/manifest.json').read_text())
    import inspect
    q=copy.deepcopy(c);q['numerics'].update(grid_points=40,time_step_s=.1)
    rejected=False
    try:run_simulation(q,diagnostics=False)
    except TypeError:rejected=True
    write('source_inspection_probes.json',{'legacy_actual_solver':legacy.get('transport',{}).get('mode','legacy'),'legacy_export_numerical_method_label':meta.get('numerical_method'),'stable_face_label_applied_to_legacy_solver':meta.get('numerical_method')=='stable_face_Schur_v03' and legacy.get('transport',{}).get('mode','legacy')=='legacy','diagnostics_switch_removed_from_signature':'diagnostics' not in inspect.signature(run_simulation).parameters,'diagnostics_false_rejected_explicitly':rejected,'interpretation':'Corrected release: route-specific method metadata; mandatory diagnostic output and no unsupported disabling switch.'})
    if result['status']!='VERIFIED':raise RuntimeError('Reference qualification did not pass; see actual report')

def literature():
    from scripts import qualify_borah_benchmarks as bench,refine_borah_spatial as refine
    (OUT/'CV_COMPARISON_PLOTS').mkdir(parents=True,exist_ok=True)
    bench.OUT=OUT;sys.argv=['qualify_borah_benchmarks.py'];bench.main()
    refine.OUT=OUT;sys.argv=['refine_borah_spatial.py'];refine.main()
    comparisons=[json.loads(p.read_text()) for p in sorted((OUT/'literature_runs').glob('*/comparison.json'))]
    write('final_literature_comparisons.json',comparisons)
    print('Fresh literature jobs saved:',len(comparisons),flush=True)

def check():
    from scripts import check_alpha_evidence as audit,plot_alpha_profiles as plots
    audit.OUT=OUT;code=audit.main()
    plots.OUT=OUT;plots.main()
    if code:raise RuntimeError('Saved-array audit did not pass')

def main():
    global OUT,REVISION
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('phase',choices=['inventory','reference','literature','check']);parser.add_argument('--output-dir',default='reports/mvp03_alpha/independent_review');parser.add_argument('--revision',default=REVISION);args=parser.parse_args();OUT=ROOT/args.output_dir;REVISION=args.revision;OUT.mkdir(parents=True,exist_ok=True)
    start=datetime.datetime.now(datetime.timezone.utc).isoformat();entry={'phase':args.phase,'start_UTC':start,'command':[sys.executable,*sys.argv],'tested_source_revision':REVISION}
    try:globals()[args.phase]();entry['status']='COMPLETED'
    except Exception as exc:entry.update(status='FAILED',exception=repr(exc));raise
    finally:entry['end_UTC']=datetime.datetime.now(datetime.timezone.utc).isoformat();write(args.phase+'_execution.json',entry)
if __name__=='__main__':main()
