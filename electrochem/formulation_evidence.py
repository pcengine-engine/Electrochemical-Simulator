"""Formulation-bound evidence review, never execution authorization."""
import hashlib,json
from .formulation_intake import review
from .domain.schemas import ParameterBundle, Formulation
from .presolver.stokes_einstein import DiffusivityRequest
from .orchestration.property_models import REGISTRY, screen_model

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def assess(draft, properties, screening=None, *, model="stokes_einstein"):
    base=review(draft['formulation'],draft['experiment'],draft['reaction'],[])
    context=digest({k:base[k] for k in ('formulation','experiment','reaction')})
    bundle=ParameterBundle.from_dict({'parameters':properties})
    rows=[]
    for p in bundle.parameters:
        bound=bool(p.source and p.source.conditions.get('formulation_context_sha256')==context)
        rows.append(dict(record=p.to_dict(),context_bound=bound,normalized_value=p.quantity.si_value if p.quantity else None,normalized_units=p.quantity.si_units if p.quantity else None,normalized_uncertainty=p.normalized_uncertainty(),solver_authorized=False))
    questions=list(base['questions'])
    if any(not r['context_bound'] for r in rows): questions.append('Bind property sources to the current formulation and experimental conditions; a matching fingerprint alone is not applicability evidence.')
    result=None
    if screening is not None:
        if model not in REGISTRY: raise ValueError("Unknown screening model")
        req=REGISTRY[model].request_type.from_dict(screening)
        supplied={p.name:p for p in bundle.parameters}
        if any(p.name not in supplied or p.to_dict()!=supplied[p.name].to_dict() for p in req.inputs.parameters):
            raise ValueError('Screening inputs must match reviewed evidence records')
        if any(not p.source or p.source.conditions.get('formulation_context_sha256')!=context for p in req.inputs.parameters):
            raise ValueError('Screening inputs not bound to current formulation')
        f=Formulation.from_dict(base['formulation'])
        t=next((p for p in req.inputs.parameters if p.name in ('temperature','T')),None)
        if t and t.quantity and t.quantity.si_value!=f.temperature.si_value: raise ValueError('Screening temperature differs from formulation')
        outputs=[p.to_dict() for p in screen_model(model,req)]
        result=outputs[0] if model=='stokes_einstein' else outputs
    return dict(status='EVIDENCE_REVIEW_ONLY',context_sha256=context,properties=rows,questions=questions,model_catalog=[dict(identifier=s.identifier,dependencies=list(s.dependencies),scope=s.scope,authorization=s.authorization) for s in REGISTRY.values()],screening=result,execution_authorized=False,predictive_authorized=False,experimental_validity='NOT_VALIDATED')
