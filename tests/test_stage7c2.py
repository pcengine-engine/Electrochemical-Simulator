import json
from pathlib import Path
from hashlib import sha256
from electrochem.orchestration.inventory import inventory
ROOT = Path(__file__).resolve().parents[1] / 'examples/stage7b'

def test_incomplete():
    raw = (ROOT / 'incomplete.json').read_text()
    r = inventory(raw)
    assert r.missing and r.declarations and not r.errors
    assert r.input_sha256 == sha256(raw.encode()).hexdigest()
    assert all(d.record_sha256 == sha256(d.record_json.encode()).hexdigest() for d in r.declarations)
    assert not r.predictive_authorized and r.property_resolution == 'NOT_AUTHORIZED'

def test_malformed():
    r = inventory('{"x":1,"x":2}')
    assert r.errors and not r.declarations

def test_conflict():
    data = json.loads((ROOT / 'incomplete.json').read_text())
    data['species'][0]['diffusivity']['conflicts'] = ['conflict']
    r = inventory(json.dumps(data))
    assert r.errors and not r.declarations

def test_text():
    assert not inventory('Temperature: 25 degC', 'text').declarations
