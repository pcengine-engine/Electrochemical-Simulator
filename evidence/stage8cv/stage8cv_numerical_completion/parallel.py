from electrochem.uncertainty_campaigns import *
from concurrent.futures import ProcessPoolExecutor
import sys,time

def work(item):
 k,f,l=item; return k,evaluate(f,l)
if __name__=='__main__':
 q=reference_request().to_json(); digest=sha(q); import electrochem.uncertainty_campaigns as m
 root=Path(m.__file__).parent
 revision=sha(canonical([(str(p.relative_to(root)),hashlib.sha256(p.read_bytes()).hexdigest()) for p in sorted(root.rglob('*.py'))]))
 d=design('sobol'); keys=[sha(canonical([digest,revision,f,l])) for f,l in d]
 with sqlite3.connect(sys.argv[1]) as db:
  existing={k for k,r,h in db.execute('select key,raw,digest from campaign_runs') if sha(r)==h}
  todo=[(k,f,l) for k,(f,l) in zip(keys,d) if k not in existing][:int(sys.argv[2])]
  print('existing',sum(k in existing for k in keys),'todo',len(todo),flush=True)
  with ProcessPoolExecutor(max_workers=4) as pool:
   for i,(k,o) in enumerate(pool.map(work,todo),1):
    assert o['physics']['passed']; r=canonical(o); db.execute('insert into campaign_runs values (?,?,?)',(k,r,sha(r)));db.commit()
    if i%16==0: print(i,flush=True)
 print(batch(sys.argv[1],q,digest,kind='sobol',consent=True,limit=1),flush=True)
