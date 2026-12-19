"""Independent, immutable-physics numerical verification for the Alpha solver.

No experimental observations enter this module. VERIFIED refers only to the
stated discretization/QOI policy, never experimental validity. A matching executed
acceptance certificate is required before NUMERICALLY_VERIFIED can be emitted.
"""
import copy,csv,hashlib,json,platform,subprocess,time
from dataclasses import dataclass,asdict,field
from pathlib import Path
import numpy as np
from .model import validate,simulate,waveform,effective_uncompensated_resistance
from .peaks import quantities
from .convergence import richardson,curve_gci,curve_difference
ROOT=Path(__file__).resolve().parents[1]


def canonical(config):return json.dumps(config,sort_keys=True,separators=(',',':'),allow_nan=False)


def source_hashes():
    return {p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((ROOT/'electrochem').glob('*.py'))}


def physical_hash(config):
    c=copy.deepcopy(config);c.pop('numerics',None);c['cell'].pop('diffusion_domain_um',None)
    return hashlib.sha256(canonical(c).encode()).hexdigest()


def provenance():
    try:commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    except (OSError,subprocess.CalledProcessError):commit='UNAVAILABLE'
    try:dirty=bool(subprocess.check_output(['git','status','--porcelain'],cwd=ROOT,text=True).strip())
    except (OSError,subprocess.CalledProcessError):dirty=None
    return {'source_commit':commit,'working_tree_dirty':dirty,'source_sha256':source_hashes(),'python':platform.python_version(),'model_ids':['phase_amount_diffusion_exchange_EC','linear_face_Schur_BV','total_current_iR_constant_Cdl'],'units':{'concentration':'mol/m3 phase or mixture as labeled','potential':'V vs configured reference','current':'A','distance':'m','time':'s'}}


@dataclass(frozen=True)
class FrozenPhysics:
    serialized: str
    hash: str

    @classmethod
    def capture(cls,config):
        validate(config)
        if config.get('transport',{}).get('mode')!='phase_resolved' or config.get('numerics',{}).get('electrode_boundary')!='linear_face':raise ValueError('Alpha verification requires phase_resolved transport and linear_face reconstruction; legacy outputs remain exploratory')
        return cls(canonical(config),physical_hash(config))

    def configuration(self,n=None,dt=None,domain_um=None,root_tol=None):
        c=json.loads(self.serialized)
        if n is not None:c['numerics']['grid_points']=int(n)
        if dt is not None:c['numerics']['time_step_s']=float(dt)
        if domain_um is not None:c['cell']['diffusion_domain_um']=float(domain_um)
        if root_tol is not None:c['numerics']['potential_root_tolerance_V']=float(root_tol)
        if physical_hash(c)!=self.hash:raise ValueError('Physical configuration changed during numerical study')
        validate(c);return c


