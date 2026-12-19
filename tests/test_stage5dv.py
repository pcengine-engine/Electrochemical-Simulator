"""Synthetic extended qualification; no experimental inference."""
import os,json
from pathlib import Path
import numpy as np
import pytest
from test_stage5d import fixture,p
from electrochem.extensions.network_cv import run_network
from electrochem.general_cv import Basis,value
from electrochem.model import F,R,diffusion_matrix

OUT=Path(os.environ.get('STAGE5DV_OUTPUT','/tmp/stage5dv_raw'))
def make(top='chain',k=.01,n=60,dt=.02,L=.0006):
    q=fixture(True,n,dt,L); a,b=q.pairs[0].species; c=q.pairs[1].species[1]
    for s,z,d,conc in zip((a,b,c),(3,2,0),(1e-9,.7e-9,1.3e-9),(1.,.2,.1)):
        s.charge=z; s.diffusivity=p('D',d,'m2/s'); s.initial_concentration=p('C',conc,'mol/m3',Basis.ENVIRONMENT)
    edges={'chain':[(a,b),(b,c)],'fork':[(a,b),(a,c)],'merge':[(a,c),(b,c)]}[top]
    for pair,(x,y) in zip(q.pairs,edges):
        pair.species=[x,y]; pair.reaction.stoichiometry={x.species_id:-1,y.species_id:1}; pair.reaction.electrons=x.charge-y.charge; pair.reaction.rate_constant=p('k',k,'m/s')
    return q

def audit(q,o):
    pairs = q.pairs
    species = {s.species_id: s for pair in pairs for s in pair.species}
    ids = o['species_ids']
    S = o['stoichiometry']
    r = o['reaction_flux_mol_m2_s']
    J = r @ S.T
    steps = np.diff(o['time_s'])
    profiles = o.get('profiles_mol_m3')
    sf = o['surface_mol_m3']
    A = value(pairs[0].area, 'm2')
    n = pairs[0].grid_points
    dx = value(pairs[0].length, 'm') / n
    D = np.array([value(species[i].diffusivity, 'm2/s') for i in ids])
    z = np.array([species[i].charge for i in ids])
    ns = np.array([pair.reaction.electrons for pair in pairs])
    T = value(pairs[0].temperature, 'K')
    if profiles is None:
        initial = [value(species[i].initial_concentration, 'mol/m3', Basis.ENVIRONMENT) for i in ids]
        previous = np.repeat(np.array(initial)[:, None], n, axis=1)
        inv = o['inventory_mol']
        min_bulk = o['min_bulk_mol_m3']
    else:
        previous = profiles[0]
        inv = profiles.sum(axis=2) * A * dx
        min_bulk = profiles.min()
    initial_inventory = previous.sum(axis=1) * A * dx
    scale = initial_inventory.sum()
    ext = np.vstack([np.zeros(len(ns)), np.cumsum(A * r[1:] * steps[:, None], axis=0)])
    charge = -F * ext * ns
    currents = -F * A * r * ns
    total = currents.sum(axis=1)
    integrated = np.r_[0, np.cumsum(total[1:] * steps)]
    ionic = F * ((inv - initial_inventory) @ z)
    cs = F * scale * max(ns)
    metrics = {
        'inventory': float(np.max(abs(inv - initial_inventory - ext @ S.T)) / scale),
        'reaction_charge': float(np.max(abs(charge - o['reaction_charge_C'])) / cs),
        'total_charge': float(np.max(abs(integrated - o['faradaic_charge_C'])) / cs),
        'ionic': float(np.max(abs(integrated - ionic)) / cs),
        'min_bulk': float(min_bulk),
        'min_surface': float(sf.min()),
        'condition': 0.,
        'boundary_residual': 0.,
        'face_residual': 0.,
        'transport_residual': 0.,
    }
    np.testing.assert_array_equal(J, o['species_flux_mol_m2_s'])
    np.testing.assert_array_equal(total, o['current_A'])
    np.testing.assert_allclose(currents, o['reaction_current_A'], rtol=1e-12, atol=1e-15)

    cache = {}
    for i, h in enumerate(steps, 1):
        if h not in cache:
            src = np.zeros(n)
            src[0] = h / dx
            lu = [diffusion_matrix(d, dx, h, n) for d in D]
            cache[h] = lu, np.array([l.solve(src) for l in lu])
        lu, response = cache[h]
        base = np.array([l.solve(v) for l, v in zip(lu, previous)])
        H = response[:, 0] + dx / (2 * D)
        B = np.zeros((len(ns), len(ids)))
        m = []
        for j, pair in enumerate(pairs):
            rx = pair.reaction
            eta = ns[j] * F / (R * T) * (o['potential_V'][i] - value(rx.potential, 'V'))
            alpha = value(rx.transfer_coefficient, '1')
            logk = np.log(value(rx.rate_constant, 'm/s'))
            u, v = logk - alpha * eta, logk + (1 - alpha) * eta
            m.append(max(0, u, v))
            B[j] = np.where(S[:, j] == -1, np.exp(u - m[-1]), np.where(S[:, j] == 1, -np.exp(v - m[-1]), 0))
        M = np.diag(np.exp(-np.array(m))) - B @ (H[:, None] * S)
        rhs = B @ base[:, 0]
        metrics['condition'] = max(metrics['condition'], float(np.linalg.cond(M)))
        metrics['boundary_residual'] = max(metrics['boundary_residual'], float(np.max(abs(M @ r[i] - rhs)) / max(1, np.max(abs(rhs)))))
        metrics['face_residual'] = max(metrics['face_residual'], float(np.max(abs(sf[i] - base[:, 0] - H * J[i]))))
        reconstructed = base + response * J[i, :, None]
        if profiles is None:
            # Replay each bulk state from the emitted fluxes and check the saved inventory and final profile.
            replayed_inventory = reconstructed.sum(axis=1) * A * dx
            metrics['inventory'] = max(metrics['inventory'], float(np.max(abs(replayed_inventory - inv[i])) / scale))
            previous = reconstructed
        else:
            previous = profiles[i]
            metrics['transport_residual'] = max(metrics['transport_residual'], float(np.max(abs(previous - reconstructed))))
    if profiles is None:
        metrics['transport_residual'] = float(np.max(abs(previous - o['final_profile_mol_m3'])))
    assert max(metrics[x] for x in ('inventory','reaction_charge','total_charge','ionic'))<1e-7
    assert metrics['min_bulk']>=0 and metrics['min_surface']>=0 and metrics['condition']<=1e12 and metrics['boundary_residual']<=1e-10 and max(metrics['face_residual'],metrics['transport_residual'])<1e-9
    return metrics

