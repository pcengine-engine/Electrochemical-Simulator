import json,glob
from decimal import Decimal,localcontext
from pathlib import Path
from electrochem.extensions.network_cv import NetworkRequest
from electrochem.general_cv import value,Basis
from electrochem.extensions.startup_readiness import diagnose_startup
for f in glob.glob('../fresh/k*.json'):
 d=json.load(open(f)); q=NetworkRequest.from_json(json.dumps(d['axes']['mesh']['runs'][0]['config'])); diag=diagnose_startup(q); rows=[]
 with localcontext() as ctx:
  ctx.prec=60; D=lambda x:Decimal(str(x))
  for pair,row in zip(q.pairs,diag['reactions']):
   r=pair.reaction; a,b=sorted(pair.species,key=lambda s:r.stoichiometry[s.species_id]); n=D(r.electrons); eta=n*D('96485.33212')*(D(value(pair.start,'V'))-D(value(r.potential,'V')))/(D('8.314462618')*D(value(pair.temperature,'K'))); al=D(value(r.transfer_coefficient,'1')); k=D(value(r.rate_constant,'m/s')); flux=k*(D(value(a.initial_concentration,'mol/m3',Basis.ENVIRONMENT))*(-al*eta).exp()-D(value(b.initial_concentration,'mol/m3',Basis.ENVIRONMENT))*((1-al)*eta).exp()); I=-n*D('96485.33212')*D(value(pair.area,'m2'))*flux; passed=all(abs(float(v)-w)<=1e-12*abs(float(v))+1e-30 for v,w in [(flux,row['startup_flux_mol_m2_s']),(I,row['startup_current_A'])]); rows.append({'flux':float(flux),'current':float(I),'passed':passed})
 d['analytical']=rows; d['passed']=d['passed'] and all(r['passed'] for r in rows); Path(f).write_text(json.dumps(d,indent=2)); print(f,d['passed'],sum(r['current'] for r in rows))
