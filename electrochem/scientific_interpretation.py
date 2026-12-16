"""Stage 8B: deterministic, evidence-bound explanations; no generative API."""
import hashlib
import json
from .scientific_diagnostics import diagnose
from .diagnostic_evidence import bind

POLICY = 'synthetic-formal-cv.interpretation.v1'

def _render(d):
    # Private: only call with freshly audited diagnostic output.
    claims = []
    def add(identifier, path, value, unit, explanation):
        claims.append(dict(id=identifier, evidence_path=path, value=value,
                           unit=unit, explanation=explanation))
    cv = d['cv']
    for direction, extremum, sign in [('decreasing','minimum',-1),('increasing','maximum',1)]:
        idx,b = next((i,b) for i,b in enumerate(cv['branches']) if b['direction']==direction)
        s=b[extremum]; present=sign*s['current_A']>0
        add(direction+'-extremum',f'/cv/branches/{idx}/{extremum}',s,'A,V,s',
            'Signed sampled branch extremum; not a fitted or experimentally detected peak.' if present else 'No extremum of the expected current sign; peak absence is not established experimentally.')
    add('charge-recovery','/cv/charge_recovery_ratio',cv['charge_recovery_ratio'],'1',
        'Integrated positive charge divided by absolute negative charge; not battery coulombic efficiency.')
    for idx,s in enumerate(d['transport']):
        add(f'diffusion-scale-{idx}',f'/transport/{idx}/diffusion_scale_at_end_m',s['diffusion_scale_at_end_m'],'m',
            'Characteristic sqrt(D*t) scale for '+s['species_id']+'; not a measured diffusion-layer thickness.')
        add(f'domain-ratio-{idx}',f'/transport/{idx}/domain_damkohler',s['domain_damkohler'],'1',
            'Kinetic-to-diffusion ratio using numerical domain length; insufficient alone to classify reaction regime.')
    add('physics-audit','/numerical/physics_audit/passed',True,'1','Independent discrete physics audit passed; this is not experimental validation.')
    add('convergence','/numerical/convergence',d['numerical']['convergence'],'1','Numerical evidence status; absolute numerical error is not established.')
    canonical=json.dumps(d,sort_keys=True,separators=(',',':'),allow_nan=False)
    return dict(policy=POLICY,configuration_sha256=d['configuration_sha256'],result_sha256=d['result_sha256'],diagnostic_sha256=hashlib.sha256(canonical.encode()).hexdigest(),claims=claims,regime='UNCLASSIFIED',experimental_validity='NOT_VALIDATED',predictive_authorized=False,stage8a_qualification='OPEN',unsupported_conclusions=['experimental mechanism identification','passivation or chemical side reactions','battery efficiency','predictive material performance','absolute numerical uncertainty'],uncertainty='NOT_QUANTIFIED')

def interpret_result(raw, *, result_sha256, configuration_sha256):
    return _render(diagnose(raw,result_sha256=result_sha256,configuration_sha256=configuration_sha256))

def interpret_bound_result(raw, *, result_sha256, configuration_sha256, summary, summary_sha256, role):
    return _render(bind(raw,result_sha256=result_sha256,configuration_sha256=configuration_sha256,summary=summary,summary_sha256=summary_sha256,role=role))
