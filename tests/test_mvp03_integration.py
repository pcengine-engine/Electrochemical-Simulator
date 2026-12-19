import pytest
"""Final integration evidence; run after the acceptance certificate/reference job."""
import json,subprocess,sys
from pathlib import Path
import numpy as np
from electrochem.verification import source_hashes
ROOT=Path(__file__).resolve().parents[1]


def test_verified_reference_and_actual_optimiser():
    report=json.loads((ROOT/'reports/mvp03/verified_reference/verification_report.json').read_text())
    assert report['status']=='VERIFIED' and report['acceptance_gates']['passed']
    assert report['provenance']['source_sha256']==source_hashes()
    for key in ['spatial','temporal','domain','nonlinear']:assert report[key]['status']=='VERIFIED'
    domain=[report['runs'][label]['dx_m'] for label in report['domain']['labels']]
    assert np.allclose(domain,domain[0],rtol=0,atol=1e-18)
    opt=json.loads((ROOT/'reports/mvp03/optimisation/optimisation_report.json').read_text());selection=opt['selection']
    assert opt['status']=='VERIFIED'
    assert selection['deterministic_work_units']==min(r['deterministic_work_units'] for r in opt['candidates'] if r['accepted'])
    assert json.loads((ROOT/'reports/mvp03/optimisation/determinism_check.json').read_text())['stable_under_candidate_permutation']
    refused=json.loads((ROOT/'reports/mvp03/optimisation_refusal/optimisation_report.json').read_text())
    assert refused['selection'] is None and refused['status']=='INCONCLUSIVE'
    assert 'Graded' in refused['candidates'][1]['reason']
    assert json.loads((ROOT/'reports/mvp03/nonlinear_tolerance_demo/study.json').read_text())['status']=='VERIFIED'


def test_cli_forward_and_visible_invalid_config(tmp_path):
    good=subprocess.run([sys.executable,'verify.py','simulate','--out',str(tmp_path/'good')],cwd=ROOT,capture_output=True,text=True)
    assert good.returncode==0,good.stdout+good.stderr
    assert json.loads((tmp_path/'good/numerical_quality.json').read_text())['status']=='UNVERIFIED'
    invalid=json.loads((ROOT/'reports/mvp03/verified_reference/physical.json').read_text()) if (ROOT/'reports/mvp03/verified_reference/physical.json').exists() else json.loads((ROOT/'reports/mvp03/verified_reference/verification_report.json').read_text())['physical_configuration']
    del invalid['transport']['environments'][0]['diffusion_oxidized_m2_s'];path=tmp_path/'invalid.json';path.write_text(json.dumps(invalid))
    bad=subprocess.run([sys.executable,'verify.py','verify','--config',str(path),'--out',str(tmp_path/'bad')],cwd=ROOT,capture_output=True,text=True)
    assert bad.returncode==1
    failed=json.loads((tmp_path/'bad/verification_report.json').read_text());assert failed['status']=='FAILED' and 'Missing' in failed['reason']


def test_alpha_ui_preserves_unverified_forward_label():
    AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
    at=AppTest.from_file(str(ROOT/'app.py'),default_timeout=60).run()
    next(s for s in at.selectbox if s.label=='Example').select('MVP 0.3 Alpha planar reference')
    next(b for b in at.button if b.label=='Load example').click().run()
    assert not at.exception
    assert next(s for s in at.selectbox if s.label=='Initial redox state').value=='oxidized'
    next(b for b in at.button if b.label=='Run scientific CV simulation').click().run()
    assert not at.exception
    import zipfile,io
    with zipfile.ZipFile(io.BytesIO(at.session_state['run'][2])) as z:
        assert json.loads(z.read('numerical_quality.json'))['status']=='UNVERIFIED'
        assert json.loads(z.read('manifest.json'))['software_version']=='0.3.0a2'
