"""Executable equation registry for the Alpha numerical method."""
import hashlib,inspect
from pathlib import Path
import yaml
from . import model,multiphase,numerical,constitutive,convergence,peaks


def equation_registry():
    root=Path(__file__).resolve().parents[1]
    entries=[
        ('FV01','dy_s/dt=D_s*d2y_s/dx2+G_s*y_s-delta_sR*k_loss*y_R',multiphase.transport_operator,'y: mol/m3 mixture; D: m2/s; G,k: 1/s','constant epsilon and effective D; finite planar layer','linear_residual_scaled','A03,A04,A09'),
        ('FACE01','yO_face=AO-(hO+dx/(2DO))*r; yR_face=BR+(hR+dx/(2DR))*r',numerical.face_kinetics,'face amount: mol/m3 mixture; h: s/m; r: mol/m2/s','linear half-cell Fick reconstruction','face_residual_scaled','A05'),
        ('BV01','r=(ka*AO-kb*BR)/(1+ka*hO+kb*hR); ka=k0*exp(-alpha*nF*eta/RT)/epsilon',numerical.face_kinetics,'k0: m/s; eta: V; concentrations: mol/m3 phase','one effective electron-transfer step; exponential normalization without clipping','bv_residual_scaled','A05,A06,A07,A10,A11'),
        ('IR01','Eint=Eapp-Ru*(IF+Ibg+IC); IF=-nFAr',multiphase.simulate_phases,'V, ohm, A; cathodic IF negative','lumped solution resistance, one contacting environment','iR_residual_V','A08'),
        ('CAP01','IC=A*Cdl*(Eint_new-Eint_old)/dt',multiphase.simulate_phases,'Cdl: F/m2; I: A','constant optional lumped capacitance','capacitive_charge_C','A08,A09'),
        ('EX01','w_s=epsilon*K_s; k_ab=lambda*w_b/(w_a+w_b); G_s*w_s=0',multiphase.exchange_generator,'lambda,G: 1/s; K,epsilon dimensionless','fixed environment fractions/partition, local detailed balance','mass_balance_scaled','A09'),
        ('INIT01','yO=(1-fR)*C*epsilon*KO/sum(epsilon*KO); yR=fR*C*epsilon*KR/sum(epsilon*KR)',model.initial_reduced_fraction,'C,y: mol/m3; fraction dimensionless','named oxidized/reduced/mixed or compatible legacy fraction','initial total/reduced inventory','A02'),
        ('MASS01','N_O+N_R+N_product=N_initial; deltaN_R+N_product=sum(r*A*dt)',multiphase.simulate_phases,'inventory: mol; current charge: C','no flux at outer boundary; separate whole-cell inventory','mass_balance_scaled,redox_charge_residual_scaled','A09'),
        ('NE01','kappa_eff=F^2/(RT)*sum(z_i^2*D_i*c_i)*H*epsilon/tau',constitutive.conductivity_from_ions,'S/m; ci mol/m3; Di m2/s','independent-ion estimate or supplied measured conductivity','effective conductivity and Ru input','A08,A18'),
        ('PART01','K=(gamma_ref/gamma_target)*exp(-(DG0+zF*dPhi)/(RT))',constitutive.transfer_partition_coefficient,'DG0 J/mol; dPhi V','compatible standard states; fixed phase potentials, not Poisson solution','equilibrium electrochemical potential difference','A09'),
        ('PEAK01','interior local quadratic in time; flat extrema retain intervals',peaks.extract_peaks,'potential V; current A; time s','no baseline subtraction or statistical uncertainty','sampling_resolution_V,peak status','A16'),
        ('GCI01','p=log(abs(d32/d21))/log(r); Qext=Qfine+(Qfine-Qmed)/(r^p-1); GCI=1.25*abs(Qfine-Qmed)/(abs(Qfine)*(r^p-1))',convergence.richardson,'QOI-dependent units; relative GCI dimensionless','monotonic asymptotic regime; four levels by default, stable consecutive orders','observed orders; INCONCLUSIVE on invalid assumptions','A12,A13,A20')]
    rows=[]
    for key,equation,fn,units,assumptions,residual,acceptance in entries:
        path=Path(inspect.getsourcefile(fn));rows.append({'id':key,'equation':equation,'implementation':str(path.relative_to(root))+':'+str(inspect.getsourcelines(fn)[1]),'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'units':units,'assumptions':assumptions,'residual':residual,'acceptance_ids':acceptance.split(',')})
    return {'version':'0.3.0-alpha','sign_convention':'r>0 reduction; J_O(0)=-r, J_R(0)=r; cathodic current negative','status':'Registry is a specification, not itself evidence of passed acceptance','equations':rows}


def save_registry(path):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);path.write_text(yaml.safe_dump(equation_registry(),sort_keys=False))
