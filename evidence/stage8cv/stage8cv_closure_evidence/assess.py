import json,sqlite3,hashlib,numpy as np
from pathlib import Path
from electrochem.uncertainty_campaigns import design,canonical,sha,LEVELS,AXES
from electrochem.uncertainty_closure import paired_intervals,sample_intervals
from electrochem.uncertainty_qualification import sample
root=Path('/mnt/data/8cvclosure'); p=root/'stage8cv_numerical_completion'; db=sqlite3.connect(p/'extended.sqlite'); assert db.execute('pragma integrity_check').fetchone()[0]=='ok'
rows={}
for raw,digest in db.execute('select raw,digest from campaign_runs'):
 assert sha(raw)==digest; o=json.loads(raw); assert o['physics']['passed'] and sha(o['configuration_json'])==o['configuration_sha256']; l=o['level']; l=LEVELS[0] if len(l)==2 else l; rows[canonical([o['factors'],l])]=o['metrics']
def get(d):return np.array([rows[canonical([f,l])] for f,l in d])
y=get(design('sobol')); c=np.eye(6);c[1,2]=c[2,1]=.5; cy=get(design('correlated',256,correlation=c)); db2=sqlite3.connect(root/'stage8cv_campaign_progress/campaign.sqlite'); independent=[]
for i,r,h in db2.execute('select idx,raw,digest from samples order by idx'):
 assert sha(r)==h; o=json.loads(r); assert o['physics']['passed'];
 if i>=0: independent.append(o['metrics'])
assert len(independent)==128
out=dict(sobol=paired_intervals(y[:128],y[128:256],y[256:].reshape(6,128,3)),independent=sample_intervals(independent),correlated=sample_intervals(cy),realized_input_correlation=np.corrcoef(sample(256,82401,c).T).tolist())
s={}
for line in (p/'sensitivity.jsonl').read_text().splitlines():
 o=json.loads(line); assert o['physics']['passed'] and sha(o['configuration_json'])==o['configuration_sha256']; s[tuple(o['level']),o['j'],o['sign'],o['step']]=np.array(o['metrics'])
def jac(l,h):return np.array([np.log(s[l,j,1,h]/s[l,j,-1,h])/np.log((1+h)/(1-h)) for j in range(6)])
out['numerical']={}
for k,idx in AXES.items():
 a,b,c=[jac(LEVELS[i],.025) for i in idx]; out['numerical'][k]=dict(coarse=np.abs(a-b).tolist(),fine=np.abs(b-c).tolist(),nonincreasing=(np.abs(b-c)<=np.abs(a-b)+1e-12).tolist())
(root/'assessment.json').write_text(json.dumps(out,indent=2,allow_nan=False))
