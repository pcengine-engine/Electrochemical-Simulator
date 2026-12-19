import json,os,subprocess,sys,collections,concurrent.futures,pathlib,xml.etree.ElementTree as ET
base=pathlib.Path('/mnt/data/evfinal'); e=base/'evidence'; src=base/'parent/source/PHYSIMESH_MVP03_SOURCE'; p=json.load(open(e/'manifest.json')); groups=collections.defaultdict(list)
for n in p['outstanding_nodeids']: groups[n.split('::')[0]].append(n)
jobs=[]
for mod,ns in groups.items():
 for i in range(0,len(ns),2): jobs.append(ns[i:i+2])
env=dict(os.environ,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
def run(item):
 i,ns=item; stem=e/f'fourth_{i:03d}'; xml=stem.with_suffix('.xml'); log=stem.with_suffix('.log'); code=None
 with open(log,'w') as f:
  try: code=subprocess.run([sys.executable,'-m','pytest','-q','--disable-warnings','-p','no:cacheprovider',f'--junitxml={xml}',*ns],cwd=src,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=90).returncode
  except subprocess.TimeoutExpired: f.write('\nTIMEOUT\n')
 out={}
 if xml.exists() and code in (0,1):
  for c in ET.parse(xml).iter('testcase'):
   n=c.attrib['classname'].replace('.','/')+'.py::'+c.attrib['name'];
   if n in ns: out[n]='failed' if c.find('failure') is not None or c.find('error') is not None else 'skipped' if c.find('skipped') is not None else 'passed'
 return i,code,out
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
 for future in concurrent.futures.as_completed([pool.submit(run,x) for x in enumerate(jobs)]):
  i,code,out=future.result(); print(i,code,len(out),flush=True); p['outcomes'].update(out)
  p['outstanding_nodeids']=[n for n in p['outstanding_nodeids'] if n not in out]; p.update(collections.Counter(p['outcomes'].values()));p['outstanding']=len(p['outstanding_nodeids']);json.dump(p,open(e/'manifest.json','w'),indent=2)
