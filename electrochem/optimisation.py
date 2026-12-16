"""Deterministic uniform mesh/dt selection among actually executed candidates.

Cost is a declared deterministic work proxy (unknowns × steps), not a promise of
minimum wall time. Each candidate has independent space/time/domain controls and
is compared to an independently verified reference. No global optimum is claimed.
"""
import copy,json,time
from dataclasses import asdict
from pathlib import Path
import numpy as np
from .verification import FrozenPhysics,VerificationRunner,VerificationPolicy,run_record,persist_run,canonical,certificate_status,source_hashes
from .convergence import curve_difference


def residual_assessment(record,policy):
    """Every candidate AND independent control must satisfy the same residual gates."""
    limits={k:policy.equation_tolerance for k in ['bv_residual_scaled','linear_residual_scaled','face_residual_scaled']}
    limits.update({k:policy.conservation_tolerance for k in ['mass_balance_scaled','redox_charge_residual_scaled']})
    limits['iR_residual_V']=policy.electrical_tolerance_V
    values=record.get('residuals',{})
    checks={}
    for key,limit in limits.items():
        value=values.get(key)
        finite=isinstance(value,(int,float,np.integer,np.floating)) and np.isfinite(value)
        checks[key]={'value':float(value) if finite else None,'limit':limit,'accepted':bool(finite and 0<=value<=limit)}
        if not finite:checks[key]['invalid_value']=repr(value)
    return {'accepted':all(x['accepted'] for x in checks.values()),'checks':checks}


def choose_candidate(records):
    passed=[r for r in records if r.get('accepted')]
    if not passed:return None
    return min(passed,key=lambda r:(r['deterministic_work_units'],r['configuration']['numerics']['grid_points'],r['configuration']['numerics']['time_step_s'],r['configuration_sha256']))


