"""Build and independently hash-check the complete source/evidence ZIP.

No result arrays are excluded. The original 902-file review manifest is checked
both before packaging and against actual archive members. The global manifest
covers every final file except itself (its self-exclusion is explicit).
"""
import argparse,hashlib,json,os,subprocess,tempfile,zipfile
from pathlib import Path,PurePosixPath
ROOT=Path(__file__).resolve().parents[1]
BASE='a5028e5002d386bedcc8a039a92312012f2302d5'
OLD='reports/mvp03_alpha/independent_review'
NEW='reports/mvp03_alpha/complete_verification'
MANIFEST='ARCHIVE_MANIFEST.json'
DEFAULT=ROOT.parent/'PHYSIMESH_MVP03_ALPHA_COMPLETE_VERIFICATION.zip'


def digest_file(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()


def valid_name(name):
    p=PurePosixPath(name)
    return bool(name) and not p.is_absolute() and '..' not in p.parts and '\\' not in name and not name.endswith('/')


def verify(path,require_release=True):
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        if len(names)!=len(set(names)):raise ValueError('Duplicate ZIP members')
        if not all(valid_name(n) for n in names):raise ValueError('Unsafe archive path')
        m=json.loads(z.read(MANIFEST));entries=m['files']
        expected={x['path'] for x in entries}
        if len(expected)!=len(entries) or set(names)!=(expected|{MANIFEST}):raise ValueError('Archive/manifest file set mismatch')
        if m['total_archive_files']!=len(names) or m['manifested_files']!=len(entries):raise ValueError('Manifest count mismatch')
        bypath={x['path']:x for x in entries}
        for x in entries:
            h=hashlib.sha256();size=0
            with z.open(x['path']) as f:
                for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk);size+=len(chunk)
            if h.hexdigest()!=x['sha256'] or size!=x['bytes']:raise ValueError('Hash/size mismatch: '+x['path'])
        if require_release:
            required=['repository.bundle','app.py','qualification_workflow.py','run.py','verify.py','requirements.txt','requirements-lock.txt','VERSION_STATUS.md','scripts/independent_verification_review.py','scripts/complete_verification_archive.py','tests/test_complete_verification_corrections.py','electrochem/model.py','electrochem/multiphase.py','electrochem/numerical.py','electrochem/verification.py','electrochem/optimisation.py','electrochem/registry.py','electrochem/peaks.py',NEW+'/full_junit.xml',NEW+'/independent_export_evidence_audit.json']
            if not set(required).issubset(expected):raise ValueError('Required source/evidence omitted')
            old=json.loads(z.read(OLD+'/result_manifest.json'))
            if len(old)!=902 or sum(x['path'].endswith('.npz') for x in old)!=250:raise ValueError('Original 902-file/250-NPZ review manifest changed')
            for row in old:
                got=bypath.get(row['path'])
                if got is None or got['sha256']!=row['sha256'] or got['bytes']!=row['bytes']:raise ValueError('Original review reference omitted or changed: '+row['path'])
            current=json.loads(z.read(NEW+'/result_manifest.json'))
            for row in current:
                got=bypath.get(row['path'])
                if got is None or got['sha256']!=row['sha256'] or got['bytes']!=row['bytes']:raise ValueError('Corrected review reference omitted or changed: '+row['path'])
            baseline=json.loads(z.read('BASELINE_SOURCE_MANIFEST.json'))
            for row in baseline['files']:
                got=bypath.get(row['archive_path'])
                if got is None or got['sha256']!=row['sha256']:raise ValueError('Baseline source omitted or changed')
        else:old=[];current=[];baseline={'files':[]}
        return {'status':'PASSED','archive_files':len(names),'manifested_files':len(entries),'self_excluded_files':[MANIFEST],'original_review_references_verified':len(old),'corrected_review_references_verified':len(current),'baseline_source_files_verified':len(baseline['files']),'npz_files':sum(n.endswith('.npz') for n in names),'all_file_SHA256_and_sizes_verified':True}


def source_path(name):
    return name.split('/')[0] not in {'.git','.venv','.browsers','.runtime','__pycache__','.pytest_cache','reports','results','plots','sample_results'}


