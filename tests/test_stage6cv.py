from dataclasses import replace
import numpy as np
import pytest
from electrochem.uncertainty.nonlinear import *
from electrochem.uncertainty.assessment import NumericalEvidence, assess_existing_readiness
from test_stage5a import req
from test_stage5b import request
from test_stage5dv import make
ID='tests/test_stage5a.py'
def fixture(activity=False):
    q=request(2.,.4) if activity else req(); q.grid_points=20; q.time_step.quantity.value=.1; return q
def spec(q,name,form='standard',step=None):
    r,u,pos=parameters(q)[name]; v=value(r,u,positive=pos); h=step if step is not None else (abs(v)*.01 if pos else .001); s=abs(v)*.05 if pos else .002
    a=UncertainQuantity(name,v,u,'not_applicable','assumed','epistemic',(ID,),'synthetic',form=form,standard=s if form=='standard' else None,bounds=(v-s,v+s) if form=='bounds' else None,distribution='uniform' if form=='distribution' else None,distribution_parameters=(v-s,v+s) if form=='distribution' else None)
    return Perturbation(a,hash_record(q.to_dict()),hash_record(r.to_dict()),h)
@pytest.mark.parametrize('activity',[False,True])
def test_all(activity):
    q=fixture(activity); p=[spec(q,k) for k in parameters(q)]; r=assess(q,p,max_runs=30); assert len(r['runs'])==1+4*len(p); assert all(x['status']=='COMPLETED' for x in r['runs']); assert r['outputs']['current_waveform']['jacobian']; assert r['outputs']['current_waveform']['derivative_units']['rate_constant']=='(A)/(m/s)'; assert r['readiness']['experimental_validity']=='NOT_VALIDATED'; assert r['status']=='NOT_QUANTIFIED'; assert r['runs'][0]['outputs']['current_waveform']==(run_activity_cv(q) if activity else run_general_cv(q))['current_A'].tolist(); assert hash_record(q.to_dict())==p[0].configuration_sha256

def test_covariance():
    q=fixture(); p=[spec(q,k) for k in ['rate_constant','potential']]; s=np.array([a.quantity.standard for a in p]); C=np.outer(s,s)*np.array([[1,.3],[.3,1]]); r=assess(q,p,method='covariance',covariance=C,dependence_evidence=[ID]); a=r['outputs']['integrated_charge']; assert a['stable']; J=np.array(a['jacobian']); assert a['standard_uncertainty']==pytest.approx(np.sqrt(J@C@J)); assert r['status']=='PARTIALLY_QUANTIFIED'

def test_sampling():
    q=fixture(); p=[spec(q,'rate_constant','distribution')]; kw=dict(method='sampling',correlation=[[1]],dependence_evidence=[ID],samples=3,seed=12); a=assess(q,p,**kw); assert a==assess(q,p,**kw); assert a['sample_accounting']['COMPLETED']==3

def test_boundary():
    q=fixture(); p=spec(q,'rate_constant',step=.02); r=assess(q,[p]); assert r['differences'][0]['method']=='forward'; assert not stable([1],[2],.1)

def test_rejected_samples():
    q=fixture(); p=spec(q,'rate_constant','distribution'); p=replace(p,quantity=replace(p.quantity,distribution='normal',distribution_parameters=(.01,1.))); r=assess(q,[p],method='sampling',correlation=[[1]],dependence_evidence=[ID],samples=5,seed=1); assert r['sample_accounting']['REJECTED']>0; assert r['status']=='NOT_QUANTIFIED'
@pytest.mark.parametrize('change',['unit','evidence','configuration','parameter','unknown','unsupported'])
def test_refusal(change):
    q=fixture(); p=spec(q,'rate_constant');
    if change=='unit': p=replace(p,quantity=replace(p.quantity,unit='V'))
    if change=='evidence': p=replace(p,quantity=replace(p.quantity,evidence_ids=('missing',)))
    if change=='configuration': p=replace(p,configuration_sha256='x')
    if change=='parameter': p=replace(p,parameter_sha256='x')
    if change=='unknown': p=replace(p,quantity=replace(p.quantity,form='unknown',standard=None))
    if change=='unsupported': p=replace(p,quantity=replace(p.quantity,name='alpha'))
    r=assess(q,[p],method='covariance'); assert r['status']=='NOT_QUANTIFIED' and not r['runs']

def test_budget_and_failure():
    q=fixture(); p=spec(q,'potential'); e=NumericalEvidence(p.configuration_sha256,q.model_version,'mesh','FAILED',{'peak':.2},{'peak':.01},ID); r=assess(q,[p],max_runs=1,numerical=[e]); assert r['readiness']['overall_readiness']=='NUMERICALLY_UNRESOLVED'; assert r['sensitivity_status']=='PARTIAL_OR_UNSTABLE'; assert assess_existing_readiness(make('fork'))['overall_readiness']=='NUMERICALLY_UNRESOLVED'

def test_route():
    with pytest.raises(ValueError): assess(make('fork'),[])

def test_bounds():
    q=fixture(); r=assess(q,[spec(q,'potential','bounds')],method='bounds'); assert r['status']=='NOT_QUANTIFIED'; assert 'observed_extrema' in r['outputs']['integrated_charge']
def test_covariance_shape():
    q=fixture(); p=[spec(q,k) for k in ['rate_constant','potential']]; r=assess(q,p,method='covariance',covariance=.01,dependence_evidence=[ID]); assert not r['runs']
def test_missing_dependence():
    q=fixture(); r=assess(q,[spec(q,'potential','distribution')],method='sampling',samples=3,seed=1); assert not r['runs']
