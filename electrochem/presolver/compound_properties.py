"""General, context-bound compound and solution proposals with an SQLite cache."""

import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import URLError

from ..constitutive import F
from .chemical_lookup import _get, cache_path, identify
from . import solution_properties as sp


VERSION = 'compound-property-profile.v4'
DESCRIPTORS = 'Title,MolecularFormula,Charge,SMILES,InChIKey,MolecularWeight,Volume3D,XLogP,TPSA,HBondDonorCount,HBondAcceptorCount,RotatableBondCount'
CONTEXT = ('solvent', 'electrolyte', 'material', 'reference', 'temperature', 'oxidized', 'reduced', 'ph', 'buffer', 'scan',
           'redoxDirection', 'electrolyteConcentration', 'viscosity', 'radius', 'conductivity', 'redoxFreeEnergy',
           'redD', 'oxD', 'formal')
OBSERVATIONS = Path(__file__).with_name('electrochemical_observations.json')
CONCENTRATION_UNITS = {'M': 1000, 'mM': 1, 'uM': .001, 'mol/m3': 1}
DIFFUSION_UNITS = {'m2/s': 1, 'cm2/s': 1e-4}
MODEL = 'PHYSIMESH exploratory CV proposal'
REFERENCE_COUPLES = {'fc/fc+': ('pubchem:7611', 'oxidation', 'https://doi.org/10.1351/pac198456040461')}


def _record(value, evidence, locator, method, limitations=()):
    return dict(value=value, evidence=evidence, locator=locator, method=method,
                uncertainty='unknown', limitations=list(limitations))


def _descriptors(cid):
    response = _get(f'cid/{cid}/property/{DESCRIPTORS}/JSON')
    if not response:
        return {}
    row = response['PropertyTable']['Properties'][0]
    if row['CID'] != cid:
        raise ValueError('Unexpected PubChem descriptor identity')
    return {key: row[key] for key in DESCRIPTORS.split(',') if key in row}


def _descriptor_data(identity, path):
    chemical_id = identity['canonical_id']
    with closing(sqlite3.connect(path, timeout=5)) as db, db:
        saved = db.execute('SELECT data,retrieved_at FROM compound_properties WHERE chemical_id=?', (chemical_id,)).fetchone()
    if saved:
        data = json.loads(saved[0])
        if 'MolecularFormula' in data or not chemical_id.startswith('pubchem:'):
            return data, saved[1], False
    retrieved = datetime.now(timezone.utc).isoformat()
    try:
        data = _descriptors(int(chemical_id.split(':')[1])) if chemical_id.startswith('pubchem:') else {}
        chemical = sp.thermo_chemical(identity, 298.15)
        if chemical is not None:
            data.setdefault('MolecularWeight', chemical.MW)
            data.setdefault('MolecularFormula', chemical.formula)
            data.setdefault('SMILES', chemical.smiles)
        if data:
            with closing(sqlite3.connect(path, timeout=5)) as db, db:
                db.execute('INSERT INTO compound_properties VALUES (?,?,?) ON CONFLICT(chemical_id) DO UPDATE SET data=excluded.data,retrieved_at=excluded.retrieved_at',
                           (chemical_id, json.dumps(data), retrieved))
        return data, retrieved if data else None, False
    except (URLError, OSError, ValueError, KeyError, TypeError, IndexError):
        return (json.loads(saved[0]), saved[1], True) if saved else ({}, None, True)


def _resolve(query, path):
    match = identify(query, database=path)
    if match['status'] == 'EXACT_MATCH' and len(match['candidates']) == 1:
        identity = match['candidates'][0]
        data, retrieved, failed = _descriptor_data(identity, path)
        identity = {**identity, 'smiles': identity.get('smiles') or data.get('SMILES'),
                    'inchikey': identity.get('inchikey') or data.get('InChIKey')}
        return identity, data, retrieved, failed
    return None, {}, None, match['status'] == 'LOOKUP_UNAVAILABLE'


