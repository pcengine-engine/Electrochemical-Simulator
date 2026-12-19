import zipfile,json,os,sys,subprocess,collections,concurrent.futures,pathlib
base=pathlib.Path('/mnt/data/dvfinal4'); z=zipfile.ZipFile('/mnt/data/PHYSIMESH_stage7dv_closure_continued.zip'); m=json.load(open('/mnt/data/dvfinish3/manifest.json')); root=pathlib.Path('/mnt/data/dvclosure/source/PHYSIMESH_MVP03_SOURCE'); groups=collections.defaultdict(list)
for k in m['fresh_outstanding']:groups[k.split('::')[0]].append(k)
# prioritize contract tests; split expensive modules into smaller shards
jobs=[]
for f,ks in groups.items():
 n=30 if any(s in f for s in ['stage3','stage4','stage6','stage7','stage2']) else 3
 for i in range(0,len(ks),n):jobs.append(ks[i:i+n])
jobs.sort(key=lambda ks: (not any(s in ks[0] for s in ['stage3','stage4','stage6','stage7','stage2']),ks[0]))
env=dict(os.environ,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
def run(pair):
 i,ks=pair;p=base/f'{i:03}';p.with_suffix('.args').write_text(json.dumps(ks));
 with p.with_suffix('.log').open('w') as log:
  try:r=subprocess.run([sys.executable,'-m','pytest','-q',*ks,'--junitxml',str(p.with_suffix('.xml'))],cwd=root,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=110);code=r.returncode
  except subprocess.TimeoutExpired:code=124
 p.with_suffix('.exit').write_text(str(code))
with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:list(ex.map(run,enumerate(jobs)))
