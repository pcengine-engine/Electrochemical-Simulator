"""Actual input coupling and UI export checks; no synthetic CV substitution."""
import copy,io,json,zipfile
from pathlib import Path
import numpy as np
import pytest
from electrochem.model import load_config,simulate,validate
from qualification_workflow import configuration_digest
ROOT=Path(__file__).resolve().parents[1]


def test_sixteen_input_paths(tmp_path):
    base=load_config(ROOT/'examples/mvp03_alpha.yaml');base['numerics'].update(grid_points=60,time_step_s=.05)
    original=simulate(base);rows=[]
    updates=[
        ('composition','electrolyte.type; components','record only without a validated property law',False,lambda c:c['electrolyte'].update(type='microemulsion',composition_basis='mass_fraction',components={'water':.8,'toluene':.05,'sls':.15},redox_concentration_M_total=.001)),
        ('redox identity','electrolyte.redox_species','metadata; supply molecule-specific properties',False,lambda c:c['electrolyte'].update(redox_species='ferrocene')),
        ('concentration','electrolyte.redox_concentration_M','initial inventory',True,lambda c:c['electrolyte'].update(redox_concentration_M=.002)),
        ('initial oxidation state','redox.initial_state','initial species inventory',True,lambda c:c['redox'].update(initial_state='reduced',initial_reduced_fraction=1.)),
        ('working electrode material','electrode.material','metadata; externally supplied kinetics',False,lambda c:c['electrode'].update(material='platinum')),
        ('electrode geometry','electrode.geometry, width_mm, height_mm','planar area; no edge physics',True,lambda c:c['electrode'].update(geometry='planar_rectangle',width_mm=5.,height_mm=5.)),
        ('reference electrode','cv.reference_electrode','potential-scale metadata; no automatic conversion',False,lambda c:c['cv'].update(reference_electrode='SCE (all potentials already on this scale)')),
        ('start potential','cv.start_V','waveform',True,lambda c:c['cv'].update(start_V=.30)),
        ('vertex potential','cv.vertex_V','waveform',True,lambda c:c['cv'].update(vertex_V=-.30)),
        ('end potential','cv.end_V','waveform',True,lambda c:c['cv'].update(end_V=.30)),
        ('scan rate','cv.scan_rate_V_s','waveform time',True,lambda c:c['cv'].update(scan_rate_V_s=.2)),
        ('temperature','electrolyte.temperature_K','nF/RT and configured constitutive properties',True,lambda c:c['electrolyte'].update(temperature_K=330.)),
        ('cycles','cv.cycles','waveform repetitions',True,lambda c:c['cv'].update(cycles=2)),
        ('diffusion','transport.environments[0].diffusion_*','phase diffusion operator; legacy redox D is inactive here',True,lambda c:c['transport']['environments'][0].update(diffusion_oxidized_m2_s=2e-9,diffusion_reduced_m2_s=2e-9)),
        ('electron transfer constant','electrode.electron_transfer_k0_m_s','Butler-Volmer',True,lambda c:c['electrode'].update(electron_transfer_k0_m_s=1e-5)),
        ('formal potential','redox.formal_potential_V','overpotential',True,lambda c:c['redox'].update(formal_potential_V=.05))]
    for label,path,equation,should_change,apply in updates:
        c=copy.deepcopy(base);apply(c);r=simulate(c)
        same=all(np.array_equal(r[k],original[k]) for k in ['time_s','potential_V','current_A'])
        assert same != should_change,label
        rows.append({'input':label,'path':path,'coupling':equation,'expected_curve_change':should_change,'actual_curve_change':not same,'configuration_sha256':configuration_digest(c),'passed':True})
    (tmp_path/'sixteen_inputs.json').write_text(json.dumps(rows,indent=2))
    out=ROOT/'reports/mvp03_alpha';out.mkdir(parents=True,exist_ok=True);(out/'sixteen_inputs.json').write_text(json.dumps(rows,indent=2))


@pytest.mark.parametrize('path',[('electrolyte','temperature_K'),('cv','scan_rate_V_s'),('redox','formal_potential_V'),('electrode','electron_transfer_k0_m_s')])
@pytest.mark.parametrize('bad',[float('nan'),float('inf'),float('-inf')])
def test_nonfinite_rejected(path,bad):
    c=load_config(ROOT/'examples/mvp03_alpha.yaml');c[path[0]][path[1]]=bad
    with pytest.raises(ValueError,match='finite'):validate(c)


def test_ui_input_change_reexecutes_and_exports_actual_arrays():
    AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
    at=AppTest.from_file(str(ROOT/'app.py'),default_timeout=90).run()
    next(s for s in at.selectbox if s.label=='Example').select('MVP 0.3 Alpha planar reference')
    next(b for b in at.button if b.label=='Load example').click().run()
    next(b for b in at.button if b.label=='Run scientific CV simulation').click().run()
    assert not at.exception
    before=at.session_state.run[0]['time_s'][-1]
    next(i for i in at.number_input if i.label=='Scan rate (V/s)').set_value(.2).run()
    assert not at.exception
    r,c,bundle=at.session_state.run
    assert c['cv']['scan_rate_V_s']==.2 and r['time_s'][-1]==pytest.approx(before/2)
    with zipfile.ZipFile(io.BytesIO(bundle)) as z:
        raw=np.genfromtxt(io.BytesIO(z.read('cv.csv')),delimiter=',',names=True)
        assert np.array_equal(raw['current_A'],r['current_A'])
        assert json.loads(z.read('manifest.json'))['config']==c
        assert json.loads(z.read('run_provenance.json'))['configuration_sha256']==configuration_digest(c)
        assert json.loads(z.read('numerical_quality.json'))['status']=='UNVERIFIED'
    assert any(b.label=='Verify and optimise current configuration' and not b.disabled for b in at.button)


