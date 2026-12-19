"""Additional 480-cell checks after requested grids left >1mV peak differences.
No physical parameter is changed; the 240-cell conditional comparison is retained.
"""
import copy,csv,json,sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from electrochem.model import load_config,simulate,save_outputs,diagnostics
from scripts.audit_equations import metrics,physical_hash
OUT=ROOT/'results/peng_audit'


def main():
    rows=[]
    for name in 'ACE':
        base=load_config(ROOT/f'benchmarks/peng2021/case_{name}.json');cfg=copy.deepcopy(base);cfg['numerics']['grid_points']=480
        assert physical_hash(base)==physical_hash(cfg)
        r=simulate(cfg);save_outputs(r,OUT/f'cases/{name}/extended_N480',cfg)
        prior=np.genfromtxt(OUT/f'cases/{name}/finest/cv.csv',delimiter=',',names=True)
        a=diagnostics({'potential_V':prior['interface_potential_V'],'current_A':prior['current_A']},1e-10)
        b=diagnostics({'potential_V':r['interface_potential_V'],'current_A':r['current_A']},1e-10)
        relative=float(np.linalg.norm(prior['current_A']-r['current_A'])/np.linalg.norm(r['current_A']))
        delta=abs(a['peak_separation_V']-b['peak_separation_V'])
        rows.append({'case':name,'refinement':'240→480 at 0.05 s','relative_L2_current_change':relative,'interface_peak_separation_change_V':delta,'current_change_under_1_percent':relative<.01,'peak_separation_change_under_1mV':delta<=.001,'physical_config_sha256':physical_hash(cfg),'metrics_480':metrics(cfg,r)})
    (OUT/'extended_grid_assessment.json').write_text(json.dumps(rows,indent=2))
    with (OUT/'extended_grid_assessment.csv').open('w',newline='') as f:
        simple=[{k:v for k,v in row.items() if k!='metrics_480'} for row in rows];w=csv.DictWriter(f,fieldnames=list(simple[0]),lineterminator='\n');w.writeheader();w.writerows(simple)
    path=OUT/'execution_status.json';status=json.loads(path.read_text());status.update(additional_480_cell_runs=3,requested_grid_peak_changes_below_1mV_for_all_cases=False,extended_grid_peak_changes_below_1mV_for_all_cases=all(r['peak_separation_change_under_1mV'] for r in rows),extended_grid_current_changes_below_1_percent_for_all_cases=all(r['current_change_under_1_percent'] for r in rows),exact_grid_independence_claimed=False)
    path.write_text(json.dumps(status,indent=2))
    print(json.dumps(rows,indent=2))

if __name__=='__main__':main()
