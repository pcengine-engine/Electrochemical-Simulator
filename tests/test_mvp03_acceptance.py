"""Stable handoff acceptance IDs. Results must be collected from executed JUnit."""
import copy,json
from pathlib import Path
import numpy as np
import pytest
from scipy.sparse import eye
from scipy.sparse.linalg import splu
from electrochem.model import load_config,simulate,validate,initial_reduced_fraction,F,R,area_m2
from electrochem.multiphase import transport_operator
from electrochem.numerical import face_kinetics,check_positivity
from electrochem.peaks import extract_peaks
from electrochem.convergence import richardson
from electrochem.verification import FrozenPhysics,VerificationRunner,VerificationPolicy,physical_hash,source_hashes,canonical
from electrochem.optimisation import choose_candidate,MeshOptimizer
from electrochem.alpha import run_simulation
ROOT=Path(__file__).resolve().parents[1]

_OBSERVATIONS={}

def observe(key,**values):
    _OBSERVATIONS.setdefault(key,[]).append(values)

@pytest.fixture(autouse=True)
def save_actual_observations(request):
    import re
    match=re.search(r'A[0-9]{2}',request.node.name)
    if not match:
        yield;return
    key=match.group();_OBSERVATIONS[key]=[]
    yield
    folder=ROOT/'reports/mvp03/acceptance_observations';folder.mkdir(parents=True,exist_ok=True)
    (folder/(key+'.json')).write_text(json.dumps({'acceptance_id':key,'test':request.node.name,'observations':_OBSERVATIONS[key],'source_sha256':source_hashes()},indent=2,allow_nan=False))


def case(n=40,dt=.1):
    c=load_config(ROOT/'examples/mvp03_alpha.yaml');c['numerics'].update(grid_points=n,time_step_s=dt);return c


def test_A01_baseline():
    report=json.loads((ROOT/'reports/mvp03/baseline.json').read_text())
    observe('A01',baseline_test_output=report['baseline_tests'],sample_case_count=len(report['cases']))
    assert '51 passed' in report['baseline_tests']
    assert report['base_commit'] and len(report['cases'])==3
    for name in report['cases']:assert (ROOT/'reports/mvp03/baseline_cases'/name/'cv.csv').is_file()


def test_A02_initial_states():
    for name,f in [('oxidized',0.),('reduced',1.),('mixed',.35)]:
        c=case();c['redox'].update(initial_state=name,initial_reduced_fraction=f);r=simulate(c)
        observe('A02',state=name,initial_reduced_fraction=float(r['reduced_inventory_mol'][0]/r['total_inventory_mol'][0]),initial_total_mol=float(r['total_inventory_mol'][0]))
        assert initial_reduced_fraction(c['redox'])==f
        assert r['reduced_inventory_mol'][0]/r['total_inventory_mol'][0]==pytest.approx(f)
        assert r['total_inventory_mol'][0]==pytest.approx(1.*area_m2(c['electrode'])*600e-6)


def test_A03_constant_diffusion():
    c=case();op=transport_operator(c,'oxidized',40,1/40)
    out=splu(eye(40,format='csc')-.5*op).solve(np.full(40,2.))
    observe('A03',maximum_constant_state_error=float(np.max(abs(out-2))))
    assert np.max(abs(out-2))<1e-12


def test_A04_analytic_refinement():
    c=case();c['transport']['environments'][0]['diffusion_oxidized_m2_s']=.1
    errors=[];dt=1e-5;end=.02
    for n in [20,40,80]:
        x=(np.arange(n)+.5)/n;y=1+.2*np.cos(np.pi*x);op=transport_operator(c,'oxidized',n,1/n);lu=splu(eye(n,format='csc')-dt*op)
        for _ in range(round(end/dt)):y=lu.solve(y)
        exact=1+.2*np.cos(np.pi*x)*np.exp(-.1*np.pi**2*end);errors.append(float(np.max(abs(y-exact))))
    observe('A04',grid_cells=[20,40,80],analytic_maximum_errors=errors,dt_s=dt,end_s=end)
    assert errors[2]<errors[1]<errors[0] and errors[2]<1e-6


