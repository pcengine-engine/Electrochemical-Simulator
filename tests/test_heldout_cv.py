import copy
import io
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

import numpy as np
import pytest

from electrochem.orchestration.heldout_cv import heldout_bundle, load_experiment, read_scan_csv, validate_heldout


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / 'examples' / 'heldout_cv' / 'experiment.json'


def test_incomplete_scan_row_reports_invalid_csv():
    rows = ['time_s,potential_V,current_A', *(f'{row},0,0' for row in range(9)), '9,0']
    with pytest.raises(ValueError, match='numeric time_s,potential_V,current_A'):
        read_scan_csv('\n'.join(rows).encode())


@pytest.fixture(scope='module')
def example():
    datasets, options = load_experiment(EXAMPLE)
    return datasets, options, validate_heldout(datasets, **options)


def test_reference_predicts_every_replicate_at_the_heldout_rate(example):
    _, _, result = example
    assert result['status'] == 'WITHIN_LIMITS'
    assert result['data_origin'] == 'synthetic'
    assert result['training_scan_rates_V_s'] == [.05, .15]
    assert result['holdout_scan_rate_V_s'] == .10
    assert result['training_scan_indices'] == [0, 1]
    assert [scan['scan_index'] for scan in result['holdout']] == [2, 3]
    assert result['fit']['k0_m_s'] == pytest.approx(2e-5, rel=.01)
    assert result['fit']['loss_rate_s'] == pytest.approx(.08, rel=.01)
    assert result['current_basis'] == 'matched_blank_corrected'
    assert result['replicate_variability']['replicate_count'] == 2
    assert np.mean(result['replicate_variability']['sample_sd_A']) > 0
    assert all(all(scan['checks'].values()) for scan in result['holdout'])


def test_heldout_currents_cannot_influence_the_fit(example):
    datasets, options, baseline = example
    edited = copy.deepcopy(datasets)
    edited[2]['data']['current_A'] += 2e-6
    changed = validate_heldout(edited, **options)
    assert changed['status'] == 'OUTSIDE_LIMITS'
    assert changed['fit'] == baseline['fit']
    assert changed['holdout'][0]['trace']['predicted_A'] == baseline['holdout'][0]['trace']['predicted_A']
    assert not changed['holdout'][0]['checks']['waveform_rmse_A']


def test_missing_peak_and_unscored_report_never_pass(example):
    datasets, options, _ = example
    assert validate_heldout(datasets, **{**options, 'limits': None})['status'] == 'UNSCORED'
    edited = copy.deepcopy(datasets)
    edited[2]['data']['current_A'] = edited[2]['blank']['current_A'].copy()
    inconclusive = validate_heldout(edited, **{**options, 'limits': dict.fromkeys(options['limits'], 1.)})
    assert inconclusive['status'] == 'INCONCLUSIVE'
    assert inconclusive['holdout'][0]['peaks']['cathodic']['peak_potential_error_V'] is None


@pytest.mark.parametrize('problem, message', [
    ('two_rates', 'at least three'),
    ('condition', 'same experiment configuration'),
    ('unmatched_blank', 'matched blanks for every scan'),
    ('partial', 'complete configured waveform'),
])
def test_rejects_invalid_split_inputs(example, problem, message):
    datasets, options, _ = example
    edited = copy.deepcopy(datasets)
    if problem == 'two_rates':
        del edited[1]
    elif problem == 'condition':
        edited[-1]['config']['electrolyte']['temperature_K'] += 10
    elif problem == 'unmatched_blank':
        del edited[-1]['blank']
    else:
        edited[-1]['data'] = {key: value[2:] for key, value in edited[-1]['data'].items()}
    with pytest.raises(ValueError, match=message):
        validate_heldout(edited, **options)


def test_export_replays_from_its_manifest_and_keeps_input_bytes(example, tmp_path):
    datasets, _, result = example
    with ZipFile(io.BytesIO(heldout_bundle(result, datasets))) as archive:
        assert archive.read('inputs/scan_003.csv') == datasets[2]['csv_bytes']
        assert archive.read('inputs/scan_003_blank.csv') == datasets[2]['blank_bytes']
        assert 'holdout/scan_003.csv' in archive.namelist()
        archive.extractall(tmp_path)
    report_path = tmp_path / 'replayed.json'
    process = subprocess.run(
        [sys.executable, 'inference_cli.py', 'held-out', str(tmp_path / 'experiment.json'), '--out', str(report_path)],
        cwd=ROOT, text=True, capture_output=True,
    )
    assert process.returncode == 0, process.stderr
    assert json.loads(report_path.read_text()) == result
