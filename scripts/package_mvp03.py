"""Build portable source/evidence archive; excludes environments and duplicate CLI raw runs."""
from pathlib import Path
import zipfile,hashlib,json
ROOT=Path(__file__).resolve().parents[1]
def main():
    output=ROOT.parent/'PHYSIMESH_MVP03_Alpha.zip'
    excluded={'.git','.venv','.browsers','.runtime','__pycache__','.pytest_cache','node_modules'}
    manifest={}
    with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in sorted(ROOT.rglob('*')):
            rel=p.relative_to(ROOT)
            if not p.is_file() or any(x in excluded for x in rel.parts):continue
            if rel.parts[0] in {'results','plots','reports'} and (len(rel.parts)<2 or rel.parts[1]!='mvp03'):continue
            if rel.as_posix().startswith('reports/mvp03/cli_optimisation/optimisation/tested_runs/'):continue
            if p.suffix in {'.zip','.pyc'} or p.name.startswith('.env'):continue
            if p.stat().st_size>50_000_000:continue
            data=p.read_bytes(); manifest[str(rel)]=hashlib.sha256(data).hexdigest();z.writestr('PHYSIMESH_MVP03_Alpha/'+str(rel),data)
        z.writestr('PHYSIMESH_MVP03_Alpha/ARCHIVE_MANIFEST.json',json.dumps({'sha256':manifest,'omissions':'Python environments, Git metadata, historical reports/results/plots, embedded original ZIP archives, duplicate CLI optimisation raw runs; main Alpha raw evidence retained.'},indent=2))
    with zipfile.ZipFile(output) as z:
        assert z.testzip() is None
        names=set(z.namelist())
        for required in ['app.py','verify.py','requirements.txt','install_physimesh.py','reports/mvp03/acceptance_results.json','reports/mvp03/verified_reference/verification_report.json']:
            assert 'PHYSIMESH_MVP03_Alpha/'+required in names,required
    digest=hashlib.sha256(output.read_bytes()).hexdigest();output.with_suffix('.zip.sha256').write_text(digest+'  '+output.name+'\n')
    print(json.dumps({'archive':str(output),'bytes':output.stat().st_size,'entries':len(manifest),'sha256':digest,'zip_integrity':'PASSED'},indent=2))
if __name__=='__main__':main()
