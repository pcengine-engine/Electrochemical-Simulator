"""Build the source-and-installer ZIP without virtual environments or caches."""
import hashlib,json,subprocess
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED


def main():
    root=Path(__file__).resolve().parents[1];target=root.parent/'PHYSIMESH_MVP02_Installer.zip'
    excluded={'.git','.venv','.browsers','.runtime','__pycache__','.pytest_cache'}
    files=[p for p in sorted(root.rglob('*')) if p.is_file() and not excluded.intersection(p.relative_to(root).parts)]
    metadata={'version':'0.2.0','branch':subprocess.check_output(['git','branch','--show-current'],cwd=root,text=True).strip(),'commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip(),'files_sha256':{str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files},'installer':'Python 3.12 desktop; not native/signed, not offline, not an iPadOS installer'}
    with ZipFile(target,'w',ZIP_DEFLATED) as z:
        for p in files:z.write(p,Path('PHYSIMESH_MVP02')/p.relative_to(root))
        z.writestr('PHYSIMESH_MVP02/BUILD_MANIFEST.json',json.dumps(metadata,indent=2))
    with ZipFile(target) as z:
        assert z.testzip() is None
        for name in ['install_physimesh.py','app.py','installers/Install_PHYSIMESH_Windows.cmd','installers/Install_PHYSIMESH_macOS.command','installers/install_physimesh_linux.sh','docs/PHYSIMESH_MVP02_Delivery_Report.pdf','examples/nmpi_mvp02.yaml','results/mvp02/test-results.txt']:
            assert 'PHYSIMESH_MVP02/'+name in z.namelist()
        assert '44 passed' in z.read('PHYSIMESH_MVP02/results/mvp02/test-results.txt').decode()
        assert not any('/.venv/' in n or '/.git/' in n for n in z.namelist())
    checksum=hashlib.sha256(target.read_bytes()).hexdigest()
    target.with_suffix('.sha256').write_text(checksum+'  '+target.name+'\n')
    print(f'{target}: {len(files)} files, {target.stat().st_size} bytes; integrity and required contents verified')

if __name__=='__main__':main()