def test_A05_face_flux_both_signs():
    for A,B,eta in [(2.,.1,-.2),(.1,2.,.2)]:
        hO,hR,k,eps,alpha,beta=.7,1.2,.2,.8,.4,38.
        flux,ca,cb,res=face_kinetics(A,B,hO,hR,k,eps,alpha,beta,eta)
        ka=k*np.exp(-alpha*beta*eta);kb=k*np.exp((1-alpha)*beta*eta)
        # Independent three-unknown linear face/kinetic system.
        matrix=np.array([[eps,0,hO],[0,eps,-hR],[-ka,kb,1.]])
        exact=np.linalg.solve(matrix,np.array([A,B,0.]))
        observe('A05',overpotential_V=eta,computed_face_flux=[ca,cb,flux],independent_linear_solution=exact.tolist(),scaled_BV_residual=res)
        assert np.allclose([ca,cb,flux],exact,rtol=1e-12,atol=1e-12)
        assert np.sign(flux)==(-1 if eta>0 else 1) and res<1e-12
    for reduced in [0.,1.]:
        c=case();c['redox'].pop('initial_state');c['redox']['initial_reduced_fraction']=reduced;r=simulate(c)
        current=r['faradaic_current_A'][1];dt=r['time_s'][1]
        delta=r['reduced_inventory_mol'][1]-r['reduced_inventory_mol'][0]
        assert delta==pytest.approx(-current*dt/F,abs=1e-20)


def test_A06_BV_equilibrium():
    beta=38.;eta=np.log(2.)/beta
    flux,ca,cb,res=face_kinetics(2.,1.,.5,.7,.001,1.,.5,beta,eta)
    observe('A06',net_equilibrium_flux_mol_m2_s=flux,face_ratio=ca/cb,scaled_residual=res)
    assert abs(flux)<1e-15 and ca/cb==pytest.approx(2.) and res<1e-12


def test_A07_kinetics_and_extremes():
    slow=face_kinetics(1.,0.,1.,1.,1e-10,1.,.5,40.,-.2)[0]
    fast=face_kinetics(1.,0.,1.,1.,1.,1.,.5,40.,-.2)[0]
    observe('A07',slow_flux=slow,fast_flux=fast)
    assert fast>slow*1e4
    with np.errstate(over='raise',invalid='raise'):
        for eta in [-1e6,1e6]:
            r,ca,cb,res=face_kinetics(1.,1.,1.,1.,.01,1.,.5,40.,eta)
            observe('A07',extreme_overpotential_V=eta,flux=r,face_O=ca,face_R=cb,scaled_residual=res)
            assert np.isfinite([r,ca,cb,res]).all() and min(ca,cb)>=0 and -1<=r<=1


def test_A08_coupled_iR_background_capacitance():
    c=case();c['cell']['uncompensated_resistance_ohm']=500.;c['electrolyte']['background'].update(cathodic_onset_V=0.,cathodic_scale_A_m2=.1);c['electrode']['double_layer_capacitance_F_m2']=.2
    r=simulate(c);res=r['interface_potential_V']-r['potential_V']+500*r['current_A']
    observe('A08',max_iR_residual_V=float(max(abs(res))),max_current_sum_error_A=float(np.max(abs(r['current_A']-r['faradaic_current_A']-r['background_current_A']-r['capacitive_current_A']))))
    assert max(abs(res))<1e-9
    assert np.allclose(r['current_A'],r['faradaic_current_A']+r['background_current_A']+r['capacitive_current_A'],atol=1e-18)


def test_A09_complete_conservation():
    c=load_config(ROOT/'examples/nmpi_mvp02.yaml');c['numerics'].update(grid_points=40,time_step_s=.2,electrode_boundary='linear_face');c['electrolyte']['chemical_loss_rate_s']=.3
    c['redox'].update(initial_state='mixed',initial_reduced_fraction=.3)
    r=simulate(c)
    observe('A09',max_mass_balance=float(r['mass_balance_scaled'].max()),max_charge_balance=float(r['redox_charge_residual_scaled'].max()),EC_product_inventory_mol=float(r['chemical_loss_inventory_mol'][-1]),roundoff_correction_count=int(r['roundoff_correction_count'].sum()))
    assert r['mass_balance_scaled'].max()<1e-6 and r['redox_charge_residual_scaled'].max()<1e-6
    assert r['chemical_loss_inventory_mol'][-1]>0 and r['phase_profiles'].min()>=0
    assert 'roundoff_correction_count' in r and r['linear_residual_scaled'].max()<1e-8


def test_A10_reversible_peak_separation():
    c=case(480,.005);r=simulate(c);q=extract_peaks(r);expected=2.218*R*c['electrolyte']['temperature_K']/F
    observe('A10',computed_separation_V=q['peak_separation_V'],reversible_theory_V=expected,peak_status=q['status'])
    assert q['status']=='RESOLVED' and abs(q['peak_separation_V']-expected)<.003


