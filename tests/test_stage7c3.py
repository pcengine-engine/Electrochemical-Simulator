import json
from pathlib import Path
import pytest
from electrochem.orchestration.binding import bind_diffusivity
from electrochem.domain.schemas import ParameterRecord, Source
from electrochem.presolver.stokes_einstein import Identity
from test_stage3e import request
ROOT = Path(__file__).resolve().parents[1] / 'examples/stage7b'

def fixture():
    data = json.loads((ROOT/'formal.json').read_text())
    s = data['species'][0]
    r = request()
    r.phase = s['phase']
    r.identity = Identity(chemical_id=s['species_id'], state=s['identity_state'], source=Source.from_dict(s['identity_source']))
    data['temperature']['source']['conditions']['phase'] = r.phase
    r.inputs.parameters[0] = ParameterRecord.from_dict(data['temperature'])
    r.inputs.parameters[0].name = 'temperature'
    data['temperature']['name'] = 'temperature'
    for p in r.inputs.parameters[1:]:
        p.source.conditions['phase'] = r.phase
        p.chemical_id = s['species_id']
    return data,s['species_id'],r

def test_bound():
    d,s,r=fixture(); out=bind_diffusivity(json.dumps(d),s,r)
    assert len(out.dependency_hashes)==3 and out.screening.status=='PROXY_ONLY'
    assert not out.predictive_authorized and out.property_resolution=='NOT_AUTHORIZED'
    r.inputs.parameters[1].quantity.value *= 2
    other=bind_diffusivity(json.dumps(d),s,r)
    assert out.dependency_hashes != other.dependency_hashes
    assert out.configuration_sha256 == other.configuration_sha256

@pytest.mark.parametrize('case',['phase','identity','temperature','missing','extra'])
def test_reject(case):
    d,s,r=fixture()
    if case=='phase': r.phase='other'
    if case=='identity': r.identity.chemical_id='other'
    if case=='temperature': r.inputs.parameters[0].quantity.value+=1
    if case=='missing': d.pop('area')
    if case=='extra': r.inputs.parameters.pop()
    with pytest.raises(ValueError): bind_diffusivity(json.dumps(d),s,r)
