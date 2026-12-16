"""Bind stored numerical evidence to independently audited diagnostics."""
import hashlib,json,math
import numpy as np
from .scientific_diagnostics import diagnose
from .orchestration.convergence import LIMIT, compare
from .orchestration.reference_cv_authorization import reference_request
from .orchestration.refinement import witnesses

def sha(s): return hashlib.sha256(s.encode()).hexdigest()

def bind(raw, *, result_sha256, configuration_sha256, summary, summary_sha256, role):
    if sha(summary)!=summary_sha256: raise ValueError('summary integrity failure')
    s=json.loads(summary); o=json.loads(raw)
    if s['status']!='BOUNDED_INTEGRATION_PASS' or s['configuration_sha256']!=sha(reference_request().to_json()) or s['baseline_parity'] is not True: raise ValueError('qualification missing')
    r=s['refinement']; level=(100,.1,1e-4) if role=='baseline' else tuple(r['selected']) if role=='optimized' else None
    if level is None or r['status']!='BOUNDED_REFINEMENT_PASS': raise ValueError('invalid role or refinement')
    runs={tuple(x['level']):x for x in r['runs']}; w=runs[level]
    if w['configuration_sha256']!=configuration_sha256 or not w['physics']['passed'] or any(w[k]!=o[v] for k,v in [('time','time_s'),('potential','potential_V'),('current','current_A')]): raise ValueError('waveform binding failure')
    if role=='baseline' and s['result_sha256']!=result_sha256: raise ValueError('baseline binding failure')
    selected=tuple(r['selected']); metrics={k:compare(runs[selected],runs[v]) for k,v in zip(('space','time','domain','combined'),witnesses(selected))}
    if not all(runs[v]['physics']['passed'] for v in (selected,*witnesses(selected))) or not all(0<=x<=LIMIT for m in metrics.values() for x in m.values()): raise ValueError('refinement evidence failed')
    for m in s['convergence'].values():
        if m['passed'] is not True or not all(0<=v<=LIMIT and v<=m['coarse'][k] for k,v in m['fine'].items()): raise ValueError('convergence evidence failed')
    if set(s['convergence'])!={'space','time','domain'}: raise ValueError('missing convergence axis')
    d=diagnose(raw,result_sha256=result_sha256,configuration_sha256=configuration_sha256)
    d['numerical'].update(convergence='STORED_BASELINE_STUDY_PASS',baseline_study=s['convergence'],selected_refinement_metrics=metrics,selected_level=list(selected),summary_sha256=summary_sha256,role=role,absolute_error='NOT_ESTABLISHED')
    return d