def test_third_cycle_peaks_and_charge_use_selected_cycle():
    from electrochem.peaks import quantities,cycle_bounds
    c=load_config(ROOT/'examples/mvp03_alpha.yaml');c['cv']['cycles']=3;c['numerics'].update(grid_points=60,time_step_s=.05)
    r=simulate(c);start,end=cycle_bounds(r,3)
    assert start>0 and end==len(r['time_s'])-1
    selected={k:v[start:end+1] for k,v in r.items() if isinstance(v,np.ndarray) and v.ndim==1 and len(v)==len(r['time_s'])}
    q,peaks=quantities(r,cycle_index=3);manual,_=quantities(selected)
    assert q==manual and peaks['cycle_index']==3
    assert peaks['anodic']['sample_index']>=start and peaks['cathodic']['sample_index']>=start
    assert q['faradaic_charge_C']==pytest.approx(float(np.sum(r['faradaic_current_A'][start+1:end+1]*np.diff(r['time_s'][start:end+1]))))
    first,_=quantities(r,cycle_index=1)
    assert first['faradaic_charge_C']!=pytest.approx(q['faradaic_charge_C'],rel=1e-4,abs=1e-15)
    for bad in [0,True,1.5,4]:
        with pytest.raises(ValueError):quantities(r,cycle_index=bad)


def test_ui_executes_numerical_qualification_and_selected_export():
    AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
    at=AppTest.from_file(str(ROOT/'app.py'),default_timeout=240).run()
    next(b for b in at.button if b.label=='Verify and optimise current configuration').click().run()
    assert not at.exception
    digest,report,bundle=at.session_state.qualification
    assert report['status']=='VERIFIED' and report['analysis_cycle_index']==1
    assert report['configuration_sha256']==digest
    with zipfile.ZipFile(io.BytesIO(bundle)) as z:
        request=json.loads(z.read('qualification_request.json'))
        selected=json.loads(z.read('selected/manifest.json'))['config']
        quality=json.loads(z.read('selected/numerical_quality.json'))
        r=np.genfromtxt(io.BytesIO(z.read('selected/cv.csv')),delimiter=',',names=True)
        assert len(r)>100 and np.max(abs(r['current_A']))>0
        assert quality['status']=='NUMERICALLY_VERIFIED'
        assert quality['selected_configuration_sha256']==configuration_digest(selected)
        assert json.loads(z.read('verification/verification_report.json'))['status']=='VERIFIED'
        assert json.loads(z.read('optimisation/optimisation_report.json'))['status']=='VERIFIED'
        assert request['configuration_sha256']==digest
    next(i for i in at.number_input if i.label=='Formal potential (V vs selected reference)').set_value(.02).run()
    assert not at.exception and 'qualification' not in at.session_state


def test_literature_units_and_mass_basis_are_frozen():
    from scripts.qualify_borah_benchmarks import config_for
    expected={'ME2':(3.74e-11,1.23e-5),'ME2h':(3.53e-10,1.43e-5),'ME3':(5.35e-12,6.80e-5)}
    for name,(D,k0) in expected.items():
        for rate in [10,25,50,100,250,500]:
            c=config_for(name,rate);validate(c)
            assert c['electrolyte']['composition_basis']=='mass_fraction'
            assert sum(c['electrolyte']['components'].values())==pytest.approx(1.)
            assert c['transport']['environments'][0]['fraction']==1.
            assert c['transport']['environments'][0]['diffusion_oxidized_m2_s']==pytest.approx(D,rel=1e-14,abs=0)
            assert c['electrode']['electron_transfer_k0_m_s']==pytest.approx(k0,rel=1e-14,abs=0)
            assert c['cv']['cycles']==3 and c['cv']['scan_rate_V_s']==pytest.approx(rate/1000)
            assert c['parameter_provenance']['fitted_in_this_audit'] is False


def test_coarse_side_GCI_qualifies_the_reference_grid_not_the_finer_grid():
    from scripts.refine_borah_spatial import coarse_side_estimates
    from electrochem.verification import VerificationPolicy
    t=np.linspace(0,1,20);h=[1.,.5,.25,.125]
    records=[{'qois':{'anodic_peak_A':1+.01*x*x,'anodic_potential_V':.3+.01*x*x},'configuration':{'numerics':{'grid_points':n}}} for x,n in zip(h,[240,480,960,1920])]
    arrays=[{'time_s':t,'current_A':1+np.sin(t)+.01*x*x*np.cos(t)} for x in h]
    estimate=coarse_side_estimates(records,arrays,h,VerificationPolicy())
    assert estimate['status']=='VERIFIED'
    for q,e in estimate['qois'].items():
        assert e['reference_grid_cells']==960
        assert e['gci_absolute']==pytest.approx(1.25*.01*.25**2,rel=1e-9)
        assert e['fine_grid_gci_absolute']==pytest.approx(1.25*.01*.125**2,rel=1e-9)
        assert e['gci_absolute']>e['fine_grid_gci_absolute']
