from dataclasses import replace
import numpy as np
import pytest
from electrochem.uncertainty.assessment import *
from test_stage5a import req
from test_stage5dv import make
ID='tests/test_stage5a.py'
B='not_applicable'
def quantity(**kw):
    return replace(UncertainQuantity('x',2.,'1',B,'assumed','epistemic',(ID,),'synthetic fixture',form='bounds',bounds=(1.,3.)),**kw)
def prop(qs,weights,method,**kw):
    return propagate_affine(qs,weights,units=['1']*len(qs),bases=[B]*len(qs),output_unit='1',method=method,**kw)
def test_bounds():
    r=prop([quantity(),quantity(name='y')],[2,-3],'interval'); assert r['interval']==[-7,3] and r['nominal']==-2
@pytest.mark.parametrize('change',[{'form':'unknown','bounds':None},{'unit':'V'},{'bounds':(3,1)},{'bounds':(2,2)},{'evidence_ids':('missing',)},{'source_type':'unresolved'}])
def test_refusal(change): assert prop([quantity(**change)],[1],'interval')['status']=='NOT_QUANTIFIED'
def test_covariance():
    q=quantity(form='standard',bounds=None,standard=.5); r=prop([q,replace(q,name='y')],[1,2],'covariance',covariance=[[.25,.125],[.125,.25]],dependence_evidence=[ID]); assert r['standard_uncertainty']==pytest.approx(np.sqrt(1.75))
@pytest.mark.parametrize('m',[None,[[.25,.5],[.5,.25]],[[.25,0],[0,.1]],[[.25,.1],[0,.25]]])
def test_bad_covariance(m):
    q=quantity(form='standard',bounds=None,standard=.5); assert prop([q,replace(q,name='y')],[1,2],'covariance',covariance=m,dependence_evidence=[ID])['status']=='NOT_QUANTIFIED'
@pytest.mark.parametrize('family,pars',[('uniform',(1.,3.)),('normal',(2.,.5))])
def test_sampling(family,pars):
    q=quantity(form='distribution',bounds=None,distribution=family,distribution_parameters=pars); kw=dict(correlation=[[1]],dependence_evidence=[ID],samples=10000,seed=42); a=prop([q],[2],'sampling',**kw); assert a==prop([q],[2],'sampling',**kw); assert a['sample_mean']==pytest.approx(4,abs=.05)
@pytest.mark.parametrize('kw',[{'seed':None},{'correlation':None},{'dependence_evidence':()},{'samples':10001}])
def test_sampling_refusal(kw):
    q=quantity(form='distribution',bounds=None,distribution='uniform',distribution_parameters=(1.,3.)); options=dict(correlation=[[1]],dependence_evidence=[ID],samples=10,seed=42); options.update(kw); assert prop([q],[1],'sampling',**options)['status']=='NOT_QUANTIFIED'
def test_area():
    q=req(20,.05); A=q.area.quantity.value; a=quantity(name='area',value=A,unit='m2',bounds=(.9*A,1.1*A)); r=assess_area(q,a,method='interval'); assert r['readiness']['solver_execution']=='COMPLETED'; assert r['readiness']['experimental_validity']=='NOT_VALIDATED'; assert r['readiness']['input_uncertainty_coverage']=='PARTIALLY_QUANTIFIED';
    for v in r['outputs'].values(): assert v['interval']==pytest.approx(sorted([.9*v['nominal'],1.1*v['nominal']]))
    from electrochem.general_cv import run_general_cv
    q.area.quantity.value=1.1*A; o=run_general_cv(q); assert r['outputs']['maximum_sampled_current_A']['interval'][1]==pytest.approx(max(o['current_A']),rel=1e-12)
def test_failure():
    q=make('fork'); r=assess_existing_readiness(q); assert r['overall_readiness']=='NUMERICALLY_UNRESOLVED' and r['experimental_validity']=='NOT_VALIDATED'
def test_exact_attachment():
    e=NumericalEvidence('a'*64,'route','mesh','FAILED',{'peak':.2},{'peak':.01},ID); r=readiness('a'*64,'route',numerical=[e]); assert r['overall_readiness']=='NUMERICALLY_UNRESOLVED'; assert r['numerical_sensitivity']['time']=='NOT_ESTABLISHED'; assert readiness('b'*64,'route',numerical=[e])['numerical_screening']=='NOT_ESTABLISHED'
def test_area_unknown():
    q=req(); a=quantity(name='area',value=q.area.quantity.value,unit='m2',form='unknown',bounds=None); r=assess_area(q,a,method='interval'); assert r['outputs']=={} and r['readiness']['solver_execution']=='NOT_RUN'
def test_measurement_not_inferred():
    assert prop([quantity(category='measurement')],[1],'interval')['status']=='NOT_QUANTIFIED'
def test_invalid_distribution():
    q=quantity(form='distribution',bounds=None,distribution='normal',distribution_parameters=(2.,-1.)); assert prop([q],[1],'sampling',correlation=[[1]],dependence_evidence=[ID],samples=10,seed=1)['status']=='NOT_QUANTIFIED'