def _observation(chemical_id, solvent, salt, concentration, context, direction, temperature, ox, red):
    """Match individual literature observations by identity and conditions."""
    for observation in json.loads(OBSERVATIONS.read_text(encoding='utf-8')):
        if (observation['chemical_id'] == chemical_id and observation['solvent'] == sp.normalize(solvent)
                and observation['electrolyte'] == sp.normalize(salt) and concentration == observation['electrolyte_concentration_mol_m3']
                and {'gc': 'glassy carbon'}.get(sp.normalize(context['material']), sp.normalize(context['material'] or 'glassy carbon')) == sp.normalize(observation['material'])
                and {'fc+/fc': 'fc/fc+', 'ferrocene/ferrocenium': 'fc/fc+'}.get(sp.normalize(context['reference']), sp.normalize(context['reference'] or 'Fc/Fc+')) == sp.normalize(observation['reference'])
                and direction == observation['direction'] and temperature == observation['temperature_K']
                and ox == observation['oxidized_concentration_mol_m3'] and red == observation['reduced_concentration_mol_m3']
                and not context['ph'] and not context['buffer']):
            return observation
    return None


def _pair(identity, chemical_id, direction, observation):
    atoms = dict(identity.get('atoms') or ()) or sp.formula_atoms(identity.get('formula', ''))
    charge = identity.get('charge')
    if not atoms or type(charge) is not int:
        return None
    stem = chemical_id.replace(':', '_').replace('-', '_')
    charges = [charge + 1, charge] if direction == 'oxidation' else [charge, charge - 1]
    pair = {'oxidized': stem + '_oxidized', 'reduced': stem + '_reduced', 'charges': charges,
            'atoms': atoms, 'name': f"{identity['name']} · charge {charges[0]:+d}/{charges[1]:+d}",
            'locator': identity['locator'], 'direction': direction, 'evidence': 'assumed'}
    if observation:
        pair.update(observation['pair'], locator=observation['source'], evidence='literature')
    return pair


