import sys,json
from pathlib import Path
import numpy as np
from scipy.sparse import lil_matrix
from scipy.sparse.linalg import spsolve
from test_stage5dv import make
from electrochem.extensions.network_cv import run_network
from electrochem.general_cv import value,Basis
from electrochem.model import F,R
out=Path('../runs')
def reference(q,o):
 p=q.pairs[0]; ids=o['species_ids']; sp={s.species_id:s for a in q.pairs for s in a.species}; S=o['stoichiometry']; ns=len(ids); nr=len(q.pairs); n=p.grid_points; dx=value(p.length,'m')/n; D=np.array([value(sp[i].diffusivity,'m2/s') for i in ids]); A=value(p.area,'m2'); T=value(p.temperature,'K'); c=np.array([np.full(n,value(sp[i].initial_concentration,'mol/m3',Basis.ENVIRONMENT)) for i in ids]); surfaces=[c[:,0].copy()]; flux=[np.zeros(nr)]; t=o['time_s']; E=o['potential_V']; size=ns*n+ns+nr
 for step,h in enumerate(np.diff(t),1):
  M=lil_matrix((size,size)); rhs=np.zeros(size); rhs[:ns*n]=c.ravel()
  for i,d in enumerate(D):
   a=d*h/dx**2; off=i*n
   for l in range(n):
    ix=off+l; M[ix,ix]=1+a*(int(l>0)+int(l<n-1))
    if l>0:M[ix,ix-1]=-a
    if l<n-1:M[ix,ix+1]=-a
   for j in range(nr):M[off,ns*n+ns+j]=-h/dx*S[i,j]; M[ns*n+i,ns*n+ns+j]=-dx/(2*d)*S[i,j]
   M[ns*n+i,ns*n+i]=1; M[ns*n+i,off]=-1
  for j,pair in enumerate(q.pairs):
   rx=pair.reaction; eta=rx.electrons*F/(R*T)*(E[step]-value(rx.potential,'V')); al=value(rx.transfer_coefficient,'1'); k=value(rx.rate_constant,'m/s'); u=np.log(k)-al*eta; v=np.log(k)+(1-al)*eta; m=max(0,u,v); row=ns*n+ns+j; M[row,row]=np.exp(-m)
   for i in range(ns):M[row,ns*n+i]=-np.exp(u-m) if S[i,j]==-1 else np.exp(v-m) if S[i,j]==1 else 0
  x=spsolve(M.tocsc(),rhs); c=x[:ns*n].reshape(ns,n); surfaces.append(x[ns*n:ns*n+ns]); flux.append(x[-nr:])
 r=np.array(flux); I=-F*A*r*np.array([a.reaction.electrons for a in q.pairs]); return dict(surface_mol_m3=np.array(surfaces),reaction_flux_mol_m2_s=r,reaction_current_A=I,current_A=I.sum(axis=1),species_flux_mol_m2_s=r@S.T)
if __name__=='__main__':
 name,n,dt=sys.argv[1:4]; n=int(n);dt=float(dt);q=make('fork',.01,n,dt,.0006); (out/(name+'.config.json')).write_text(q.to_json())
 try:o=run_network(q)
 except ValueError as e: print(type(e).__name__,str(e));sys.exit(2)
 np.savez_compressed(out/(name+'.npz'),**{k:o[k] for k in ('time_s','potential_V','current_A','reaction_current_A','surface_mol_m3','reaction_flux_mol_m2_s','species_flux_mol_m2_s')});print(name,'completed',flush=True)
 if len(sys.argv)>4:
  ref=reference(q,o); np.savez_compressed(out/(name+'_reference.npz'),**ref); print({k:float(np.max(abs(v-o[k]))) for k,v in ref.items()},flush=True)