def save(name,q,o):
    metrics = audit(q, o)
    record = {'config': json.loads(q.to_json()), 'metrics': metrics}
    if 'startup_step_s' in o:
        record['startup_step_s'] = o['startup_step_s']
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f'{name}.json').write_text(json.dumps(record, indent=2))
    np.savez_compressed(OUT / f'{name}.npz', **{k: v for k, v in o.items() if isinstance(v, np.ndarray)})
    return metrics

@pytest.mark.parametrize('top',['chain','fork','merge'])
@pytest.mark.parametrize('k',[1e-6,.01,1.])
def test_topology(top,k):
    q=make(top,k); o=run_network(q); save(f'{top}_{k}',q,o)
    q.pairs.reverse(); mapping={i:'renamed_'+i for i in o['species_ids']}; seen=set()
    for pair in q.pairs:
        pair.reaction.reaction_id='renamed_'+pair.reaction.reaction_id; pair.reaction.stoichiometry={mapping[i]:v for i,v in pair.reaction.stoichiometry.items()}
        for s in pair.species:
            if id(s) not in seen: seen.add(id(s)); s.species_id=mapping[s.species_id]
        pair.species.reverse()
    b=run_network(q); save(f'{top}_{k}_permuted',q,b); idx=[b['species_ids'].index(mapping[i]) for i in o['species_ids']]
    for key in ('profiles_mol_m3','surface_mol_m3','inventory_mol','species_flux_mol_m2_s'): np.testing.assert_allclose(o[key],b[key][:,idx],rtol=1e-8,atol=1e-12)
    for key in ('reaction_current_A','reaction_flux_mol_m2_s','reaction_charge_C','reaction_extent_mol'): np.testing.assert_allclose(o[key],b[key][:,::-1],rtol=1e-8,atol=1e-12)
    np.testing.assert_allclose(o['current_A'],b['current_A'],rtol=1e-8,atol=1e-13)

@pytest.mark.parametrize('top',['chain','fork','merge'])
def test_equilibrium(top):
    q=make(top); E=.248
    for pair in q.pairs:
        pair.reaction.potential=p('E',E,'V')
        for s in pair.species:s.initial_concentration=p('C',1.,'mol/m3',Basis.ENVIRONMENT)
    o=run_network(q); save(top+'_eq',q,o); assert max(abs(o['reaction_flux_mol_m2_s'][1]))<1e-14

def test_slow_limit():
    q=make(k=1e-20); o=run_network(q); save('slow_limit',q,o); assert max(abs(o['current_A']))<1e-15

@pytest.mark.parametrize('axis',['mesh','time','domain'])
def test_refinement(axis):
    configs = {
        'mesh': [(n, .005, .0006, None) for n in (1024, 2048, 4096)],
        # Refine the first 100 ms and the rest of the waveform together.
        'time': [(240, dt, .0006, startup) for dt, startup in ((.020, 50e-6), (.010, 25e-6), (.005, 12.5e-6))],
        'domain': [(n, .01, length, None) for n, length in ((120, .0003), (240, .0006), (480, .0012))],
    }[axis]
    runs = []
    for index, (n, dt, length, startup_step) in enumerate(configs):
        q = make('fork', .01, n, dt, length)
        result = run_network(q, bounded=axis != 'domain', startup_step=startup_step)
        save(f'{axis}_{index}', q, result)
        runs.append(result)

    comparison_times = runs[0]['time_s']
    current_traces = [np.column_stack((run['reaction_current_A'], run['current_A'])) for run in runs]
    results = []
    for index, label in enumerate([*runs[0]['reaction_ids'], 'total']):
        currents = [trace[:, index] for trace in current_traces]
        sampled = [np.interp(comparison_times, run['time_s'], current) for run, current in zip(runs, currents)]
        waveform_error = [float(np.linalg.norm(fine - coarse) / np.linalg.norm(fine)) for coarse, fine in zip(sampled, sampled[1:])]
        # Check both extrema on each native trace, including any finer startup samples.
        peak_error = max(abs(extreme(currents[-1]) - extreme(currents[-2])) / max(abs(extreme(currents[-1])), 1e-12) for extreme in (min, max))
        results.append({'current': label, 'l2': waveform_error, 'peak_relative': float(peak_error)})
    (OUT / f'{axis}_comparison.json').write_text(json.dumps(results, indent=2))
    for result in results:
        coarse_error, fine_error = result['l2']
        assert fine_error < .01 and result['peak_relative'] < .01, result
        assert fine_error < coarse_error or fine_error < 1e-10, result
