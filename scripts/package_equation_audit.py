"""Package reproducible audit source/evidence, excluding source-paper binaries."""
import hashlib,json,subprocess
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
ROOT=Path(__file__).resolve().parents[1]


def main():
    excluded={'.git','.venv','.browsers','.runtime','__pycache__','.pytest_cache'}
    files=[]
    for p in sorted(ROOT.rglob('*')):
        if not p.is_file() or excluded.intersection(p.relative_to(ROOT).parts):continue
        rel=p.relative_to(ROOT)
        if str(rel).startswith('results/peng_audit/sources/') and p.suffix.lower() in ('.docx','.pdf'):continue
        files.append(p)
    source_report=[]
    for p in (ROOT/'results/peng_audit').rglob('manifest.json'):
        meta=json.loads(p.read_text());drift=[]
        for rel,digest in meta.get('source_sha256',{}).items():
            current=ROOT/rel
            if current.is_file() and hashlib.sha256(current.read_bytes()).hexdigest()!=digest:drift.append(rel)
        core_drift=[s for s in drift if s.startswith('electrochem/')]
        if core_drift:raise ValueError(f'Numerical core drift after saved run: {p}: {core_drift}')
        source_report.append({'manifest':str(p.relative_to(ROOT)),'numerical_core_matches_delivery':True,'noncore_files_changed_after_run':drift,'note':'Earlier app.py hashes record the then-current UI. Later composition-display and loading-control fixes did not alter the CLI numerical core.'})
    consistency=ROOT/'results/peng_audit/source_consistency.json';consistency.write_text(json.dumps(source_report,indent=2))
    if consistency not in files:files.append(consistency)
    target=ROOT.parent/'PHYSIMESH_MVP02_Peng_Audit.zip'
    manifest={'branch':subprocess.check_output(['git','branch','--show-current'],cwd=ROOT,text=True).strip(),'commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'experimental_validation_passed':False,'source_paper_binary_redistributed':False,'files_sha256':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}}
    with ZipFile(target,'w',ZIP_DEFLATED) as z:
        for p in files:z.write(p,Path('PHYSIMESH_MVP02_Peng_Audit')/p.relative_to(ROOT))
        z.writestr('PHYSIMESH_MVP02_Peng_Audit/AUDIT_BUILD_MANIFEST.json',json.dumps(manifest,indent=2))
    with ZipFile(target) as z:
        assert z.testzip() is None
        assert not any(n.endswith('.docx') for n in z.namelist())
        for name in ['docs/PHYSIMESH_Peng_Verification_Validation_Audit.pdf','docs/PHYSIMESH_Peng_Equation_Table.pdf','results/peng_audit/test-results.txt','results/peng_audit/convergence.csv','results/peng_audit/peak_comparison.csv','results/peng_audit/equation_traceability.csv']:
            assert 'PHYSIMESH_MVP02_Peng_Audit/'+name in z.namelist()
        assert '51 passed' in z.read('PHYSIMESH_MVP02_Peng_Audit/results/peng_audit/test-results.txt').decode()
    target.with_suffix('.sha256').write_text(hashlib.sha256(target.read_bytes()).hexdigest()+'  '+target.name+'\n')
    print(f'{target}: {len(files)} files, {target.stat().st_size} bytes; archive integrity and source consistency verified')

if __name__=='__main__':main()
