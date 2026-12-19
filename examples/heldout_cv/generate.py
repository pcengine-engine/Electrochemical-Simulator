"""Generate the deterministic synthetic planar CV reference and matched blanks."""

import copy
import csv
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from electrochem.model import load_config, simulate


OUTPUT = Path(__file__).resolve().parent
SEED = 20261210
NOISE_A = 2e-9
TRUE_K0_M_S = 2e-5
TRUE_LOSS_S = .08


def write_cv(path, time, potential, current):
    with path.open('w', newline='', encoding='utf-8') as file:
        writer = csv.writer(file, lineterminator='\n')
        writer.writerow(('time_s', 'potential_V', 'current_A'))
        writer.writerows(zip(time, potential, current))


def main():
    rng = np.random.default_rng(SEED)
    base = load_config(ROOT / 'examples' / 'conventional.yaml')
    base['name'] = 'Synthetic planar reference'
    base['cv'].update(start_V=.35, end_V=.35, vertex_V=-.35)
    base['redox']['formal_potential_V'] = 0.
    base['numerics'].update(grid_points=48, time_step_s=.05)
    base['electrode']['electron_transfer_k0_m_s'] = 1e-5
    base['electrolyte']['chemical_loss_rate_s'] = .03

    # These illustrative acceptance limits are fixed before fitting the example.
    manifest = {
        'data_origin': 'synthetic',
        'holdout_scan_rate_V_s': .1,
        'limits': {
            'waveform_rmse_A': 20e-9,
            'peak_current_error_A': 50e-9,
            'peak_potential_error_V': .012,
        },
        'datasets': [],
    }
    for rate, label in ((.05, '50 mV/s'), (.15, '150 mV/s'), (.1, '100 mV/s · A'), (.1, '100 mV/s · B')):
        guess = copy.deepcopy(base)
        guess['cv']['scan_rate_V_s'] = rate
        truth = copy.deepcopy(guess)
        truth['electrode']['electron_transfer_k0_m_s'] = TRUE_K0_M_S
        truth['electrolyte']['chemical_loss_rate_s'] = TRUE_LOSS_S
        result = simulate(truth)
        time, potential = result['time_s'], result['potential_V']
        background = 1.5e-7 * np.gradient(potential, time) + 2e-8 * potential
        current = result['current_A'] + background + rng.normal(0, NOISE_A, len(time))

        stem = f'scan_{len(manifest["datasets"]) + 1:02}'
        row = {'label': label, 'config': f'{stem}.json', 'csv': f'{stem}.csv', 'blank': f'{stem}_blank.csv', 'noise_sigma_A': NOISE_A}
        (OUTPUT / row['config']).write_text(json.dumps(guess, indent=2) + '\n', encoding='utf-8')
        write_cv(OUTPUT / row['csv'], time, potential, current)
        write_cv(OUTPUT / row['blank'], time, potential, background)
        manifest['datasets'].append(row)
    (OUTPUT / 'experiment.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
