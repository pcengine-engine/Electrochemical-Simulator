from electrochem.uncertainty_campaigns import *
import argparse
p=argparse.ArgumentParser(); p.add_argument('database'); p.add_argument('kind',choices=['correlated','sobol']); p.add_argument('--n',type=int,default=128); p.add_argument('--batches',type=int,default=1); a=p.parse_args(); q=reference_request().to_json(); c=np.eye(6); c[1,2]=c[2,1]=.5
for _ in range(a.batches):
 out=batch(a.database,q,sha(q),kind=a.kind,n=a.n,consent=True,limit=16,**({'correlation':c} if a.kind=='correlated' else {})); print(json.dumps(out),flush=True)
 if out['completed']==out['target']: break
