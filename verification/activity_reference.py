"""Verification only: direct monolithic FV with original activity coefficients."""
import numpy as np
from scipy.sparse import lil_matrix
from scipy.sparse.linalg import spsolve
from electrochem.general_cv import value,Basis
from electrochem.model import F,R

def reference(q,t,E):
 p=q.pairs[0]; sp={s.species_id:s for pair in q.pairs for s in sorted(pair.species,key=lambda s:pair.reaction.stoichiometry[s.species_id])}; ids=list(sp); ns=len(ids); nr=len(q.pairs); n=p.grid_points; dx=value(p.length,'m')/n; D=np.array([value(s.diffusivity,'m2/s') for s in sp.values()]); A=value(p.area,'m2'); T=value(p.temperature,'K'); gamma=np.array([value(q.activity_coefficients[i],'1') for i in ids]); cs=value(q.standard_concentration,'mol/m3',Basis.ENVIRONMENT); S=np.array([[pair.reaction.stoichiometry.get(i,0) for pair in q.pairs] for i in ids]); c=np.array([np.full(n,value(s.initial_concentration,'mol/m3',Basis.ENVIRONMENT)) for s in sp.values()]); surfaces=[c[:,0].copy()]; flux=[np.zeros(nr)]; inventories=[c.sum(axis=1)*A*dx]; minimum=c.min(); size=ns*n+ns+nr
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
   rx=pair.reaction; eta=rx.electrons*F/(R*T)*(E[step]-value(rx.potential,'V')); al=value(rx.transfer_coefficient,'1'); k=value(rx.rate_constant,'m/s'); row=ns*n+ns+j; M[row,row]=1
   for i in range(ns):
    # surface unknown is concentration; activity = gamma*c/cstd
    M[row,ns*n+i]=(-k*cs*(gamma[i]/cs)*np.exp(-al*eta) if S[i,j]==-1 else k*cs*(gamma[i]/cs)*np.exp((1-al)*eta) if S[i,j]==1 else 0)
  x=spsolve(M.tocsc(),rhs); c=x[:ns*n].reshape(ns,n); minimum=min(minimum,c.min()); surfaces.append(x[ns*n:ns*n+ns]); flux.append(x[-nr:]); inventories.append(c.sum(axis=1)*A*dx)
 r=np.array(flux); sf=np.array(surfaces); inv=np.array(inventories); electrons=np.array([a.reaction.electrons for a in q.pairs]); I=-F*A*r*electrons; ext=np.vstack([np.zeros(nr),np.cumsum(A*r[1:]*np.diff(t)[:,None],axis=0)]); charge=-F*ext*electrons
 assert minimum>=0 and sf.min()>=0
 return dict(surface_mol_m3=sf,surface_activities=sf*gamma/cs,reaction_flux_mol_m2_s=r,reaction_current_A=I,current_A=I.sum(axis=1),species_flux_mol_m2_s=r@S.T,inventory_mol=inv,reaction_extent_mol=ext,reaction_charge_C=charge,faradaic_charge_C=charge.sum(axis=1),ionic_charge_change_C=F*((inv-inv[0])@np.array([s.charge for s in sp.values()])))
