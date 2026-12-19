"""Execute the unresolved 480→960-cell check for case A, without refitting."""
import copy,csv,json,sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from electrochem.model import load_config,simulate,save_outputs,diagnostics
from scripts.audit_equations import metrics,physical_hash
OUT=ROOT/'results/peng_audit'


def main():
    base=load_config(ROOT/'benchmarks/peng2021/case_A.json');cfg=copy.deepcopy(base);cfg['numerics']['grid_points']=960
    assert physical_hash(cfg)==physical_hash(base)
    r=simulate(cfg);save_outputs(r,OUT/'cases/A/extended_N960',cfg)
    old=np.genfromtxt(OUT/'cases/A/extended_N480/cv.csv',delimiter=',',names=True)
    a=diagnostics({'potential_V':old['interface_potential_V'],'current_A':old['current_A']},1e-10);b=diagnostics({'potential_V':r['interface_potential_V'],'current_A':r['current_A']},1e-10)
    relative=float(np.linalg.norm(old['current_A']-r['current_A'])/np.linalg.norm(r['current_A']));delta=abs(a['peak_separation_V']-b['peak_separation_V'])
    row={'case':'A','refinement':'480→960 at 0.05 s','relative_L2_current_change':relative,'interface_peak_separation_change_V':delta,'current_change_under_1_percent':relative<.01,'peak_separation_change_under_1mV':delta<=.001,'physical_config_sha256':physical_hash(cfg),'metrics_480':None,'metrics_960':metrics(cfg,r)}
    path=OUT/'extended_grid_assessment.json';rows=json.loads(path.read_text());rows.append(row);path.write_text(json.dumps(rows,indent=2))
    simple=[{k:v for k,v in x.items() if not k.startswith('metrics_')} for x in rows]
    with (OUT/'extended_grid_assessment.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(simple[0]),lineterminator='\n');w.writeheader();w.writerows(simple)
    statusfile=OUT/'execution_status.json';status=json.loads(statusfile.read_text());latest={x['case']:x for x in rows};status.update(additional_960_cell_runs=1,latest_successive_grid_current_changes_below_1_percent_for_all_cases=all(x['current_change_under_1_percent'] for x in latest.values()),latest_successive_grid_peak_changes_below_1mV_for_all_cases=all(x['peak_separation_change_under_1mV'] for x in latest.values()))
    statusfile.write_text(json.dumps(status,indent=2));print(json.dumps(row,indent=2))

if __name__=='__main__':main()