def properties(chemical_id, context, *, database=None):
    if not re.fullmatch(r'(?:pubchem:[1-9]\d*|cas:\d{2,7}-\d{2}-\d)', chemical_id):
        raise ValueError('A PubChem or CAS compound identity is required')
    if set(context) - set(CONTEXT) or any(not isinstance(value, str) or len(value) > 256 for value in context.values()):
        raise ValueError('Invalid property context')
    context = {key: context.get(key, '').strip() for key in CONTEXT}
    # Preserve unit case: M and mM represent different concentrations.
    key = json.dumps(context, sort_keys=True)
    path = Path(database) if database is not None else cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=5)) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS compound_properties (chemical_id TEXT PRIMARY KEY, data TEXT NOT NULL, retrieved_at TEXT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS simulation_property_profiles (chemical_id TEXT, context TEXT, version TEXT, data TEXT NOT NULL, PRIMARY KEY(chemical_id,context,version))')
        saved = db.execute('SELECT data FROM simulation_property_profiles WHERE chemical_id=? AND context=? AND version=?', (chemical_id,key,VERSION)).fetchone()
        if saved:
            return {**json.loads(saved[0]), 'source': 'sqlite_cache'}
    identity, descriptors, retrieved, failed = _resolve(chemical_id, path)
    if identity is None:
        raise ValueError('The selected molecular identity is not available. Repeat chemical recognition.')
    notes = []
    temperature = sp.positive(sp.quantity(context['temperature'] or '298.15 K', {'K': 1}))
    if not temperature:
        temperature = 298.15
        notes.append('The entered temperature is invalid; estimates use the editable room-temperature starting assumption.')
    solvent_name = context['solvent'] or 'acetonitrile'
    solvent_name = sp.SOLVENT_ALIASES.get(sp.normalize(solvent_name), solvent_name)
    water = sp.normalize(solvent_name) == 'water'
    electrolyte_text = context['electrolyte'] or ('0.1 M KCl' if water else '0.1 M TBAPF6')
    electrolyte_name, concentration = sp.electrolyte_input(electrolyte_text, context['electrolyteConcentration'])
    concentration = concentration or 100.0
    solvent_identity, _, _, solvent_failed = _resolve(solvent_name, path)
    electrolyte_identity, electrolyte_descriptors, _, electrolyte_failed = _resolve(electrolyte_name, path)
    if solvent_identity:
        water = solvent_identity['canonical_id'] == 'pubchem:962'
    solvent = sp.solvent_data(solvent_identity, temperature) if solvent_identity else {}
    fields = {field: _record(value, 'assumed', MODEL, 'Editable experimental setup suggestion') for field, value in {
        'solvent': solvent_name, 'electrolyte': electrolyte_text, 'electrolyteConcentration': f'{concentration:.8g} mol/m3',
        'material': 'glassy carbon', 'reference': 'Ag/AgCl' if water else 'Fc/Fc+', 'temperature': '298.15 K',
        'area': '0.07065 cm2', 'diameter': '3 mm', 'scan': '50 mV/s', 'alpha': '0.5'}.items()}
    if not solvent_identity:
        notes.append('Solvent identity could not be resolved uniquely. Review the solvent and viscosity inputs.')
    if not electrolyte_identity:
        notes.append('Electrolyte identity could not be resolved uniquely; conductivity may remain unresolved.')
    viscosity = sp.positive(sp.quantity(context['viscosity'], {'Pas': 1, 'mPas': .001, 'cP': .001}))
    if viscosity:
        notes.append('Using the manually entered solution viscosity for recalculation; confirm it applies to the current solvent, electrolyte and temperature.')
    if not viscosity:
        aqueous = sp.aqueous_viscosity(solvent, electrolyte_identity, concentration, temperature) if electrolyte_identity else None
        viscosity = aqueous or solvent.get('viscosity_Pa_s')
        if viscosity:
            fields['viscosity'] = _record(f'{viscosity:.8g} Pa s', 'estimated', sp.LALIBERTE if aqueous else sp.THERMO,
                'Laliberte single aqueous electrolyte correlation' if aqueous else f"Pure-solvent viscosity at {temperature:g} K ({solvent.get('method')})",
                ['Solution composition approximation; measured solution viscosity preferred'] if aqueous else ['Pure-solvent proxy; electrolyte effects omitted'])
        else:
            viscosity = .001
            fields['viscosity'] = _record('0.001 Pa s', 'assumed', MODEL, 'Hypothetical viscosity starting value; no applicable liquid data found')
    radius = sp.positive(sp.quantity(context['radius'], {'m': 1, 'nm': 1e-9, 'Å': 1e-10}))
    if not radius:
        radius, method, locator = sp.molecule_radius(identity, descriptors, temperature)
        if radius:
            fields['radius'] = _record(f'{radius*1e9:.8g} nm', 'estimated', locator, method,
                                       ['Geometric/equivalent radius is a hydrodynamic proxy; solvation is omitted'])
        else:
            radius = .3e-9
            fields['radius'] = _record('0.3 nm', 'assumed', MODEL, 'Hypothetical radius starting value; molecular size unavailable')
    diffusion = sp.diffusivity(temperature, viscosity, radius)
    direction = context['redoxDirection'] or ('reduction' if identity.get('charge', 0) > 0 else 'oxidation')
    if direction not in ('oxidation', 'reduction'):
        raise ValueError('Redox direction must be oxidation or reduction')
    fields['redoxDirection'] = _record(direction, 'assumed', MODEL, 'Editable one-electron charge-state direction')
    fields['oxidized'] = _record('1 mM' if direction == 'reduction' else '0 mM', 'assumed', MODEL, 'Starting concentration of the identified species')
    fields['reduced'] = _record('1 mM' if direction == 'oxidation' else '0 mM', 'assumed', MODEL, 'Starting concentration of the identified species')
    ox = sp.quantity(context['oxidized'] or fields['oxidized']['value'], CONCENTRATION_UNITS)
    red = sp.quantity(context['reduced'] or fields['reduced']['value'], CONCENTRATION_UNITS)
    observation = _observation(chemical_id, solvent_name, electrolyte_name, concentration, context, direction, temperature, ox, red)
    reference = REFERENCE_COUPLES.get(sp.normalize(context['reference'] or fields['reference']['value']))
    same_reference = bool(reference and reference[:2] == (chemical_id, direction))
    pair = _pair(identity, chemical_id, direction, observation)
    if same_reference and pair:
        pair.update(locator=reference[2], evidence='literature')
    if observation:
        for name, item in observation['measurements'].items():
            fields[name] = _record(item['value'], 'literature', observation['source'], item['method'], item.get('limitations', ()))
        notes.append('Condition-matched literature observations were retrieved; temperature is an adopted room-temperature assumption.')
    elif same_reference:
        notes.append('The selected compound is the selected reference redox couple; zero potential is defined by that relative scale.')
    else:
        notes.append('The electron-only redox pair is a hypothetical, editable direction; its chemical stability and electrochemical activity require confirmation.')
    primary, companion = ('redD', 'oxD') if direction == 'oxidation' else ('oxD', 'redD')
    if diffusion and (primary not in fields or context['viscosity'] or context['radius']):
        fields[primary] = _record(f'{diffusion:.8g} m2/s', 'estimated', sp.STOKES,
                                  'Stokes–Einstein estimate of the identified species using solution viscosity and effective radius',
                                  ['Dilute spherical tracer approximation; solvation and ion interactions uncertain'])
    manual_primary = sp.positive(sp.quantity(context[primary], DIFFUSION_UNITS))
    manual_companion = sp.positive(sp.quantity(context[companion], DIFFUSION_UNITS))
    primary_diffusion = manual_primary or sp.positive(sp.quantity(fields.get(primary, {}).get('value', ''), DIFFUSION_UNITS))
    if manual_companion and not manual_primary and fields.get(primary, {}).get('evidence') != 'literature':
        fields[primary] = _record(f'{manual_companion:.8g} m2/s', 'assumed', sp.STOKES, 'Equal-diffusivity estimate from the manually supplied counterpart')
        primary_diffusion = manual_companion
    if primary_diffusion:
        other = fields[primary]['value'] if not manual_primary and primary in fields else f'{primary_diffusion:.8g} m2/s'
        fields[companion] = _record(other, 'assumed', sp.STOKES, 'Equal-radius and equal-diffusivity approximation',
                                    ['Counterpart diffusivity requires independent evidence'])
    formal = sp.quantity(context['formal'], {'V': 1, 'mV': 1e-3})
    energy = sp.quantity(context['redoxFreeEnergy'], {'J/mol': 1, 'kJ/mol': 1000})
    if energy is not None:
        fields['formal'] = _record(f'{-energy/F:.8g} V', 'estimated', MODEL, 'E = -ΔG/F for the declared one-electron reduction relative to the stated reference',
                                    ['Input free energy and reference are user declarations'])
    elif same_reference:
        fields['formal'] = _record('0 V', 'literature', reference[2], 'Zero relative potential of the reference redox couple by definition')
    elif 'formal' not in fields:
        fields['formal'] = _record('0 V', 'assumed', MODEL, 'Hypothetical potential starting value; no applicable redox potential or reaction free energy available')
        if formal is None:
            notes.append('The 0 V formal-potential starting value is a placeholder, not a compound-specific prediction. Replace it with applicable evidence or a reference-specific reaction free energy.')
    if formal is None:
        formal = sp.quantity(fields['formal']['value'], {'V': 1, 'mV': .001})
    if formal is not None:
        offsets = (-.27, .28) if direction == 'oxidation' else (.27, -.28)
        for field, offset in zip(('start', 'vertex'), offsets):
            fields[field] = _record(f'{formal+offset:.8g} V', 'assumed', MODEL, 'Editable waveform relative to the selected formal potential', ['Electrolyte stability window not established'])
    kinetic = sp.kinetic_proxy(temperature, primary_diffusion or diffusion, radius, solvent.get('dielectric_constant'), solvent.get('refractive_index'))
    if 'kinetic' not in fields or context['viscosity'] or context['radius']:
        scan_rate = sp.positive(sp.quantity(context['scan'] or fields['scan']['value'], {'V/s': 1, 'mV/s': .001})) or .05
        slow_diffusion = min(value for value in (manual_primary, manual_companion, primary_diffusion or diffusion) if value is not None)
        # Keep a declared exploratory starting value below the default CV time-step
        # kinetic scale. The unqualified Marcus screening result is never overwritten.
        candidate = kinetic['rate_m_s'] if kinetic else 1e-4
        starter = sp.exploratory_kinetic_start(candidate, slow_diffusion, temperature, scan_rate)
        if starter < candidate:
            fields['kinetic'] = _record(f'{starter:.8g} m/s', 'assumed', MODEL,
                'Editable exploratory kinetic starting value chosen for the automatic CV time-step scale',
                ['The raw screening value is retained separately; this starting value is a numerical scenario, not a measured rate constant.'])
            notes.append('The raw kinetic screening rate exceeds the suggested CV resolution. A lower exploratory starting value is provided separately; it is editable.')
            if kinetic:
                kinetic['simulation_start_m_s'] = starter
                kinetic['simulation_start_reason'] = 'Exploratory time-step-compatible starting value; not a replacement prediction.'
        elif kinetic:
            fields['kinetic'] = _record(f"{kinetic['rate_m_s']:.8g} m/s", 'estimated', kinetic['source'], kinetic['method'], kinetic['limitations'])
        else:
            fields['kinetic'] = _record('1e-4 m/s', 'assumed', MODEL, 'Hypothetical kinetic starting value; no applicable source or screening inputs')
    electrolyte = sp.electrolyte_conductivity(electrolyte_identity, electrolyte_descriptors, concentration, temperature, viscosity) if electrolyte_identity else None
    if electrolyte:
        fields['conductivity'] = _record(f"{electrolyte['conductivity_S_m']:.8g} S/m", 'estimated', sp.NE, electrolyte['method'], electrolyte['limitations'])
    else:
        notes.append('Conductivity is unresolved without an explicitly charged electrolyte structure or a user measurement.')
    manual_conductivity=sp.positive(sp.quantity(context['conductivity'], {'S/m': 1, 'mS/cm': .1}))
    screening = {'temperature_K': temperature, 'viscosity_Pa_s': viscosity, 'radius_m': radius,
                 'diffusivity_m2_s': diffusion, 'solvent': solvent, 'solvent_identity': solvent_identity,
                 'electrolyte_identity': electrolyte_identity, 'electrolyte_concentration_mol_m3': concentration,
                 'electrolyte_screening': electrolyte, 'kinetic_screening': kinetic,
                 'conductivity_S_m': manual_conductivity or (electrolyte or {}).get('conductivity_S_m'),
                 'conductivity_used_in_solver': False, 'evidence': 'estimated'}
    effective = {field: context.get(field) or item['value'] for field, item in fields.items()}
    output = {'chemical_id': chemical_id, 'context': {**context, **effective}, 'pair': pair, 'fields': fields, 'notes': notes,
              'descriptors': descriptors, 'descriptor_locator': identity['locator'], 'descriptor_retrieved_at': retrieved,
              'screening': screening, 'version': VERSION}
    if not (failed or solvent_failed or electrolyte_failed):
        with closing(sqlite3.connect(path, timeout=5)) as db, db:
            db.execute('INSERT OR IGNORE INTO simulation_property_profiles VALUES (?,?,?,?)', (chemical_id,key,VERSION,json.dumps(output, allow_nan=False)))
    return {**output, 'source': 'retrieval'}
