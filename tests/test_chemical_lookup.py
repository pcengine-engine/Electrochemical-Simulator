from unittest.mock import patch
from urllib.error import URLError

from electrochem.presolver.chemical_lookup import identify


def test_provider_lookup_and_persistent_cache(tmp_path):
    db = tmp_path / 'chemicals.sqlite'
    responses = [
        {'IdentifierList': {'CID': [180]}},
        {'PropertyTable': {'Properties': [{'CID': 180, 'Title': 'Acetone',
            'MolecularFormula': 'C3H6O', 'Charge': 0, 'MolecularWeight': '58.08',
            'InChIKey': 'CSCPPACGZOOCGX-UHFFFAOYSA-N', 'SMILES': 'CC(=O)C'}]}},
    ]
    with patch('electrochem.presolver.chemical_lookup._get', side_effect=responses) as get:
        fresh = identify('Acetone', database=db)
        assert get.call_count == 2
    assert fresh['status'] == 'EXACT_MATCH'
    assert fresh['source'] == 'pubchem'
    with patch('electrochem.presolver.chemical_lookup._get', side_effect=AssertionError('unexpected network call')):
        for query in ('acetone', 'cid:180'):
            cached = identify(query, database=db)
            assert cached['source'] == 'sqlite_cache'
            assert cached['candidates'] == fresh['candidates']
        assert identify('SDS', database=db)['source'] == 'local_registry'


def test_unavailable_lookup_can_retry(tmp_path):
    db = tmp_path / 'chemicals.sqlite'
    with patch('electrochem.presolver.chemical_lookup._get', side_effect=URLError('offline')):
        assert identify('unknown chemical', database=db)['status'] == 'LOOKUP_UNAVAILABLE'
    with patch('electrochem.presolver.chemical_lookup._get', return_value=None) as get:
        assert identify('unknown chemical', database=db)['status'] == 'NOT_FOUND'
        get.assert_called_once()


def test_formula_candidates_remain_ambiguous(tmp_path):
    candidates = [{'canonical_id': 'pubchem:1'}, {'canonical_id': 'pubchem:2'}]
    with patch('electrochem.presolver.chemical_lookup._fetch', return_value=(candidates, False)) as fetch:
        assert identify('formula:C2H6O', database=tmp_path / 'chem.sqlite')['status'] == 'AMBIGUOUS'
        fetch.assert_called_once_with('formula', 'C2H6O')


def test_tempo_is_looked_up_as_a_name_without_identifier_selection(tmp_path):
    candidate = {'canonical_id': 'pubchem:2724126', 'name': 'Tempo', 'formula': 'C9H18NO'}
    with patch('electrochem.presolver.chemical_lookup._fetch', return_value=([candidate], False)) as fetch:
        result = identify(' TEMPO ', database=tmp_path / 'chem.sqlite')
        assert result['status'] == 'EXACT_MATCH'
        assert result['candidates'] == [candidate]
        fetch.assert_called_once_with('name', 'TEMPO')
