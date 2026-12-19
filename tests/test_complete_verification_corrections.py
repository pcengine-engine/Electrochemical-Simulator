"""Regression tests for the four corrections requested by independent review."""
import copy,inspect,json
from pathlib import Path
import numpy as np
import pytest
from electrochem.alpha import run_simulation
from electrochem.model import load_config,simulate,save_outputs,diagnostics
from electrochem.peaks import quantities
from electrochem.verification import VerificationPolicy
from electrochem.optimisation import residual_assessment,MeshOptimizer
ROOT=Path(__file__).resolve().parents[1]


def test_removed_diagnostics_switch_is_explicit():
    c=load_config(ROOT/'examples/mvp03_alpha.yaml');c['numerics'].update(grid_points=40,time_step_s=.1)
    assert 'diagnostics' not in inspect.signature(run_simulation).parameters
    with pytest.raises(TypeError,match='diagnostics'):run_simulation(c,diagnostics=False)
    r=run_simulation(c)
    assert r.numerical_quality['diagnostics_enabled'] is True and 'face_residual_scaled' in r.data


@pytest.mark.parametrize('mode,boundary,expected',[
    ('legacy','cell_center','legacy_cell_center_BE_split_exact_exchange_exponential_EC'),
    ('phase_resolved','cell_center','phase_cell_center_Schur_backward_Euler'),
    ('phase_resolved','linear_face','stable_face_Schur_v03')])
def test_export_method_follows_actual_route(tmp_path,mode,boundary,expected):
    c=load_config(ROOT/'examples/mvp03_alpha.yaml');c['transport']['mode']=mode;c['numerics'].update(grid_points=40,time_step_s=.1,electrode_boundary=boundary)
    r=simulate(c);save_outputs(r,tmp_path,c);m=json.loads((tmp_path/'manifest.json').read_text())
    assert m['numerical_method']==expected and m['solver_mode']==mode and m['electrode_boundary']==boundary
    assert m['software_version']=='0.3.0a2'
    assert json.loads((tmp_path/'generic_diagnostics.json').read_text())==json.loads((tmp_path/'diagnostics.json').read_text())


def test_generic_first_cycle_is_not_selected_cycle(tmp_path):
    c=load_config(ROOT/'examples/mvp03_alpha.yaml');c['cv']['cycles']=3;c['numerics'].update(grid_points=40,time_step_s=.1)
    r=simulate(c);save_outputs(r,tmp_path,c)
    generic=json.loads((tmp_path/'generic_diagnostics.json').read_text());q,peaks=quantities(r,cycle_index=3)
    assert generic['cycle_index']==1 and generic['analysis_scope']=='generic_first_cycle_discrete_extrema'
    assert generic['method']=='discrete_branch_extrema' and peaks['cycle_index']==3
    assert generic['first_cycle_end_index']<peaks['cycle_start_index']
    summary=json.loads((tmp_path/'summary.json').read_text())
    assert summary['generic_diagnostics_scope']['not_qualification_cycle_metrics']
    assert 'maximum_equation_residuals' in summary


@pytest.mark.parametrize('residual',['bv_residual_scaled','linear_residual_scaled','face_residual_scaled','mass_balance_scaled','redox_charge_residual_scaled','iR_residual_V'])
@pytest.mark.parametrize('bad',[None,float('nan'),float('inf'),-1.,1.])
def test_residual_gate_rejects_missing_nonfinite_negative_or_excess(residual,bad):
    p=VerificationPolicy();record={'residuals':{k:0. for k in ['bv_residual_scaled','linear_residual_scaled','face_residual_scaled','mass_balance_scaled','redox_charge_residual_scaled','iR_residual_V']}}
    if bad is None:del record['residuals'][residual]
    else:record['residuals'][residual]=bad
    assert not residual_assessment(record,p)['accepted']


@pytest.fixture(scope='module')
def verified_reference():
    folder=ROOT/'reports/mvp03/verified_reference';report=json.loads((folder/'verification_report.json').read_text());label=report['reference_run'];raw=np.genfromtxt(folder/'runs'/label/'cv.csv',delimiter=',',names=True)
    return report,{label:{k:raw[k] for k in raw.dtype.names}}


@pytest.mark.parametrize('control',['space_control','time_control','domain_control'])
def test_bad_control_residual_blocks_selection(monkeypatch,tmp_path,verified_reference,control):
    # Fault injection changes a diagnostic only; all currents/configurations are
    # actually solved. This is a failure-gate test, not a scientific benchmark.
    import electrochem.optimisation as module
    original=module.run_record;report,results=verified_reference
    def faulty(c,label,*args):
        record,r=original(c,label,*args)
        if label.startswith(control):record['residuals']['mass_balance_scaled']=1e-3
        return record,r
    monkeypatch.setattr(module,'run_record',faulty)
    c=load_config(ROOT/'examples/mvp03_alpha.yaml');policy=VerificationPolicy.from_dict(report['policy'])
    result=MeshOptimizer(c,policy,tmp_path).optimise([{'grid_points':120,'time_step_s':.01}],report,results)
    assert result['status']=='INCONCLUSIVE' and result['selection'] is None
    candidate=result['candidates'][0]
    assert candidate['equation_residuals_accepted'] and not candidate['control_residuals_accepted']
    assert not candidate['residual_assessments'][control]['accepted']


def test_verified_export_labels_qualification_metrics(tmp_path,verified_reference):
    from qualification_workflow import forward_export
    report,_=verified_reference;record=report['runs'][report['reference_run']];c=record['configuration']
    assert report['status']=='VERIFIED'
    quality={'status':'NUMERICALLY_VERIFIED','analysis_cycle_index':1,'verification_policy':report['policy']}
    r=forward_export(c,tmp_path,quality)
    metric=json.loads((tmp_path/'qualification_cycle_metrics.json').read_text());generic=json.loads((tmp_path/'generic_diagnostics.json').read_text())
    assert metric['analysis_scope']=='qualification_selected_cycle' and metric['cycle_index']==1
    assert generic['analysis_scope']=='generic_first_cycle_discrete_extrema'
    q,_=quantities(r,cycle_index=1);assert metric['qois']==q
    assert json.loads((tmp_path/'numerical_quality.json').read_text())['qualification_metrics_file']=='qualification_cycle_metrics.json'
