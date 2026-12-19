import copy,io
import numpy as np
import pytest
from electrochem.model import load_config,simulate
from electrochem.inference import read_cv,matched_current,joint_fit,calibrate_conductivity
from electrochem.constitutive import conductivity_from_ions


def synthetic_sets():
    base=load_config('examples/conventional.yaml');base['numerics'].update(grid_points=24,time_step_s=.4)
    base['electrolyte']['chemical_loss_rate_s']=.08;base['electrode']['electron_transfer_k0_m_s']=2e-5
    data=[]
    for rate in [.1,.2]:
        truth=copy.deepcopy(base);truth['cv']['scan_rate_V_s']=rate;r=simulate(truth)
        observed={k:r[k].copy() for k in ['time_s','potential_V','current_A']}
        guess=copy.deepcopy(truth);guess['electrolyte']['chemical_loss_rate_s']=.03;guess['electrode']['electron_transfer_k0_m_s']=1e-5
        data.append({'config':guess,'data':observed})
    return data


def test_joint_recovery_across_rates():
    fit=joint_fit(synthetic_sets())
    assert fit['success']
    assert fit['k0_m_s']==pytest.approx(2e-5,rel=.01)
    assert fit['loss_rate_s']==pytest.approx(.08,rel=.01)
    assert fit['jacobian_rank']==2
    assert fit['conditional_95_percent_intervals'] is not None


def test_blank_and_waveform_validation():
    item=synthetic_sets()[0];d=item['data'];blank={k:v.copy() for k,v in d.items()};blank['current_A']=np.full_like(d['current_A'],1e-6)
    assert np.allclose(matched_current(d,item['config'],blank),d['current_A']-1e-6)
    blank['potential_V']+=.01
    with pytest.raises(ValueError):matched_current(d,item['config'],blank)
    with pytest.raises(ValueError):joint_fit([item,item])
    d['potential_V']+=.1
    with pytest.raises(ValueError):matched_current(d,item['config'])


def test_csv_import_and_invalid():
    valid='time_s,potential_V,current_A\n'+'\n'.join(f'{i},0,0' for i in range(10))
    assert len(read_cv(io.StringIO(valid))['time_s'])==10
    with pytest.raises(ValueError):read_cv(io.StringIO(valid.replace('9,0,0','9,0,nan')))
    with pytest.raises(ValueError):read_cv(io.StringIO(valid.replace('9,0,0','8,0,0')))


def test_conductivity_calibration():
    records=[]
    for temp,conc in [(285.,50.),(298.15,100.),(315.,150.),(325.,200.)]:
        ions=[{'charge':1,'diffusion_m2_s':1e-9,'concentration_mol_m3':conc},{'charge':-1,'diffusion_m2_s':1e-9,'concentration_mol_m3':conc}]
        predicted=conductivity_from_ions(ions,temp,.7,2.)['effective_S_m']
        records.append({'composition_id':f'synthetic_{conc}','temperature_K':temp,'measured_S_m':.6*predicted,'ions':ions,'conducting_fraction':.7,'tortuosity':2.})
    fit=calibrate_conductivity(records)
    assert fit['correlation_factor']==pytest.approx(.6)
    assert fit['rmse_S_m']<1e-14
    with pytest.raises(ValueError):calibrate_conductivity(records[:2])