@dataclass(frozen=True)
class VerificationPolicy:
    spatial_cells: tuple=(120,240,480,960)
    time_steps_s: tuple=(.005,.0025,.00125,.000625)
    spatial_dt_s: float=.000625
    domain_factors: tuple=(1.,1.5,2.)
    potential_root_tolerances_V: tuple=(1e-6,1e-9,1e-13)
    current_spatial_gci: float=.01
    temporal_fraction: float=.005
    domain_fraction: float=.005
    curve_fraction: float=.01
    potential_tolerance_V: float=.001
    separation_tolerance_V: float=.002
    conservation_tolerance: float=1e-6
    equation_tolerance: float=1e-8
    electrical_tolerance_V: float=1e-9
    nonlinear_fraction: float=1e-4
    order_relative_tolerance: float=.25
    potential_coordinate: str='potential_V'
    cycle_index: int=1
    certificate_path: str='reports/mvp03/acceptance_results.json'

    @classmethod
    def from_dict(cls,spec):
        data=dict(spec)
        for k in ['spatial_cells','time_steps_s','domain_factors','potential_root_tolerances_V']:
            if k in data:data[k]=tuple(data[k])
        return cls(**data)

    def validate(self):
        for seq in [self.spatial_cells,self.time_steps_s,self.domain_factors,self.potential_root_tolerances_V]:
            if not np.isfinite(np.asarray(seq,dtype=float)).all():raise ValueError('Numerical study levels must be finite')
        if len(self.spatial_cells)<3 or len(self.time_steps_s)<3:raise ValueError('At least three independent space and time levels required')
        if any(int(n)!=n or n<10 for n in self.spatial_cells) or any(b<=a for a,b in zip(self.spatial_cells,self.spatial_cells[1:])):raise ValueError('Spatial cells must be increasing integers')
        if any(dt<=0 for dt in self.time_steps_s) or any(b>=a for a,b in zip(self.time_steps_s,self.time_steps_s[1:])):raise ValueError('Time steps must be positive and decreasing')
        if self.spatial_dt_s<=0 or self.spatial_dt_s>min(self.time_steps_s):raise ValueError('Spatial study requires dt no larger than finest independent temporal dt')
        if len(self.domain_factors)<3 or self.domain_factors[0]!=1 or any(b<=a for a,b in zip(self.domain_factors,self.domain_factors[1:])):raise ValueError('Domain sweep needs three increasing factors beginning at 1')
        if len(self.potential_root_tolerances_V)<3 or any(x<=0 for x in self.potential_root_tolerances_V) or any(b>=a for a,b in zip(self.potential_root_tolerances_V,self.potential_root_tolerances_V[1:])):raise ValueError('Need three decreasing positive nonlinear tolerances')
        for k,v in asdict(self).items():
            if isinstance(v,(int,float)) and (not np.isfinite(v) or v<=0):raise ValueError('Policy thresholds must be finite and positive: '+k)
        if isinstance(self.cycle_index,bool) or int(self.cycle_index)!=self.cycle_index or self.cycle_index<1:raise ValueError('cycle_index must be a positive integer')
        if self.potential_coordinate not in ('potential_V','interface_potential_V'):raise ValueError('Choose applied or interfacial potential coordinate')


def certificate_status(path):
    p=Path(path)
    if not p.is_absolute():p=ROOT/p
    if not p.is_file():return {'passed':False,'reason':'Executed mandatory acceptance certificate is missing'}
    try:cert=json.loads(p.read_text())
    except (ValueError,OSError):return {'passed':False,'reason':'Invalid acceptance certificate'}
    if cert.get('source_sha256')!=source_hashes():return {'passed':False,'reason':'Acceptance certificate does not match current numerical source'}
    expected={f'A{i:02}' for i in range(1,21)}
    rows=cert.get('acceptance',{})
    if not expected.issubset(rows) or any(rows[x].get('status') not in ('PASSED','NOT_APPLICABLE') for x in expected):return {'passed':False,'reason':'Mandatory acceptance evidence missing or failed'}
    if any(rows[x].get('status')=='NOT_APPLICABLE' for x in expected-{'A15'}):return {'passed':False,'reason':'Only the unimplemented graded-mesh option may be not applicable'}
    return {'passed':True,'reason':'All executed mandatory acceptance IDs match the numerical source','certificate':str(p),'evidence_commit':cert.get('source_commit')}


def run_record(config,label,potential_key="potential_V",cycle_index=1):
    start=time.perf_counter();r=simulate(config);seconds=time.perf_counter()-start
    q,peaks=quantities(r,potential_key=potential_key,cycle_index=cycle_index)
    residuals={k:float(np.max(abs(r[k][1:]))) for k in ['bv_residual_scaled','linear_residual_scaled','face_residual_scaled','mass_balance_scaled','redox_charge_residual_scaled','iR_residual_V']}
    try:
        import resource,sys
        rss=int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)*(1 if sys.platform=='darwin' else 1024)
    except ImportError:rss=None
    count=config['numerics']['grid_points']*len(config['transport']['environments'])
    return {'label':label,'configuration':config,'physical_config_sha256':physical_hash(config),'configuration_sha256':hashlib.sha256(canonical(config).encode()).hexdigest(),'qois':q,'peaks':peaks,'residuals':residuals,'runtime_s':seconds,'result_storage_bytes':sum(v.nbytes for v in r.values() if isinstance(v,np.ndarray)),'process_peak_rss_bytes':rss,'memory_note':'RSS is cumulative process high-water mark, not isolated per-candidate allocation','deterministic_work_units':count*(len(r['time_s'])-1),'unknowns_per_species':count,'time_steps':len(r['time_s'])-1,'actual_dt_range_s':[float(np.diff(r['time_s']).min()),float(np.diff(r['time_s']).max())],'dx_m':config['cell']['diffusion_domain_um']*1e-6/config['numerics']['grid_points'],'roundoff_corrections':int(r['roundoff_correction_count'].sum()),'roundoff_inventory_added_mol':float(r['roundoff_correction_inventory_mol'].sum())},r


