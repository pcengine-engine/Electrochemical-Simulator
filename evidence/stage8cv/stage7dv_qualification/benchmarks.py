import json, numpy as np
from electrochem.numerical import face_kinetics
from electrochem.model import diffusion_matrix
from electrochem.general_cv import run_general_cv
from test_stage5a import req,p
F=96485.33212; R=8.314462618; T=298.15; beta=F/(R*T)
results={}
def record(name,observed,expected,limit):
    error=abs(observed-expected)/abs(expected) if expected else abs(observed)
    results[name]=dict(observed=float(observed),expected=float(expected),error=float(error),limit=limit,passed=bool(error<=limit))
# Nernst equilibrium for unequal concentrations, and sign on either side.
for ratio in (.1,1,10):
    eta=np.log(ratio)/beta
    f,*_=face_kinetics(ratio,1,100,200,.01,1,.37,beta,eta)
    record(f'equilibrium_{ratio}',f,0,1e-12)
    for sign in (-1,1):
        flux,*_=face_kinetics(ratio,1,100,200,.01,1,.37,beta,eta+sign*.01)
        record(f'equilibrium_sign_{ratio}_{sign}',np.sign(flux),-sign,0)
# Neumann cosine eigenmode: exact continuum decay, cell-centered initial condition.
D=1e-9; L=1e-4; duration=1.; dt=.002
for n in (40,80,160):
    x=(np.arange(n)+.5)*L/n; mode=np.cos(np.pi*x/L); c=1+.2*mode
    lu=diffusion_matrix(D,L/n,dt,n)
    for _ in range(round(duration/dt)): c=lu.solve(c)
    record(f'diffusion_mode_{n}',np.dot(c-1,mode)/np.dot(mode,mode),.2*np.exp(-D*(np.pi/L)**2*duration),.002)
    record(f'diffusion_mass_{n}',c.mean(),1,1e-10)
# Kinetic asymptotes at fixed base concentrations and response coefficients.
A,B,hO,hR,eta=2.,.5,100.,200.,-.03
ka=np.exp(-.37*beta*eta); kb=np.exp(.63*beta*eta)
for k in (1e-12,1e6):
    flux,*_=face_kinetics(A,B,hO,hR,k,1,.37,beta,eta)
    expected=k*(ka*A-kb*B) if k<1 else (ka*A-kb*B)/(ka*hO+kb*hR)
    record(f'kinetic_limit_{k}',flux,expected,1e-6)
# Reversible planar CV: Randles-Sevcik and peak separation (equal D, semi-infinite approximation).
q=req(600,.005); q.reaction.rate_constant=p('k',1.,'m/s'); o=run_general_cv(q)
i=o['current_A']; E=o['potential_V']; mid=np.argmin(E); cath=np.argmin(i[:mid+1]); anod=mid+np.argmax(i[mid:]); expected=.4463*F*(np.pi*1.5e-3**2)*np.sqrt(F*.1*1e-9/(R*T))
record('reversible_cathodic_peak_A',-i[cath],expected,.03)
record('reversible_peak_separation_V',E[anod]-E[cath],2.218*R*T/F,.05)
# Surface Nernst ratio near peaks, finite fast kinetics.
for j in (cath,anod):
    a,b=o['surface_mol_m3'][j]; record(f'reversible_surface_ratio_{j}',a/b,np.exp(beta*E[j]),.01)
print(json.dumps(results,indent=2)); assert all(x['passed'] for x in results.values())
