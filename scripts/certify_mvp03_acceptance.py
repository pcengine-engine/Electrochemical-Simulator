"""Create acceptance certificate ONLY from actually executed pytest JUnit IDs.
Run the acceptance suite first; this tool does not execute or invent test outcomes.
"""
from pathlib import Path
import json,re,sys,xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from electrochem.verification import provenance,source_hashes


def main():
    source=ROOT/'reports/mvp03/acceptance_junit.xml';tree=ET.parse(source)
    criteria={}
    for line in (ROOT/'docs/MVP03_HANDOFF/ACCEPTANCE_TESTS.md').read_text().splitlines():
        cols=[c.strip() for c in line.strip('|').split('|')]
        if len(cols)>=3 and re.fullmatch('A[0-9]{2}',cols[0]):criteria[cols[0]]=cols[2]
    rows={}
    for test in tree.iter('testcase'):
        match=re.search(r'A\d{2}',test.attrib.get('name',''))
        if not match:continue
        key=match.group();failure=test.find('failure');error=test.find('error');skip=test.find('skipped')
        status='FAILED' if failure is not None or error is not None else ('NOT_APPLICABLE' if skip is not None else 'PASSED')
        rows[key]={'status':status,'command':'.venv/bin/python -m pytest tests/test_mvp03_acceptance.py::'+test.attrib['name']+' -q','input':'tests/test_mvp03_acceptance.py::'+test.attrib['name']+'; examples/mvp03_alpha.yaml or explicit analytic/synthetic fixture in that test','expected':criteria.get(key),'actual':{'pytest_status':status,'runtime_s':float(test.attrib.get('time',0)),'failure':failure.text if failure is not None else (error.text if error is not None else None),'skip_reason':skip.attrib.get('message') if skip is not None else None},'junit_artifact':str(source.relative_to(ROOT))}
    for key,row in rows.items():
        observed=ROOT/'reports/mvp03/acceptance_observations'/(key+'.json')
        row['actual_observations_artifact']=str(observed.relative_to(ROOT)) if observed.exists() else None
        if observed.exists():row['actual']['observations']=json.loads(observed.read_text())['observations']
    expected={f'A{i:02}' for i in range(1,21)}
    complete=expected.issubset(rows) and all(rows[k]['status']=='PASSED' for k in expected-{'A15'}) and rows.get('A15',{}).get('status') in ('PASSED','NOT_APPLICABLE')
    cert={**provenance(),'acceptance':rows,'all_mandatory_passed':complete,'conditional_graded_mesh':'A15 may be not applicable only because graded mesh is not implemented; never silently replaced by area or uniform substitution','original_regression_log':'reports/mvp03/regression_tests.txt'}
    (ROOT/'reports/mvp03/acceptance_results.json').write_text(json.dumps(cert,indent=2))
    print(f'Executed IDs: {len(rows)}/20; mandatory gates passed: {complete}')
    return 0 if complete else 1

if __name__=='__main__':raise SystemExit(main())