def baseline_fixture(name):
    if name.startswith('reports/mvp03/baseline_cases/'):return True
    return name in {'reports/mvp03/baseline.json','reports/mvp03/regression_tests.txt','reports/mvp03/acceptance_results.json','reports/mvp03/equation_registry.yaml','reports/mvp03/verified_reference/verification_report.json','reports/mvp03/verified_reference/runs/space_N960/cv.csv','reports/mvp03/optimisation/optimisation_report.json','reports/mvp03/optimisation/determinism_check.json','reports/mvp03/optimisation_refusal/optimisation_report.json','reports/mvp03/nonlinear_tolerance_demo/study.json'}


def build(destination):
    destination=Path(destination);rows=[];used=set();baseline=[]
    old=json.loads((ROOT/OLD/'result_manifest.json').read_text())
    current=json.loads((ROOT/NEW/'result_manifest.json').read_text())
    for row in old+current:
        p=ROOT/row['path']
        if not p.is_file() or p.stat().st_size!=row['bytes'] or digest_file(p)!=row['sha256']:raise ValueError('Incomplete or stale evidence before packaging: '+row['path'])
    summary=json.loads((ROOT/NEW/'completion_summary.json').read_text())
    if not summary['release_gates_passed']:raise ValueError('Complete release gates have not passed')
    runtime=['app.py','qualification_workflow.py','run.py','verify.py','requirements.txt','requirements-lock.txt']+[str(p.relative_to(ROOT)) for p in sorted((ROOT/'electrochem').glob('*.py'))]
    for name in runtime:
        expected=hashlib.sha256(subprocess.check_output(['git','show',summary['tested_source_revision']+':'+name],cwd=ROOT)).hexdigest()
        if digest_file(ROOT/name)!=expected:raise ValueError('Runtime source changed after verification: '+name)
    def add_file(z,path,name,role):
        if name in used:raise ValueError('Duplicate archive name '+name)
        if not valid_name(name):raise ValueError('Invalid archive path '+name)
        used.add(name);h=hashlib.sha256();size=0
        info=zipfile.ZipInfo(name);info.external_attr=((os.stat(path).st_mode & 0xffff)<<16)
        info.compress_type=zipfile.ZIP_STORED if name.endswith(('.npz','.bundle')) else zipfile.ZIP_DEFLATED
        with Path(path).open('rb') as f,z.open(info,'w',force_zip64=True) as out:
            for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk);size+=len(chunk);out.write(chunk)
        rows.append({'path':name,'bytes':size,'sha256':h.hexdigest(),'role':role})
    def add_bytes(z,data,name,role):
        if name in used:raise ValueError('Duplicate archive name '+name)
        used.add(name);z.writestr(name,data,compress_type=zipfile.ZIP_DEFLATED)
        rows.append({'path':name,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'role':role})
    tracked=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')
    with zipfile.ZipFile(destination,'w',zipfile.ZIP_DEFLATED,compresslevel=6,allowZip64=True) as z:
        for name in sorted(n for n in tracked if n and source_path(n)):
            p=ROOT/name
            if p.is_file():add_file(z,p,name,'corrected_source_or_configuration')
        for folder,role in [(ROOT/'reports/mvp03','test_fixtures_and_preserved_numerical_history'),(ROOT/OLD,'original_a5028e5_review_evidence'),(ROOT/NEW,'corrected_source_verification_evidence')]:
            for p in sorted(folder.rglob('*')):
                if p.is_file():add_file(z,p,p.relative_to(ROOT).as_posix(),role)
        bundle=ROOT.parent/'PHYSIMESH_MVP03_REPOSITORY.bundle'
        if not bundle.is_file():raise ValueError('Create the complete delivery Git bundle before packaging')
        add_file(z,bundle,'repository.bundle','git_history_including_a5028e5_and_corrected_delivery')
        add_file(z,ROOT/'reports/mvp03_alpha/VERIFICATION_HANDOFF.md','reports/mvp03_alpha/VERIFICATION_HANDOFF.md','current_handoff')
        tree=subprocess.check_output(['git','ls-tree','-rz',BASE],cwd=ROOT).split(b'\0')
        proc=subprocess.Popen(['git','cat-file','--batch'],cwd=ROOT,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
        try:
            for entry in tree:
                if not entry:continue
                attrs,rawname=entry.split(b'\t',1);mode,kind,blob=attrs.decode().split();name=rawname.decode()
                if kind!='blob' or not (source_path(name) or baseline_fixture(name)):continue
                proc.stdin.write(blob.encode()+b'\n');proc.stdin.flush();header=proc.stdout.readline().decode().split();size=int(header[2]);data=proc.stdout.read(size);assert proc.stdout.read(1)==b'\n'
                archive_path='baseline/a5028e5/source/'+name
                add_bytes(z,data,archive_path,'unchanged_a5028e5_source_or_required_test_fixture')
                z.getinfo(archive_path).external_attr=int(mode,8)<<16
                baseline.append({'source_path':name,'archive_path':archive_path,'git_blob_sha1':blob,'git_mode':mode,'sha256':hashlib.sha256(data).hexdigest(),'bytes':size})
        finally:proc.stdin.close();proc.stdout.close();proc.wait()
        previous=subprocess.check_output(['git','show','2222513341426b8589e19f168045a29de574cc78:reports/mvp03_alpha/VERIFICATION_HANDOFF.md'],cwd=ROOT)
        add_bytes(z,previous,'baseline/a5028e5/VERIFICATION_HANDOFF.md','original_review_handoff')
        add_bytes(z,json.dumps({'commit':BASE,'scope':'All tracked application/library/frontend/backend/test/script/configuration/documentation source plus required baseline test fixtures. Unrelated historical generated report/result trees are not source and are not duplicated here; the original complete 902-file review evidence is preserved at its original archive paths.','files':baseline},indent=2).encode(),'BASELINE_SOURCE_MANIFEST.json','baseline_source_provenance')
        manifest={'schema_version':1,'baseline_commit':BASE,'corrected_runtime_commit':summary['tested_source_revision'],'delivery_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'manifested_files':len(rows),'total_archive_files':len(rows)+1,'self_exclusion':{'path':MANIFEST,'reason':'A manifest cannot include its own content hash. The entire ZIP is separately SHA256 hashed.'},'files':rows}
        z.writestr(MANIFEST,json.dumps(manifest,indent=2),compress_type=zipfile.ZIP_DEFLATED)
    result=verify(destination);result.update(file=str(destination),bytes=destination.stat().st_size,archive_sha256=digest_file(destination))
    destination.chmod(0o644);destination.with_suffix('.zip.sha256').write_text(result['archive_sha256']+'  '+destination.name+'\n')
    destination.with_suffix('.verification.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))


def self_test():
    with tempfile.TemporaryDirectory(prefix='physimesh_manifest_test_') as d:
        path=Path(d)/'test.zip';data=b'actual payload\n';entry={'path':'a.txt','bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}
        def make(entries,payloads):
            with zipfile.ZipFile(path,'w') as z:
                for name,payload in payloads.items():z.writestr(name,payload)
                z.writestr(MANIFEST,json.dumps({'manifested_files':len(entries),'total_archive_files':len(entries)+1,'files':entries}))
        make([entry],{'a.txt':data});verify(path,False);passed=['valid archive']
        for label,entries,payloads in [('missing payload',[entry],{}),('unmanifested payload',[entry],{'a.txt':data,'extra.txt':b'x'}),('changed bytes',[entry],{'a.txt':b'wrong'}),('unsafe path',[{'path':'../a.txt','bytes':1,'sha256':hashlib.sha256(b'x').hexdigest()}],{'../a.txt':b'x'})]:
            make(entries,payloads)
            try:verify(path,False)
            except ValueError:passed.append(label)
            else:raise AssertionError('Verifier accepted '+label)
        print(json.dumps({'status':'PASSED','executed_checks':passed},indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('mode',choices=['build','verify','self-test']);p.add_argument('--archive',default=str(DEFAULT));a=p.parse_args()
    if a.mode=='build':build(a.archive)
    elif a.mode=='verify':print(json.dumps(verify(a.archive),indent=2))
    else:self_test()