class MeshOptimizer:
    def __init__(self,config,policy=None,output_dir=None):
        self.physics=FrozenPhysics.capture(config);self.policy=policy or VerificationPolicy();self.policy.validate();self.output=Path(output_dir) if output_dir else None;self.cache={}

    def optimise(self,candidates,reference_report=None,reference_results=None):
        start=time.perf_counter();p=self.policy;report={'status':'INCONCLUSIVE','selection':None,'cost_model':'uniform unknowns per species × time steps; deterministic tie-break N,dt,configuration hash','global_optimum_claimed':False,'physical_config_sha256':self.physics.hash,'candidates':[],'experimental_validation':'NOT_ASSESSED'}
        gate=certificate_status(p.certificate_path);report['acceptance_gates']=gate
        if not gate['passed']:report['reason']=gate['reason'];return self._save(report)
        if reference_report is None:
            runner=VerificationRunner(json.loads(self.physics.serialized),p,self.output/'reference' if self.output else None);reference_report=runner.run();reference_results=runner.results
        if reference_report.get('status')!='VERIFIED' or reference_report.get('physical_config_sha256')!=self.physics.hash or reference_report.get('provenance',{}).get('source_sha256')!=source_hashes() or canonical(reference_report.get('policy'))!=canonical(asdict(p)):
            report['reason']='Reference is not verified for the identical physics and current source';return self._save(report)
        reference_label=reference_report['reference_run'];ref_record=reference_report['runs'][reference_label]
        if reference_results is None:raise ValueError('Reference numerical traces required; a report alone is not a curve reference')
        ref=reference_results[reference_label];refq=ref_record['qois'];nref=ref_record['configuration']['numerics']['grid_points'];dtref=ref_record['configuration']['numerics']['time_step_s'];L=ref_record['configuration']['cell']['diffusion_domain_um']
        def evaluate(c,label):
            key=canonical(c)
            if key not in self.cache:self.cache[key]=run_record(c,label,p.potential_coordinate,p.cycle_index)
            original,r=self.cache[key];record=copy.deepcopy(original)
            if original['label']!=label:record['reused_execution_label']=original['label']
            record['label']=label
            if self.output:persist_run(self.output/'tested_runs'/label,record,r)
            return copy.deepcopy(record),r
        for j,candidate in enumerate(candidates):
            try:
                if candidate.get('kind','uniform')!='uniform':raise NotImplementedError('Graded meshes are not implemented or verified')
                if set(candidate)-{'grid_points','time_step_s','kind'}:raise ValueError('Unknown candidate mesh settings; only uniform cells and time step are supported')
                n=candidate['grid_points'];dt=candidate['time_step_s']
                if int(n)!=n or dt<=0:raise ValueError('Candidate needs integer cells and positive dt')
                c=self.physics.configuration(n=n,dt=dt);record,r=evaluate(c,f'candidate_{j}')
                ns,rs=evaluate(self.physics.configuration(n=nref,dt=dt),f'space_control_{j}')
                nt,rt=evaluate(self.physics.configuration(n=n,dt=dtref),f'time_control_{j}')
                nd,rd=evaluate(self.physics.configuration(n=2*n,dt=dt,domain_um=2*L),f'domain_control_{j}')
                criteria={};passing=record['peaks']['status']=='RESOLVED'
                for q,value in record['qois'].items():
                    vals=[value,ns['qois'][q],nt['qois'][q],nd['qois'][q],refq[q]]
                    if any(v is None for v in vals):criteria[q]={'accepted':False,'reason':'Unresolved peak'};passing=False;continue
                    absolute=q.endswith('_V');den=1. if absolute else max(abs(refq[q]),1e-300)
                    sg=reference_report['spatial']['qois'][q]['gci_absolute' if absolute else 'gci_relative'];tg=reference_report['temporal']['qois'][q]['gci_absolute' if absolute else 'gci_relative']
                    sdiff=abs(value-ns['qois'][q])/den;tdiff=abs(value-nt['qois'][q])/den;ddiff=abs(value-nd['qois'][q])/den
                    combined=abs(value-refq[q])/den+sg+tg
                    if q.endswith('_potential_V'):limit=p.potential_tolerance_V;slimit=limit;tlimit=limit;dlimit=limit
                    elif q=='peak_separation_V':limit=p.separation_tolerance_V;slimit=limit;tlimit=limit;dlimit=limit
                    else:limit=p.current_spatial_gci+p.temporal_fraction;slimit=p.current_spatial_gci;tlimit=p.temporal_fraction;dlimit=p.domain_fraction
                    accepted=sdiff+sg<=slimit and tdiff+tg<=tlimit and ddiff<=dlimit and combined<=limit
                    criteria[q]={'accepted':bool(accepted),'space_difference_plus_reference_gci':sdiff+sg,'time_difference_plus_reference_gci':tdiff+tg,'domain_difference':ddiff,'combined_difference_plus_reference_estimates':combined,'combined_limit':limit};passing=passing and accepted
                scurve=curve_difference(r,rs)+reference_report['spatial']['full_curve']['gci_relative'];tcurve=curve_difference(r,rt)+reference_report['temporal']['full_curve']['gci_relative'];dcurve=curve_difference(r,rd)
                curvepass=scurve<=p.curve_fraction and tcurve<=p.temporal_fraction and dcurve<=p.domain_fraction;passing=passing and curvepass
                assessments={name:residual_assessment(data,p) for name,data in [('candidate',record),('space_control',ns),('time_control',nt),('domain_control',nd)]}
                equationpass=assessments['candidate']['accepted']
                controlpass=all(assessments[k]['accepted'] for k in ['space_control','time_control','domain_control'])
                passing=passing and equationpass and controlpass
                record.update(accepted=bool(passing),qoi_assessments=criteria,curve_assessment={'accepted':bool(curvepass),'space_difference_plus_reference_gci':scurve,'time_difference_plus_reference_gci':tcurve,'domain_difference':dcurve},equation_residuals_accepted=bool(equationpass),control_residuals_accepted=bool(controlpass),residual_assessments=assessments,reference_comparison_note='Engineering estimates conditional on reference asymptotic assumptions; not rigorous universal absolute-error bounds')
                report['candidates'].append(record)
            except (ValueError,RuntimeError,KeyError) as exc:report['candidates'].append({'accepted':False,'candidate':candidate,'reason':str(exc)})
        selected=choose_candidate(report['candidates']);report['selection']=selected;report['status']='VERIFIED' if selected else 'INCONCLUSIVE';report['reason']='Least deterministic-work passing candidate among actually tested configurations' if selected else 'No tested candidate met all QOI, curve, equation and domain requirements'
        report['reference_configuration_sha256']=ref_record['configuration_sha256'];report['reference_status']=reference_report['status'];report['runtime_s']=time.perf_counter()-start
        if selected:report['selected_work_ratio_to_reference']=selected['deterministic_work_units']/ref_record['deterministic_work_units']
        return self._save(report)

    def _save(self,report):
        if self.output:
            self.output.mkdir(parents=True,exist_ok=True);(self.output/'optimisation_report.json').write_text(json.dumps(report,indent=2,allow_nan=False))
        return report
