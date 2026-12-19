"""Fit on whole scan rates and score predictions on a separate rate."""

import copy
import csv
import io
import json
import math
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np

from ..inference import joint_fit, matched_current, read_cv
from ..model import effective_uncompensated_resistance, load_config, simulate, validate
from ..peaks import extract_peaks


CV_COLUMNS = ('time_s', 'potential_V', 'current_A')
ERROR_LIMITS = ('waveform_rmse_A', 'peak_current_error_A', 'peak_potential_error_V')


def read_scan_csv(payload):
    """Read a measurement or blank and report missing cells as invalid input."""
    try:
        return read_cv(io.BytesIO(payload))
    except TypeError as exc:
        raise ValueError('CSV requires numeric time_s,potential_V,current_A columns') from exc


def scan_rates(datasets):
    return sorted({float(item['config']['cv']['scan_rate_V_s']) for item in datasets})


def _shared_config(config):
    fixed = copy.deepcopy(config)
    fixed.pop('name', None)
    fixed['cv'].pop('scan_rate_V_s')
    return fixed


def _require_complete_scan(data, config):
    cv = config['cv']
    rate = float(cv['scan_rate_V_s'])
    span = abs(cv['vertex_V'] - cv['start_V']) + abs(cv['end_V'] - cv['vertex_V'])
    duration = span * cv.get('cycles', 1) / rate
    tolerance = 1e-4 / rate  # Match the existing 0.1 mV waveform-alignment tolerance.
    time = data['time_s']
    if abs(time[0]) > tolerance or abs(time[-1] - duration) > tolerance:
        raise ValueError('Scans must cover the complete configured waveform with time zero at its start')


def _peak_errors(data, measured_peaks, predicted):
    predicted_peaks = extract_peaks({**data, 'current_A': predicted})
    peaks = {}
    for branch in ('cathodic', 'anodic'):
        measured, model = measured_peaks[branch], predicted_peaks[branch]
        comparable = measured['resolved'] and model['resolved']
        peaks[branch] = {
            'measured': measured,
            'predicted': model,
            'peak_current_error_A': abs(model['current_A'] - measured['current_A']) if comparable else None,
            'peak_potential_error_V': abs(model['potential_V'] - measured['potential_V']) if comparable else None,
        }
    return peaks


def _score(data, observed, measured_peaks, predicted, limits):
    residual = predicted - observed
    metrics = {
        'waveform_rmse_A': float(np.sqrt(np.mean(residual ** 2))),
        'waveform_mae_A': float(np.mean(abs(residual))),
    }
    peaks = _peak_errors(data, measured_peaks, predicted)
    checks = {'waveform_rmse_A': metrics['waveform_rmse_A'] <= limits['waveform_rmse_A']} if limits else {}
    if limits:
        for branch, peak in peaks.items():
            for key in ERROR_LIMITS[1:]:
                checks[f'{branch}_{key}'] = peak[key] <= limits[key] if peak[key] is not None else None
    return {
        'metrics': metrics,
        'peaks': peaks,
        'checks': checks,
        'trace': {
            'time_s': data['time_s'].tolist(),
            'potential_V': data['potential_V'].tolist(),
            'observed_A': observed.tolist(),
            'predicted_A': predicted.tolist(),
            'residual_A': residual.tolist(),
        },
    }


def _replicate_variability(holdout):
    if len(holdout) < 2:
        return None
    traces = [scan['trace'] for scan in holdout]
    start = max(trace['time_s'][0] for trace in traces)
    end = min(trace['time_s'][-1] for trace in traces)
    times = np.unique(np.concatenate([trace['time_s'] for trace in traces]))
    times = times[(times >= start) & (times <= end)]
    if len(times) < 2:
        return None
    observed = [np.interp(times, trace['time_s'], trace['observed_A']) for trace in traces]
    return {
        'replicate_count': len(traces),
        'time_s': times.tolist(),
        'mean_A': np.mean(observed, axis=0).tolist(),
        'sample_sd_A': np.std(observed, axis=0, ddof=1).tolist(),
    }


