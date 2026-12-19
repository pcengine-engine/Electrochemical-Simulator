import json,pathlib,subprocess,os,concurrent.futures,collections
root=pathlib.Path('/mnt/data/7cvfinal'); out=root/'closure_final'; out.mkdir(exist_ok=True); p=json.load(open(root/'final_shards/manifest.json')); groups=collections.defaultdict(list)
for x in p['unaccounted']: groups[x.split('::')[0]].append(x)
def run(item):
 i,ids=item; cmd=['python','-m','pytest','-q',f'--junitxml={out}/{i}.xml',*ids]; (out/f'{i}.args.json').write_text(json.dumps(cmd)); env=dict(os.environ,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1');
 with open(out/f'{i}.log','w') as f:
  try: rc=subprocess.run(cmd,cwd=root/'source/PHYSIMESH_MVP03_SOURCE',stdout=f,stderr=subprocess.STDOUT,env=env,timeout=35).returncode
  except subprocess.TimeoutExpired: rc=124
 (out/f'{i}.exit').write_text(str(rc)); print(i,rc,flush=True)
items=[]
for ids in groups.values():
 for j in range(0,len(ids),10): items.append(ids[j:j+10])
with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex: list(ex.map(run,enumerate(items)))
