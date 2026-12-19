"""Stretch prototype: deterministic local differences and scan-rate screening.

Perturbed physics is deliberately UNVERIFIED, not inherited from nominal proof.
No experimental targets, probability bands or experiment-design ranking are used.
"""
import copy,csv,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from electrochem.model import simulate
from electrochem.peaks import quantities
from electrochem.verification import certificate_status,persist_run,run_record


def main():
    folder=ROOT/'reports/mvp03/optimisation';opt=json.loads((folder/'optimisation_report.json').read_text())
    if opt['status']!='VERIFIED' or not certificate_status('reports/mvp03/acceptance_results.json')['passed']:raise ValueError('Core numerical gates must pass before running stretch prototypes')
    c=opt['selection']['configuration'];out=ROOT/'reports/mvp03/prototypes';rows=[]
    base=quantities(simulate(c))[0]['cathodic_peak_A']
    for parameter in ['k0','diffusion']:
        for fraction in [.01,.005]:
            values=[]
            for sign in [-1,1]:
                cfg=copy.deepcopy(c)
                if parameter=='k0':theta=cfg['electrode']['electron_transfer_k0_m_s'];cfg['electrode']['electron_transfer_k0_m_s']*=1+sign*fraction
                else:
                    theta=cfg['transport']['environments'][0]['diffusion_oxidized_m2_s']
                    for p in cfg['transport']['environments']:
                        for species in ['oxidized','reduced']:p['diffusion_'+species+'_m2_s']*=1+sign*fraction
                record,r=run_record(cfg,f'{parameter}_{fraction}_{sign}');record['numerical_quality']='UNVERIFIED_PERTURBED_PHYSICS';persist_run(out/'sensitivity_runs'/record['label'],record,r);values.append(record['qois']['cathodic_peak_A'])
            derivative=(values[1]-values[0])/(2*fraction*theta)
            rows.append({'parameter':parameter,'relative_step':fraction,'central_difference_peak_current_derivative':derivative,'normalised_sensitivity':derivative*theta/base,'status':'PROTOTYPE; perturbed cases are not independently verified'})
    (out/'sensitivity.json').write_text(json.dumps({'status':'PROTOTYPE_NOT_UNCERTAINTY_ANALYSIS','results':rows},indent=2))
    scans=[]
    for rate in [.05,.1,.2]:
        cfg=copy.deepcopy(c);cfg['cv']['scan_rate_V_s']=rate;record,r=run_record(cfg,f'scan_{rate}');record['numerical_quality']='UNVERIFIED_AT_NEW_SCAN_RATE';persist_run(out/'scan_runs'/record['label'],record,r)
        scans.append({'scan_rate_V_s':rate,**record['qois'],'status':'FORWARD_SCREEN_ONLY; no optimum experiment or numerical verification claimed'})
    (out/'scan_rate_comparison.json').write_text(json.dumps({'status':'PROTOTYPE_NOT_EXPERIMENT_DESIGN','results':scans},indent=2))
    print('Stretch prototypes executed; perturbed outputs explicitly UNVERIFIED.')

if __name__=='__main__':main()