def validate_heldout(datasets, holdout_scan_rate_V_s, *, limits=None, data_origin='unspecified'):
    """Withhold every scan at the specified rate. Fit only k0 and EC loss."""
    if data_origin not in ('experimental', 'synthetic', 'unspecified'):
        raise ValueError('Data origin must be experimental, synthetic, or unspecified')
    if limits is not None and (
        not isinstance(limits, dict) or set(limits) != set(ERROR_LIMITS)
        or any(type(value) not in (int, float) or not math.isfinite(value) or value <= 0 for value in limits.values())
    ):
        raise ValueError('Specify positive finite limits for waveform RMSE, peak current and peak potential')
    for item in datasets:
        validate(item['config'])
        _require_complete_scan(item['data'], item['config'])
    rates = scan_rates(datasets)
    if isinstance(holdout_scan_rate_V_s, bool) or len(rates) < 3 or holdout_scan_rate_V_s not in rates:
        raise ValueError('Choose one of at least three distinct scan rates to hold out')
    fixed = _shared_config(datasets[0]['config'])
    if any(_shared_config(item['config']) != fixed for item in datasets[1:]):
        raise ValueError('Use the same experiment configuration for all scans, varying only scan rate')
    blank_corrected = datasets[0].get('blank') is not None
    if any((item.get('blank') is not None) != blank_corrected for item in datasets):
        raise ValueError('Supply matched blanks for every scan, or compare raw currents for every scan')

    training, heldout = [], []
    for index, item in enumerate(datasets):
        rate = float(item['config']['cv']['scan_rate_V_s'])
        (heldout if rate == holdout_scan_rate_V_s else training).append(index)

    # Validate observation geometry before fitting. Held-out currents never enter the optimizer.
    observations = []
    for index in heldout:
        item = datasets[index]
        config, data = item['config'], item['data']
        observed = matched_current(data, config, item.get('blank'))
        if blank_corrected and effective_uncompensated_resistance(config) * max(abs(data['current_A'])) > 1e-4:
            raise ValueError('Blank-subtracted prediction requires negligible iR (<0.1 mV)')
        # Peak extraction uses one selected cycle. Require a reversal on the measured grid.
        measured_peaks = extract_peaks({**data, 'current_A': observed})
        observations.append((observed, measured_peaks))

    fit = joint_fit([datasets[index] for index in training])
    # Reuse the fitter's effective configuration, including its blank correction.
    prediction_config = copy.deepcopy(fit['datasets'][0]['config'])
    prediction_config['cv']['scan_rate_V_s'] = holdout_scan_rate_V_s
    simulation = simulate(prediction_config)
    scored = []
    for index, (observed, measured_peaks) in zip(heldout, observations):
        item = datasets[index]
        data = item['data']
        predicted = np.interp(data['time_s'], simulation['time_s'], simulation['current_A'])
        scored.append({
            'scan_index': index,
            'label': item.get('label', f'Scan {index + 1}'),
            **_score(data, observed, measured_peaks, predicted, limits),
        })
    checks = [check for scan in scored for check in scan['checks'].values()]
    if not fit['success'] or fit['identifiability_warning']:
        status = 'FIT_UNRELIABLE'
    elif limits is None:
        status = 'UNSCORED'
    elif False in checks:
        status = 'OUTSIDE_LIMITS'
    elif None in checks:
        status = 'INCONCLUSIVE'
    else:
        status = 'WITHIN_LIMITS'
    return {
        'schema_version': 1,
        'status': status,
        'data_origin': data_origin,
        'scope': 'Held-out scan-rate comparison for the supplied experiment only',
        'current_basis': 'matched_blank_corrected' if blank_corrected else 'raw',
        'peak_scope': 'First CV cycle, predicted and observed on the measured sample times',
        'training_scan_rates_V_s': scan_rates([datasets[index] for index in training]),
        'training_scan_indices': training,
        'holdout_scan_rate_V_s': float(holdout_scan_rate_V_s),
        'acceptance_limits': limits,
        'fit': fit,
        'prediction_configuration': prediction_config,
        'holdout': scored,
        'replicate_variability': _replicate_variability(scored),
    }


def _trace_csv(trace):
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow(trace)
    writer.writerows(zip(*trace.values()))
    return stream.getvalue()


def _raw_csv(item, data_key, bytes_key):
    if bytes_key in item:
        return item[bytes_key]
    return _trace_csv({key: item[data_key][key] for key in CV_COLUMNS})


def load_experiment(path):
    """Read the held-out manifest and its input files relative to the manifest."""
    path = Path(path)
    manifest = json.loads(path.read_text(encoding='utf-8'))
    datasets = []
    for row in manifest['datasets']:
        item = {'config': load_config(path.parent / row['config']), 'label': row.get('label', row['csv'])}
        item['csv_bytes'] = (path.parent / row['csv']).read_bytes()
        item['data'] = read_scan_csv(item['csv_bytes'])
        if row.get('blank'):
            item['blank_bytes'] = (path.parent / row['blank']).read_bytes()
            item['blank'] = read_scan_csv(item['blank_bytes'])
        if 'noise_sigma_A' in row:
            item['noise_sigma_A'] = row['noise_sigma_A']
        datasets.append(item)
    return datasets, {
        'holdout_scan_rate_V_s': manifest['holdout_scan_rate_V_s'],
        'limits': manifest.get('limits'),
        'data_origin': manifest.get('data_origin', 'unspecified'),
    }


def heldout_bundle(report, datasets):
    """Export the report, original input CSVs and a replayable CLI manifest."""
    stream = io.BytesIO()
    manifest = {
        'data_origin': report['data_origin'],
        'holdout_scan_rate_V_s': report['holdout_scan_rate_V_s'],
        'limits': report['acceptance_limits'],
        'datasets': [],
    }
    with ZipFile(stream, 'w', ZIP_DEFLATED) as archive:
        for index, item in enumerate(datasets):
            stem = f'inputs/scan_{index + 1:03}'
            row = {'label': item.get('label', f'Scan {index + 1}'), 'config': f'{stem}.json', 'csv': f'{stem}.csv'}
            archive.writestr(row['config'], json.dumps(item['config'], indent=2, allow_nan=False))
            archive.writestr(row['csv'], _raw_csv(item, 'data', 'csv_bytes'))
            if item.get('blank') is not None:
                row['blank'] = f'{stem}_blank.csv'
                archive.writestr(row['blank'], _raw_csv(item, 'blank', 'blank_bytes'))
            if 'noise_sigma_A' in item:
                row['noise_sigma_A'] = item['noise_sigma_A']
            manifest['datasets'].append(row)
        archive.writestr('experiment.json', json.dumps(manifest, indent=2, allow_nan=False))
        archive.writestr('report.json', json.dumps(report, indent=2, allow_nan=False))
        for scan in report['holdout']:
            archive.writestr(f"holdout/scan_{scan['scan_index'] + 1:03}.csv", _trace_csv(scan['trace']))
    return stream.getvalue()
