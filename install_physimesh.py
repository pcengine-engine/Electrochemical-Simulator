#!/usr/bin/env python3
"""Install project-local dependencies and launch PHYSIMESH; desktop Python 3.12.

Run from the extracted distribution; no administrator privileges required.
"""
import argparse,os,subprocess,sys,venv
from pathlib import Path


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true',help='Check installer prerequisites without installing or launching')
    parser.add_argument('--install-only',action='store_true')
    parser.add_argument('--no-browser',action='store_true')
    parser.add_argument('--port',type=int,default=8501)
    args=parser.parse_args(argv)
    root=Path(__file__).resolve().parent
    if sys.version_info[:2]!=(3,12):
        print('Please install Python 3.12 from https://www.python.org/downloads/ and run this installer again.',file=sys.stderr);return 2
    if not (root/'app.py').is_file() or not (root/'requirements-lock.txt').is_file():
        print('Extract the complete PHYSIMESH installer ZIP before running this file.',file=sys.stderr);return 2
    if not 1024<=args.port<=65535:print('Choose a port from 1024 to 65535.',file=sys.stderr);return 2
    print('PHYSIMESH MVP 0.3 Alpha | Python',sys.version.split()[0],'|',root)
    if args.check:
        print('Prerequisites OK. Installation needs internet access for Python packages. iPadOS cannot run this desktop installer.');return 0
    envdir=root/'.venv'
    if not envdir.exists():venv.EnvBuilder(with_pip=True).create(envdir)
    python=envdir/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
    if not python.is_file():print('Existing .venv is incomplete or belongs to another operating system. Rename it and retry.',file=sys.stderr);return 2
    environment=os.environ.copy();environment['PIP_DISABLE_PIP_VERSION_CHECK']='1';environment['PIP_NO_CACHE_DIR']='1'
    environment['MPLCONFIGDIR']=str(root/'.runtime'/'matplotlib')
    Path(environment['MPLCONFIGDIR']).mkdir(parents=True,exist_ok=True)
    try:
        subprocess.run([str(python),'-m','pip','install','-r',str(root/'requirements-lock.txt')],cwd=root,env=environment,check=True)
        subprocess.run([str(python),'-m','pip','check'],cwd=root,env=environment,check=True)
        if args.install_only:print('Installation complete. Run this installer again to launch.');return 0
        print(f'Open http://localhost:{args.port} in your browser. Keep this terminal open; press Ctrl+C to stop.')
        return subprocess.call([str(python),'-m','streamlit','run',str(root/'app.py'),'--server.port',str(args.port),'--server.address','127.0.0.1','--server.headless','true' if args.no_browser else 'false','--browser.gatherUsageStats','false'],cwd=root,env=environment)
    except subprocess.CalledProcessError as exc:
        print('Installation failed. Check internet access and the error above; existing simulation files were preserved.',file=sys.stderr);return exc.returncode
    except KeyboardInterrupt:return 0


if __name__=='__main__':raise SystemExit(main())