def test_A11_Randles_Sevcik_scaling():
    c=case(480,.005);r=simulate(c);q=extract_peaks(r);D=1e-9;v=.1
    exact=.4463*F*area_m2(c['electrode'])*np.sqrt(F*D*v/(R*298.15))
    # Initial oxidized state scans cathodically first.
    observe('A11',primary_peak_A=q['cathodic']['current_A'],Randles_Sevcik_A=exact,magnitude_ratio=abs(q['cathodic']['current_A'])/exact)
    assert abs(q['cathodic']['current_A'])/exact==pytest.approx(1,rel=.03)
    c['transport']['environments'][0].update(diffusion_oxidized_m2_s=4e-9,diffusion_reduced_m2_s=4e-9)
    high=extract_peaks(simulate(c));assert abs(high['cathodic']['current_A']/q['cathodic']['current_A'])==pytest.approx(2,rel=.03)
    c=case(480,.005);c['cv']['scan_rate_V_s']=.4;high=extract_peaks(simulate(c))
    assert abs(high['cathodic']['current_A']/q['cathodic']['current_A'])==pytest.approx(2,rel=.03)


def test_A12_spatial_and_guarded_GCI(tmp_path):
    h=np.array([1.,.5,.25,.125]);q=2+3*h*h;estimate=richardson(q,h)
    assert estimate['status']=='ASYMPTOTIC' and estimate['observed_order']==pytest.approx(2.) and estimate['extrapolated']==pytest.approx(2.)
    policy=VerificationPolicy(spatial_cells=(20,40,80,160),time_steps_s=(.2,.1,.05,.025),spatial_dt_s=.025)
    runner=VerificationRunner(case(),policy,tmp_path);labels=[]
    for n in policy.spatial_cells:
        label=f'N{n}';record,r=runner.evaluate(runner.physics.configuration(n=n,dt=.025),label);labels.append(label)
    study=runner._study(labels,[600/n for n in policy.spatial_cells],'spatial')
    observe('A12' if labels[0].startswith('N') else 'A13',study=study)
    assert study['status'] in ('VERIFIED','INCONCLUSIVE','CONDITIONAL')
    assert len({r['physical_config_sha256'] for r in runner.records.values()})==1
    for q in study['qois'].values():assert q['status'] in ('ASYMPTOTIC','INCONCLUSIVE')


def test_A13_independent_time(tmp_path):
    p=VerificationPolicy(spatial_cells=(20,40,80,160),time_steps_s=(.2,.1,.05,.025),spatial_dt_s=.025)
    runner=VerificationRunner(case(),p,tmp_path);labels=[]
    for dt in p.time_steps_s:
        label=f'dt{dt}';record,r=runner.evaluate(runner.physics.configuration(n=160,dt=dt),label);labels.append(label)
    assert len({x['configuration']['numerics']['grid_points'] for x in runner.records.values()})==1
    study=runner._study(labels,list(p.time_steps_s),'temporal')
    observe('A12' if labels[0].startswith('N') else 'A13',study=study)
    assert study['status'] in ('VERIFIED','INCONCLUSIVE','CONDITIONAL')


def test_A14_domain_spacing_fixed(tmp_path):
    runner=VerificationRunner(case(),output_dir=tmp_path);dx=[]
    for factor in [1.,1.5,2.]:
        c=runner.physics.configuration(n=int(80*factor),dt=.05,domain_um=600*factor);record,r=runner.evaluate(c,str(factor));dx.append(record['dx_m'])
    observe('A14',fixed_near_electrode_dx_m=dx,physical_hashes=[r['physical_config_sha256'] for r in runner.records.values()])
    assert np.allclose(dx,dx[0],rtol=0,atol=1e-18)
    assert len({r['physical_config_sha256'] for r in runner.records.values()})==1


@pytest.mark.skip(reason='A15 conditional: graded mesh deliberately not implemented; uniform Alpha only')
def test_A15_graded_mesh():pass


