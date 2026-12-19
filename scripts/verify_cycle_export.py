"""Export a genuinely verified third-cycle reference and check diagnostic scopes."""
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
from qualification_workflow import forward_export
from electrochem.verification import source_hashes
ROOT=Path(__file__).resolve().parents[1];C=ROOT/'reports/mvp03_alpha/complete_verification'

def main():
    report=json.loads((C/'literature_runs/ME2_100mV_s/verification_report.json').read_text())
    assert report['status']=='VERIFIED' and report['provenance']['source_sha256']==source_hashes()
    record=report['runs'][report['reference_run']];c=record['configuration']
    quality={'status':'NUMERICALLY_VERIFIED','analysis_cycle_index':3,'verification_policy':report['policy'],'scope':'Exact independently verified N960 third-cycle literature reference; no optimisation or experimental validation implied','experimental_accuracy':'NOT_VALIDATED'}
    forward_export(c,C/'verified_cycle3_export',quality)
    generic=json.loads((C/'verified_cycle3_export/generic_diagnostics.json').read_text());metric=json.loads((C/'verified_cycle3_export/qualification_cycle_metrics.json').read_text())
    assert generic['cycle_index']==1 and generic['analysis_scope']=='generic_first_cycle_discrete_extrema'
    assert metric['cycle_index']==3 and metric['analysis_scope']=='qualification_selected_cycle'
    assert all(np.isclose(v,record['qois'][k],rtol=1e-11,atol=1e-20) for k,v in metric['qois'].items())
    result={'status':'PASSED','generic_cycle':1,'generic_method':generic['method'],'qualification_cycle':3,'qualification_method':metric['method'],'selected_cycle_metrics_match_fresh_independently_verified_reference':True,'experimental_validation':'NOT_ESTABLISHED'}
    (C/'third_cycle_export_check.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
if __name__=='__main__':main()
