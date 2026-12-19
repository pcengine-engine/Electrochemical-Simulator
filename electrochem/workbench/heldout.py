"""Streamlit controls and plots for the held-out CV workflow."""

import hashlib
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from electrochem.orchestration.heldout_cv import heldout_bundle, load_experiment, scan_rates, validate_heldout
from qualification_workflow import configuration_digest


EXAMPLE = Path(__file__).resolve().parents[2] / 'examples' / 'heldout_cv' / 'experiment.json'
STATUS = {
    'WITHIN_LIMITS': 'All held-out errors are within the supplied limits.',
    'OUTSIDE_LIMITS': 'At least one held-out error exceeds its limit.',
    'FIT_UNRELIABLE': 'The fit did not converge reliably or the parameters were poorly identified.',
    'INCONCLUSIVE': 'At least one peak could not be compared.',
    'UNSCORED': 'Prediction complete. No acceptance limits were supplied.',
}


def _error_limits():
    if not st.checkbox('Score against acceptance limits', key='heldout_use_limits'):
        return None, True
    rmse = st.number_input('Maximum waveform RMSE (µA)', min_value=0.0, value=None, format='%.6g', key='heldout_rmse')
    current = st.number_input('Maximum peak current error (µA)', min_value=0.0, value=None, format='%.6g', key='heldout_current')
    potential = st.number_input('Maximum peak potential error (mV)', min_value=0.0, value=None, format='%.6g', key='heldout_potential')
    if any(value is None or value <= 0 for value in (rmse, current, potential)):
        st.caption('Enter a positive value for each limit before running.')
        return None, False
    return {'waveform_rmse_A': rmse * 1e-6, 'peak_current_error_A': current * 1e-6, 'peak_potential_error_V': potential * 1e-3}, True


def _signature(datasets, options):
    inputs = []
    for scan in datasets:
        inputs.append({
            'label': scan['label'],
            'config': scan['config'],
            'noise_sigma_A': scan.get('noise_sigma_A'),
            'scan_sha256': hashlib.sha256(scan['csv_bytes']).hexdigest(),
            'blank_sha256': hashlib.sha256(scan['blank_bytes']).hexdigest() if 'blank_bytes' in scan else None,
        })
    return configuration_digest({'inputs': inputs, 'options': options})


def _plots(scan):
    frame = pd.DataFrame(scan['trace'])
    frame['Observed'] = frame['observed_A'] * 1e6
    frame['Predicted'] = frame['predicted_A'] * 1e6
    frame['Residual (µA)'] = frame['residual_A'] * 1e6
    series = ['Observed', 'Predicted']
    overlay = (
        alt.Chart(frame)
        .transform_fold(series, as_=['Series', 'Current (µA)'])
        .mark_line(strokeWidth=2.4)
        .encode(
            x=alt.X('potential_V:Q', title='Applied potential (V)', scale=alt.Scale(zero=False)),
            y=alt.Y('Current (µA):Q'),
            order=alt.Order('time_s:Q'),
            color=alt.Color('Series:N', scale=alt.Scale(domain=series, range=['#147a71', '#75523a']),
                            legend=alt.Legend(title=None, orient='top', direction='horizontal')),
            strokeDash=alt.StrokeDash('Series:N', scale=alt.Scale(domain=series, range=[[1, 0], [6, 3]]), legend=None),
            tooltip=['Series:N', alt.Tooltip('time_s:Q', title='Time (s)', format='.3f'),
                     alt.Tooltip('potential_V:Q', title='Potential (V)', format='.4f'),
                     alt.Tooltip('Current (µA):Q', format='.4f')],
        )
        .properties(height=310)
    )
    st.altair_chart(overlay, use_container_width=True)
    st.line_chart(frame, x='time_s', y='Residual (µA)', x_label='Time (s)', color='#75523a', height=190)


def _results(report, archive):
    if report['data_origin'] == 'synthetic':
        st.caption('Synthetic data. The result demonstrates the validation workflow.')
    st.write(STATUS[report['status']])
    fit = report['fit']
    rates = ', '.join(f'{rate:g}' for rate in report['training_scan_rates_V_s'])
    st.caption(f"Fit at {rates} V/s · k₀ {fit['k0_m_s']:.4g} m/s · EC loss {fit['loss_rate_s']:.4g} s⁻¹")
    st.caption('Matched-blank-corrected current' if report['current_basis'] == 'matched_blank_corrected' else 'Raw current')
    scans = report['holdout']
    index = 0
    if len(scans) > 1:
        index = st.selectbox('Held-out scan to inspect', list(range(len(scans))), format_func=lambda i: scans[i]['label'])
    scan = scans[index]
    limits = report['acceptance_limits']
    metrics = [('Waveform RMSE (µA)', 'waveform_rmse_A', scan['metrics']['waveform_rmse_A'], 1e6)]
    for branch, peaks in scan['peaks'].items():
        metrics.extend([
            (f'{branch.title()} current (µA)', 'peak_current_error_A', peaks['peak_current_error_A'], 1e6),
            (f'{branch.title()} potential (mV)', 'peak_potential_error_V', peaks['peak_potential_error_V'], 1e3),
        ])
    rows = []
    for metric, key, error, scale in metrics:
        row = {'Metric': metric, 'Error': f'{error * scale:.4g}' if error is not None else 'Unresolved'}
        if limits:
            row['Limit'] = f'{limits[key] * scale:g}'
        rows.append(row)
    st.dataframe(rows, hide_index=True)
    _plots(scan)
    variability = report['replicate_variability']
    if variability:
        st.caption(f"Observed current variability across {variability['replicate_count']} held-out scans")
        st.line_chart(
            {'Time (s)': variability['time_s'], 'Sample SD (µA)': [value * 1e6 for value in variability['sample_sd_A']]},
            x='Time (s)', height=165, color='#147a71',
        )
    st.download_button('Download validation bundle', archive, 'physimesh_heldout_cv.zip', 'application/zip')


def render_heldout(datasets, *, example=False, uploads_valid=True):
    if example:
        datasets, options = load_experiment(EXAMPLE)
        rates = scan_rates(datasets)
        rate = options['holdout_scan_rate_V_s']
        st.caption(f"Synthetic reference · Holding out {rate:g} V/s · {len(datasets)} scans across {len(rates)} rates")
        ready = True
    else:
        rates = scan_rates(datasets)
        ready = uploads_valid and len(rates) >= 3
        st.caption('Upload scans at three or more rates. All scans at the selected rate are reserved for prediction scoring.')
        rate = st.selectbox('Hold out scan rate (V/s)', rates, index=None, disabled=not ready, key='heldout_rate')
        origin = st.selectbox('Data origin', ['Unspecified', 'Experimental', 'Synthetic'], key='heldout_origin')
        limits, valid_limits = _error_limits()
        options = {'holdout_scan_rate_V_s': rate, 'limits': limits, 'data_origin': origin.lower()}
        ready = ready and rate is not None and valid_limits
    signature = _signature(datasets, options) if ready else None
    if st.button('Run held-out validation', disabled=not ready, key='heldout_run'):
        st.session_state.pop('heldout_result', None)
        try:
            with st.spinner('Fitting training scans and predicting the held-out rate…'):
                report = validate_heldout(datasets, **options)
                st.session_state.heldout_result = signature, report, heldout_bundle(report, datasets)
        except (ValueError, RuntimeError, ArithmeticError) as exc:
            st.error(str(exc))
    state = st.session_state.get('heldout_result')
    if state and state[0] == signature:
        _results(state[1], state[2])
