import sqlite3
from unittest.mock import patch

import pytest

from electrochem.presolver.compound_properties import properties
from electrochem.presolver import solution_properties as sp


def _identity(cid, name, formula, charge=0, smiles='CCO'):
    return {'canonical_id': f'pubchem:{cid}', 'name': name, 'formula': formula, 'charge': charge,
            'smiles': smiles, 'locator': f'https://pubchem.ncbi.nlm.nih.gov/compound/{cid}'}


IDENTITIES = {
    'pubchem:2724126': _identity(2724126, 'TEMPO', 'C9H18NO'),
    'pubchem:180': _identity(180, 'Acetone', 'C3H6O', smiles='CC(=O)C'),
    'pubchem:7611': _identity(7611, 'Ferrocene', 'C10H10Fe'),
    'acetonitrile': _identity(6342, 'Acetonitrile', 'C2H3N'),
    'water': _identity(962, 'Water', 'H2O', smiles='O'),
    'tetrabutylammonium hexafluorophosphate': _identity(518851, 'TBAPF6', 'C16H36F6NP'),
    'potassium chloride': _identity(4873, 'Potassium chloride', 'ClK', smiles='[K+].[Cl-]'),
}


@pytest.fixture
def provider(monkeypatch):
    def recognize(query, **kwargs):
        match = IDENTITIES.get(query)
        return {'status': 'EXACT_MATCH' if match else 'NOT_FOUND', 'candidates': [match] if match else []}
    monkeypatch.setattr('electrochem.presolver.compound_properties.identify', recognize)
    monkeypatch.setattr('electrochem.presolver.compound_properties._descriptors', lambda cid: {'MolecularFormula': 'C2H6O', 'MolecularWeight': 120, 'Volume3D': 100})
    monkeypatch.setattr(sp, 'thermo_chemical', lambda *args: None)
    monkeypatch.setattr(sp, 'solvent_data', lambda identity, temperature: {
        'viscosity_Pa_s': .001 if identity['name'] == 'Water' else .00035,
        'dielectric_constant': 40, 'refractive_index': 1.34, 'source': 'mock solvent correlation', 'method': 'mock',
        'CAS': '7732-18-5' if identity['name'] == 'Water' else '75-05-8'})
    monkeypatch.setattr(sp, 'aqueous_viscosity', lambda *args: None)
    monkeypatch.setattr(sp, 'electrolyte_conductivity', lambda *args: {'conductivity_S_m': 1.5, 'ions': [], 'method': 'mock', 'limitations': []})


def test_generalized_profile_and_context_cache(tmp_path, provider):
    db = tmp_path / 'chemical.sqlite'
    first = properties('pubchem:180', {'solvent': 'water', 'electrolyte': '0.1 M KCl'}, database=db)
    second = properties('pubchem:180', {'solvent': 'water', 'electrolyte': '0.1 M KCl'}, database=db)
    changed = properties('pubchem:180', {'solvent': 'acetonitrile', 'electrolyte': '0.1 M TBAPF6'}, database=db)
    assert first['pair']['atoms'] == {'C': 3, 'H': 6, 'O': 1}
    assert first['fields']['formal']['evidence'] == 'assumed'
    assert 'Hypothetical' in first['fields']['formal']['method']
    assert first['fields']['kinetic']['evidence'] in ('estimated', 'assumed')
    assert float(first['fields']['kinetic']['value'].split()[0]) <= first['screening']['kinetic_screening']['rate_m_s']
    assert first['fields']['conductivity']['value'] == '1.5 S/m'
    assert first['screening']['diffusivity_m2_s'] < changed['screening']['diffusivity_m2_s']
    assert second['source'] == 'sqlite_cache' and second['fields'] == first['fields']
    with sqlite3.connect(db) as connection:
        assert connection.execute('SELECT count(*) FROM compound_properties').fetchone()[0] >= 3
        assert connection.execute('SELECT count(*) FROM simulation_property_profiles').fetchone()[0] == 2


def test_literature_observation_is_optional_and_condition_bound(tmp_path, provider):
    db = tmp_path / 'chemical.sqlite'
    matched = properties('pubchem:2724126', {}, database=db)
    changed = properties('pubchem:2724126', {'solvent': 'water'}, database=db)
    assert matched['pair']['charges'] == [1, 0]
    assert matched['fields']['formal']['value'] == '0.17 V'
    assert matched['fields']['redD']['evidence'] == 'literature'
    assert changed['pair']['evidence'] == 'assumed'
    assert changed['fields']['formal']['evidence'] == 'assumed'
    assert changed['fields']['redD']['evidence'] == 'estimated'


def test_manual_transport_and_free_energy_update_without_profile(tmp_path, provider):
    db = tmp_path / 'chemical.sqlite'
    profile = properties('pubchem:7611', {'redD': '2.5e-9 m2/s', 'formal': '200 mV'}, database=db)
    reduction = properties('pubchem:7611', {'redoxDirection': 'reduction', 'redoxFreeEnergy': '-19.297066424 kJ/mol',
                                          'viscosity': '1 cP', 'radius': '0.4 nm'}, database=db)
    assert profile['fields']['oxD']['value'] == '2.5e-09 m2/s'
    assert profile['fields']['start']['value'] == '-0.07 V'
    assert profile['fields']['vertex']['value'] == '0.48 V'
    assert reduction['pair']['charges'] == [0, -1]
    assert reduction['fields']['formal']['value'] == '0.2 V'
    assert reduction['fields']['oxD']['evidence'] == 'estimated'
    assert reduction['fields']['redD']['evidence'] == 'assumed'
    assert reduction['fields']['oxidized']['value'] == '1 mM'
    assert reduction['screening']['radius_m'] == pytest.approx(.4e-9)


def test_formula_and_molarity_are_not_case_folded():
    assert sp.formula_atoms('NH4+') == {'N': 1, 'H': 4}
    assert sp.formula_atoms('C6FeN6-3') == {'C': 6, 'Fe': 1, 'N': 6}
    assert sp.electrolyte_input('1 M KCl')[1] == 1000
    assert sp.electrolyte_input('1 mM KCl')[1] == 1


def test_high_kinetic_proxy_is_preserved_as_separate_screening(tmp_path, provider):
    with patch.object(sp, 'kinetic_proxy', return_value={'rate_m_s': .1, 'method': 'test', 'source': 'test', 'limitations': []}):
        result = properties('pubchem:7611', {}, database=tmp_path / 'chemical.sqlite')
    assert result['screening']['kinetic_screening']['rate_m_s'] == .1
    assert result['screening']['kinetic_screening']['simulation_start_m_s'] < .1
    assert result['fields']['kinetic']['evidence'] == 'assumed'
