"""Chemical identity discovery with a durable, local PubChem response cache."""

import json
import os
import re
import sqlite3
from contextlib import closing
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from .formulation_intelligence.registry import recognize


BASE = 'https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/'
PROPERTIES = 'Title,MolecularFormula,Charge,MolecularWeight,SMILES,ConnectivitySMILES,InChI,InChIKey'
LIMIT = 20


def cache_path():
    default = Path(os.environ.get('PHYSIMESH_JOB_DB', '.runtime/beta/jobs.sqlite')).with_name('chemical-identities.sqlite')
    return Path(os.environ.get('PHYSIMESH_CHEMICAL_DB', default))


def lookup_spec(query):
    prefix, sep, value = query.partition(':')
    if sep and prefix.lower() in ('name', 'cas', 'cid', 'pubchem', 'formula', 'smiles', 'inchikey'):
        mode = {'cas': 'name', 'pubchem': 'cid'}.get(prefix.lower(), prefix.lower())
        value = value.strip()
        return mode, value.upper() if mode == 'inchikey' else value
    if re.fullmatch(r'\d+', query):
        return 'cid', query
    if re.fullmatch(r'[A-Z]{14}-[A-Z]{10}-[A-Z]', query.upper()):
        return 'inchikey', query.upper()
    if re.fullmatch(r'(?:[A-Z][a-z]?\d*){2,}', query) and re.search(r'\d', query):
        return 'formula', query
    return 'name', query


def _get(path):
    request = Request(BASE + path, headers={'Accept': 'application/json', 'User-Agent': 'PHYSIMESH/chemical-identity'})
    try:
        with urlopen(request, timeout=8) as response:
            raw = response.read(2_000_001)
            if len(raw) > 2_000_000:
                raise ValueError('PubChem response exceeds the identity lookup limit')
            return json.loads(raw)
    except HTTPError as error:
        if error.code == 404:
            return None
        raise


def _fetch(mode, value):
    encoded = quote(value, safe='')
    namespace = 'fastformula' if mode == 'formula' else mode
    suffix = f'?MaxRecords={LIMIT + 1}' if mode == 'formula' else ''
    response = _get(f'{namespace}/{encoded}/cids/JSON{suffix}')
    if response is None:
        return [], False
    cids = response['IdentifierList']['CID']
    if not isinstance(cids, list) or any(type(cid) is not int or cid <= 0 for cid in cids):
        raise ValueError('Invalid PubChem CID response')
    cids = list(dict.fromkeys(cids))
    truncated = len(cids) > LIMIT
    cids = cids[:LIMIT]
    if not cids:
        return [], False
    response = _get(f'cid/{",".join(map(str, cids))}/property/{PROPERTIES}/JSON')
    rows = response['PropertyTable']['Properties']
    if {row['CID'] for row in rows} != set(cids):
        raise ValueError('Incomplete PubChem identity response')
    retrieved = datetime.now(timezone.utc).isoformat()
    candidates = []
    for row in rows:
        cid = row['CID']
        candidates.append({
            'canonical_id': f'pubchem:{cid}', 'name': row.get('Title') or f'PubChem CID {cid}',
            'formula': row['MolecularFormula'], 'charge': row['Charge'],
            'molecular_weight_g_mol': float(row['MolecularWeight']),
            'smiles': row.get('SMILES'), 'connectivity_smiles': row.get('ConnectivitySMILES'),
            'inchi': row.get('InChI'), 'inchikey': row['InChIKey'],
            'locator': f'https://pubchem.ncbi.nlm.nih.gov/compound/{cid}',
            'retrieved_at': retrieved, 'confirmation': 'provider_match',
        })
    return candidates, truncated


def identify(query, *, database=None):
    query = query.strip()
    if not query or len(query) > 512:
        raise ValueError('Enter a chemical identifier of 1 to 512 characters')
    mode, value = lookup_spec(query)
    if not value or (mode == 'cid' and not re.fullmatch(r'[1-9]\d*', value)):
        raise ValueError('Enter a valid chemical identifier')
    local_query = f'pubchem:{value}' if mode == 'cid' else value if mode in ('name', 'inchikey') else query
    local = recognize(local_query)
    if local['candidates']:
        return {**local, 'raw': query, 'candidates': [asdict(item) for item in local['candidates']], 'source': 'local_registry'}
    path = Path(database) if database is not None else cache_path()
    key = value.casefold() if mode == 'name' else value
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path, timeout=5)) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS identity_queries (mode TEXT, query TEXT, candidates TEXT NOT NULL, truncated INTEGER NOT NULL, PRIMARY KEY(mode, query))')
            saved = db.execute('SELECT candidates, truncated FROM identity_queries WHERE mode=? AND query=?', (mode, key)).fetchone()
        if saved:
            candidates, truncated = json.loads(saved[0]), bool(saved[1])
            source = 'sqlite_cache'
        else:
            candidates, truncated = _fetch(mode, value)
            source = 'pubchem'
            if candidates:
                with closing(sqlite3.connect(path, timeout=5)) as db, db:
                    db.execute('INSERT OR IGNORE INTO identity_queries VALUES (?,?,?,?)', (mode, key, json.dumps(candidates), int(truncated)))
                    for candidate in candidates:
                        cid = candidate['canonical_id'].split(':')[1]
                        db.execute('INSERT OR IGNORE INTO identity_queries VALUES (?,?,?,0)', ('cid', cid, json.dumps([candidate])))
                        if candidate.get('inchikey'):
                            db.execute('INSERT OR IGNORE INTO identity_queries VALUES (?,?,?,0)',
                                       ('inchikey', candidate['inchikey'], json.dumps([candidate])))
    except (HTTPError, URLError, TimeoutError, OSError, ValueError, KeyError, TypeError, sqlite3.Error):
        return {'raw': query, 'normalized': value, 'status': 'LOOKUP_UNAVAILABLE', 'source': 'pubchem_or_cache', 'candidates': [],
                'message': 'Chemical lookup is temporarily unavailable. Try again when the service or local cache is accessible.'}
    status = 'AMBIGUOUS' if len(candidates) > 1 or truncated else 'EXACT_MATCH' if candidates else 'NOT_FOUND'
    return {'raw': query, 'normalized': value, 'status': status, 'source': source, 'candidates': candidates, 'truncated': truncated}