def test_A16_peak_resolution_and_nonuniform_sampling():
    t=np.array([0.,.7,1.2,1.6,2.,2.5,3.,3.5,4.,4.8,5.3,6.]);p=np.where(t<=3,t,6-t);i=np.where(t<=3,4-(t-1.4)**2,-(4-(t-4.8)**2))
    out=extract_peaks({'time_s':t,'potential_V':p,'current_A':i})
    assert out['status']=='RESOLVED' and out['anodic']['time_s']==pytest.approx(1.4) and out['cathodic']['time_s']==pytest.approx(4.8)
    t=np.arange(11.);p=np.r_[np.arange(6.),np.arange(4.,-1.,-1.)];i=np.array([0,2,2,2,1,0,-1,-3,-2,-1,0.])
    flat=extract_peaks({'time_s':t,'potential_V':p,'current_A':i})
    assert flat['anodic']['status']=='FLAT_EXTREMUM' and flat['anodic']['potential_interval_V']==[1.,3.]
    i=np.array([0,1,2,3,4,5,-1,-3,-2,-1,0.]);turn=extract_peaks({'time_s':t,'potential_V':p,'current_A':i})
    observe('A16',nonuniform_interpolation=out,flat_extremum=flat,turning_peak=turn)
    assert turn['anodic']['status']=='ENDPOINT' and turn['status']=='INCONCLUSIVE'


def test_A17_deterministic_selection_and_refusal(tmp_path):
    def row(work,n,passed):return {'accepted':passed,'deterministic_work_units':work,'configuration':{'numerics':{'grid_points':n,'time_step_s':.1}},'configuration_sha256':str(n)}
    rows=[row(100,10,False),row(300,30,True),row(200,20,True)]
    assert choose_candidate(rows)['deterministic_work_units']==200
    assert choose_candidate(list(reversed(rows)))['configuration_sha256']=='20'
    assert choose_candidate([row(100,10,False)]) is None
    p=VerificationPolicy(certificate_path=str(tmp_path/'missing.json'))
    out=MeshOptimizer(case(),p,tmp_path/'optimizer').optimise([{'grid_points':20,'time_step_s':.1}])
    observe('A17',deterministic_selected_work=choose_candidate(rows)['deterministic_work_units'],missing_certificate_refusal=out['status'])
    assert out['selection'] is None and out['status']=='INCONCLUSIVE'


def test_A18_immutable_reproducibility():
    c=case();frozen=FrozenPhysics.capture(c);r1=simulate(c);r2=simulate(copy.deepcopy(c))
    for key,value in r1.items():
        if isinstance(value,np.ndarray):assert np.array_equal(value,r2[key])
    c['electrode']['electron_transfer_k0_m_s']*=2
    assert frozen.hash!=physical_hash(c)
    assert FrozenPhysics.capture(json.loads(frozen.serialized)).hash==frozen.hash
    result=run_simulation(json.loads(frozen.serialized),mesh=40,dt=.1)
    observe('A18',bitwise_equal_repeated_outputs=True,immutable_physical_hash=frozen.hash,forward_only_quality=result.numerical_quality['status'])
    assert result.numerical_quality['status']=='UNVERIFIED'


def test_A19_regression_evidence():
    log=(ROOT/'reports/mvp03/regression_tests.txt').read_text()
    observe('A19',preserved_regression_output=log)
    assert '51 passed' in log and 'failed' not in log.lower()


def test_A20_errors_and_inconclusive(tmp_path):
    assert richardson([1.,2.,4.,8.],[1.,.5,.25,.125])['status']=='INCONCLUSIVE'
    assert richardson([1.,.8,.9,.85],[1.,.5,.25,.125])['status']=='INCONCLUSIVE'
    assert richardson([1.,1.,1.,1.],[1.,.5,.25,.125])['gci_relative'] is None
    with pytest.raises(ValueError):check_positivity(np.array([-1.,1.]),1.)
    corrected,minimum,count,amount=check_positivity(np.array([-1e-16,1.]),1.)
    assert count==1 and amount==1e-16 and minimum<0 and corrected.min()==0
    c=case();del c['transport']['environments'][0]['diffusion_oxidized_m2_s']
    with pytest.raises(ValueError,match='Missing'):validate(c)
    with pytest.raises(NotImplementedError):run_simulation(case(),mesh={'kind':'graded','cells':40})
    invalid=case();invalid['numerics']['mesh_kind']='graded'
    with pytest.raises(NotImplementedError):validate(invalid)
    c=case();c['redox'].update(initial_state='reduced',initial_reduced_fraction=0.)
    with pytest.raises(ValueError,match='disagree'):validate(c)
    observe('A20',divergent_status=richardson([1.,2.,4.,8.],[1.,.5,.25,.125])['status'],roundoff_precheck_minimum=minimum,roundoff_correction_count=count,roundoff_concentration_added=amount,negative_and_missing_property_errors_executed=True,unsupported_graded_and_conflicting_state_errors_executed=True)
