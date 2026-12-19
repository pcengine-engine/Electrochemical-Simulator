import subprocess,sys
from pathlib import Path


def test_installer_prerequisites():
    root=Path(__file__).resolve().parents[1]
    done=subprocess.run([sys.executable,str(root/'install_physimesh.py'),'--check'],cwd=root,capture_output=True,text=True)
    assert done.returncode==0
    assert 'Prerequisites OK' in done.stdout
    bad=subprocess.run([sys.executable,str(root/'install_physimesh.py'),'--port','12'],cwd=root,capture_output=True,text=True)
    assert bad.returncode==2