def persist_run(folder,record,result):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    (folder/'run.json').write_text(json.dumps(record,indent=2,allow_nan=False))
    with (folder/'cv.csv').open('w',newline='') as f:
        keys=[k for k,v in result.items() if isinstance(v,np.ndarray) and v.ndim==1 and len(v)==len(result['time_s']) and k not in ('profile_time_s','x_m')]
        w=csv.writer(f,lineterminator='\n');w.writerow(keys);w.writerows(zip(*(result[k] for k in keys)))
    np.savez_compressed(folder/'profiles.npz',x_m=result['x_m'],time_s=result['profile_time_s'],concentration_mol_m3=result['phase_profiles'],environment_names=np.asarray(result['phase_names']))


class VerificationRunner:
    def __init__(self,config,policy=None,output_dir=None):
        self.physics=FrozenPhysics.capture(config);self.policy=policy or VerificationPolicy();self.policy.validate();self.output=Path(output_dir) if output_dir else None
        self.records={};self.results={};self._cache={}

    def evaluate(self,c,label):
        key=canonical(c)
        if key in self._cache:
            old,r=self._cache[key];record=copy.deepcopy(old);record['label']=label;record['cached_execution_label']=old['label']
        else:
            record,r=run_record(c,label,self.policy.potential_coordinate,self.policy.cycle_index);self._cache[key]=(record,r)
        if record['physical_config_sha256']!=self.physics.hash:raise ValueError('Physics hash changed')
        self.records[label]=record;self.results[label]=r
        if self.output:persist_run(self.output/'runs'/label,record,r)
        return record,r

    def _study(self,labels,scales,kind):
        records=[self.records[k] for k in labels];results=[self.results[k] for k in labels];p=self.policy;out={}
        for q in records[0]['qois']:
            values=[r['qois'][q] for r in records]
            if any(v is None for v in values):est={'status':'INCONCLUSIVE','reason':'Unresolved peak or missing QOI','gci_absolute':None,'gci_relative':None}
            else:est=richardson(values,scales,p.order_relative_tolerance)
            if q.endswith('_potential_V'):limit=p.potential_tolerance_V;value=est.get('gci_absolute')
            elif q=='peak_separation_V':limit=p.separation_tolerance_V;value=est.get('gci_absolute')
            else:limit=p.current_spatial_gci if kind=='spatial' else p.temporal_fraction;value=est.get('gci_relative')
            est.update(values=values,acceptance_limit=limit,limit_kind='absolute_V' if q.endswith('_V') else 'relative',accepted=est['status']=='ASYMPTOTIC' and value is not None and value<=limit)
            out[q]=est
        curve=curve_gci(results,scales,p.order_relative_tolerance);curve['acceptance_limit']=p.curve_fraction if kind=='spatial' else p.temporal_fraction;curve['accepted']=curve['status']=='ASYMPTOTIC' and curve['gci_relative']<=curve['acceptance_limit']
        return {'labels':labels,'refinement_scales':scales,'qois':out,'full_curve':curve,'status':'VERIFIED' if all(x['accepted'] for x in out.values()) and curve['accepted'] else ('INCONCLUSIVE' if any(x['status']=='INCONCLUSIVE' for x in out.values()) or curve['status']=='INCONCLUSIVE' else 'CONDITIONAL')}

    def run(self):
        p=self.policy;base=json.loads(self.physics.serialized);L=base['cell']['diffusion_domain_um'];nf=max(p.spatial_cells);dt=p.spatial_dt_s
        report={'status':'INCONCLUSIVE','physical_config_sha256':self.physics.hash,'physical_configuration':base,'policy':asdict(p),'provenance':provenance(),'experimental_validation':'NOT_ASSESSED; no experimental targets used','warnings':[]}
        try:
            spatial=[]
            for n in p.spatial_cells:
                label=f'space_N{n}';self.evaluate(self.physics.configuration(n=n,dt=dt),label);spatial.append(label)
            temporal=[]
            for t in p.time_steps_s:
                label=f'time_dt{t:g}';self.evaluate(self.physics.configuration(n=nf,dt=t),label);temporal.append(label)
            report['spatial']=self._study(spatial,[L/n for n in p.spatial_cells],'spatial')
            report['temporal']=self._study(temporal,list(p.time_steps_s),'temporal')
            domains=[]
            for factor in p.domain_factors:
                n=int(round(nf*factor));length=L*n/nf
                if abs(n/nf-factor)>1e-12:raise ValueError('Domain factors must preserve the uniform near-electrode spacing exactly')
                label=f'domain_L{length:g}';record,r=self.evaluate(self.physics.configuration(n=n,dt=dt,domain_um=length),label);domains.append(label)
            report['domain']=self._differences(domains,p.domain_fraction,'Domain comparison holds dx fixed; no grid/domain confounding',accept_all=True)
            if effective_uncompensated_resistance(base)>0:
                nonlinear=[]
                for tol in p.potential_root_tolerances_V:
                    label=f'root_tol{tol:g}';self.evaluate(self.physics.configuration(n=nf,dt=dt,root_tol=tol),label);nonlinear.append(label)
                report['nonlinear']=self._differences(nonlinear,p.nonlinear_fraction,'Root-tolerance study; physics, grid, dt and domain fixed')
            else:report['nonlinear']={'status':'VERIFIED','reason':'NOT_APPLICABLE: Ru=0 fixes interface potential algebraically; BV face flux is eliminated exactly, with no nonlinear root to tighten','labels':[]}
            residual_fail=[]
            for label,record in self.records.items():
                r=record['residuals'];bad=[]
                for key in ['mass_balance_scaled','redox_charge_residual_scaled']:
                    if r[key]>p.conservation_tolerance:bad.append(key)
                for key in ['bv_residual_scaled','linear_residual_scaled','face_residual_scaled']:
                    if r[key]>p.equation_tolerance:bad.append(key)
                # Deliberately loose-tolerance diagnostic runs are not candidate/reference solves.
                if not label.startswith('root_tol') and r['iR_residual_V']>p.electrical_tolerance_V:bad.append('iR_residual_V')
                if record['peaks']['status']!='RESOLVED':bad.append('unresolved_peaks')
                if bad:residual_fail.append({'run':label,'issues':bad})
                if record['roundoff_corrections']:report['warnings'].append(f'{label}: {record["roundoff_corrections"]} explicitly recorded roundoff positivity corrections')
            report['residual_failures']=residual_fail
            statuses=[report[k]['status'] for k in ['spatial','temporal','domain','nonlinear']]
            discretization='FAILED' if any(any(i!='unresolved_peaks' for i in x['issues']) for x in residual_fail) else ('INCONCLUSIVE' if residual_fail or 'INCONCLUSIVE' in statuses else ('VERIFIED' if all(s=='VERIFIED' for s in statuses) else 'CONDITIONAL'))
            report['discretization_status']=discretization;gate=certificate_status(p.certificate_path);report['acceptance_gates']=gate
            report['status']=discretization if discretization!='VERIFIED' or gate['passed'] else 'CONDITIONAL'
            report['reference_run']=spatial[-1]
            report['reasons']=[] if report['status']=='VERIFIED' else [f'{k}: {report[k]["status"]}' for k in ['spatial','temporal','domain','nonlinear'] if report[k]['status']!='VERIFIED']+([] if gate['passed'] else [gate['reason']])+residual_fail
        except (ValueError,RuntimeError,KeyError) as exc:
            report.update(status='FAILED',discretization_status='FAILED',reasons=[str(exc)],acceptance_gates=certificate_status(p.certificate_path))
        report['runs']=self.records;report['runtime_s']=sum(r['runtime_s'] for r in self.records.values() if 'cached_execution_label' not in r)
        report['numerical_quality']={'status':'NUMERICALLY_VERIFIED' if report['status']=='VERIFIED' else report['status'],'experimental_accuracy':'NOT_VERIFIED','reason':'All numerical and executed acceptance gates required','qoi_policy':asdict(p)}
        if self.output:self.save(report)
        return report

    def _differences(self,labels,relative_limit,note,accept_all=False):
        reference=self.records[labels[-1]];rref=self.results[labels[-1]];comparisons=[]
        for label in labels[:-1]:
            record=self.records[label];row={'run':label,'full_curve_relative_L2':curve_difference(self.results[label],rref),'qois':{}};passing=row['full_curve_relative_L2']<=relative_limit
            for q,value in record['qois'].items():
                ref=reference['qois'][q]
                if value is None or ref is None:change=None;ok=False
                else:
                    change=abs(value-ref)
                    if q.endswith('_potential_V'):ok=change<=self.policy.potential_tolerance_V
                    elif q=='peak_separation_V':ok=change<=self.policy.separation_tolerance_V
                    else:change/=max(abs(ref),1e-300);ok=change<=relative_limit
                row['qois'][q]={'difference':change,'accepted':bool(ok)};passing=passing and ok
            row['accepted']=bool(passing);comparisons.append(row)
        # The base verification domain must also agree with the enlarged domain.
        # Loose exploratory root tolerances may fail; the final tight pair is assessed.
        accepted=bool(comparisons and (all(r['accepted'] for r in comparisons) if accept_all else comparisons[-1]['accepted']))
        return {'status':'VERIFIED' if accepted else 'CONDITIONAL','labels':labels,'comparisons':comparisons,'relative_limit':relative_limit,'reason':note,'assessment_pair':labels[-2:]}

    def save(self,report):
        self.output.mkdir(parents=True,exist_ok=True)
        (self.output/'verification_report.json').write_text(json.dumps(report,indent=2,allow_nan=False));(self.output/'numerical_quality.json').write_text(json.dumps(report['numerical_quality'],indent=2))
        with (self.output/'convergence.csv').open('w',newline='') as f:
            fields=['label','grid_cells','dt_s','domain_um','dx_m','runtime_s','result_storage_bytes','physical_hash']+list(next(iter(self.records.values()))['qois']) if self.records else ['label']
            w=csv.DictWriter(f,fieldnames=fields,lineterminator='\n');w.writeheader()
            for record in self.records.values():
                c=record['configuration'];w.writerow({'label':record['label'],'grid_cells':c['numerics']['grid_points'],'dt_s':c['numerics']['time_step_s'],'domain_um':c['cell']['diffusion_domain_um'],'dx_m':record['dx_m'],'runtime_s':record['runtime_s'],'result_storage_bytes':record['result_storage_bytes'],'physical_hash':record['physical_config_sha256'],**record['qois']})
        if 'spatial' not in report:return
        import matplotlib.pyplot as plt
        for key,xkey,xlabel in [('spatial','grid_points','Cells'),('temporal','time_step_s','Time step (s)'),('domain','diffusion_domain_um','Domain thickness (Âµm)')]:
            fig,axes=plt.subplots(1,2,figsize=(10,4));labels=report[key]['labels'];records=[self.records[s] for s in labels];x=[r['configuration']['numerics' if key!='domain' else 'cell'][xkey] for r in records]
            axes[0].plot(x,[r['qois']['anodic_peak_A'] for r in records],'o-');axes[0].set(xlabel=xlabel,ylabel='Anodic peak (A)')
            axes[1].plot(x,[r['qois']['peak_separation_V'] for r in records],'o-');axes[1].set(xlabel=xlabel,ylabel='Peak separation (V)')
            fig.suptitle(key+' convergence â€” '+report[key]['status']);fig.tight_layout();fig.savefig(self.output/(key+'_convergence.png'),dpi=150);plt.close(fig)
