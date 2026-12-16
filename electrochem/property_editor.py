"""Guided declaration adapter; never authorizes execution or infers applicability."""
from .domain.schemas import ParameterRecord
from .formulation_evidence import assess

def record(draft, *, name, evidence, chemical_id='', value=None, units='1', basis='not_applicable', source_id='', locator='', method='', version='', phase='', bind=False, lower=None, upper=None):
    if not isinstance(name,str) or not name.strip(): raise ValueError('Parameter name required')
    if type(bind) is not bool: raise ValueError('Explicit binding decision required')
    if evidence not in ('measured','literature','calculated','estimated','assumed','unresolved'): raise ValueError('Unknown evidence class')
    p=dict(name=name.strip(),chemical_id=chemical_id.strip() or None,evidence=evidence,applicability='unknown',quantity=None)
    if evidence=='unresolved':
        if value is not None or lower is not None or upper is not None: raise ValueError('Unresolved values must be empty')
    else:
        if not all(isinstance(x,str) and x.strip() for x in (source_id,locator,method,version)): raise ValueError('Complete source details required')
        conditions={}
        if phase.strip(): conditions['phase']=phase.strip()
        if bind: conditions['formulation_context_sha256']=assess(draft,[])['context_sha256']
        p.update(quantity=dict(value=value,units=units,basis=basis),source=dict(source_id=source_id,locator=locator,method=method,version=version,conditions=conditions))
        if lower is not None or upper is not None: p['uncertainty']=dict(kind='interval',lower=lower,upper=upper)
    return ParameterRecord.from_dict(p).to_dict()

def append(draft, records, new):
    combined=[*records,new]
    assess(draft,combined)
    return combined
