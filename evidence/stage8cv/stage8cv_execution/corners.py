import itertools,json,sys
from concurrent.futures import ProcessPoolExecutor
from electrochem.nonlinear_uncertainty import run
from pathlib import Path
if __name__=='__main__':
 p=Path(sys.argv[1]); done={tuple(json.loads(x)['factors']) for x in p.read_text().splitlines()} if p.exists() else set()
 todo=[x for x in itertools.product((.95,1.05),repeat=6) if x not in done]
 with p.open('a') as f, ProcessPoolExecutor(max_workers=4) as pool:
  for r in pool.map(run,[list(x) for x in todo]):
   assert r['physics']['passed']; f.write(json.dumps(r,allow_nan=False)+'\n'); f.flush()
