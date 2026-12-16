"""Bounded full-waveform reasoning; observations are not mechanism validation."""
import math
from .interpretation_extended import _extend
from .scientific_diagnostics import diagnose
from .diagnostic_evidence import bind


def _reason(d):
    out = _extend(d)
    out['policy'] = 'synthetic-formal-cv.interpretation.v3'
    th, k = d['thermodynamics'], d['kinetics']
    t = th['time_s']; eta = th['overpotential_V']; j = k['net_reduction_flux_mol_m2_s']
    if len(t)!=len(eta) or len(j)!=len(t)-1 or k['time_s']!=t[1:]:
        raise ValueError('unaligned diagnostics')
    def add(id,path,value,unit,explanation):
        out['claims'].append(dict(id=id,evidence_path=path,value=value,unit=unit,explanation=explanation))
    for name, values, offset, unit in [('overpotential',eta,0,'V'),('net-flux',j,1,'mol/m²/s')]:
        valid=[(i,x) for i,x in enumerate(values) if x is not None]
        if not valid or any(not math.isfinite(x) for _,x in valid): raise ValueError('invalid diagnostic series')
        for label,fn in [('minimum',min),('maximum',max)]:
            i,x=fn(valid,key=lambda p:p[1]); path=f'/thermodynamics/overpotential_V/{i}' if offset==0 else f'/kinetics/net_reduction_flux_mol_m2_s/{i}'
            add(f'{name}-{label}',path,x,unit,f'Sampled {label} at t={t[i+offset]:.9g} s; not a fitted extremum.')
    # Directional evidence: exact signs, no arbitrary regime threshold.
    pairs=[(i,x,j[i-1]) for i,x in enumerate(eta) if i>0 and x is not None]
    reduction=[i for i,x,y in pairs if x<0 and y>0]
    oxidation=[i for i,x,y in pairs if x>0 and y<0]
    opposite=[i for i,x,y in pairs if x*y>0]
    out['directional_evidence']={'defined_samples':len(pairs),'reduction_consistent':len(reduction),'oxidation_consistent':len(oxidation),'opposite_sign_convention_violations':len(opposite),'neutral_or_zero':len(pairs)-len(reduction)-len(oxidation)-len(opposite),'undefined_samples':len(t)-1-len(pairs),'method':'sign of local overpotential versus net reduction flux; exact signs, no magnitude tolerance','dependencies':['/thermodynamics/overpotential_V','/kinetics/net_reduction_flux_mol_m2_s'],'scope':'sampled model behavior only'}
    out['hypotheses'].append(dict(id='exclusively-reduction',status='CONTRADICTED_IN_MODEL' if oxidation else 'UNRESOLVED',support='NOT_ESTABLISHED',contradiction='SAMPLED_OXIDATION' if oxidation else 'NOT_ESTABLISHED',sample_indices=oxidation[:1],relevant_claim_ids=['net-flux-minimum'],reason='Reverse net flux with positive overpotential contradicts exclusively reduction in the simulated waveform; no experimental inference.'))
    out['hypotheses'].append(dict(id='local-driving-force-direction',status='CONSISTENT_IN_MODEL' if pairs and not opposite and (reduction or oxidation) else 'UNRESOLVED',support='SIGNED_SAMPLES',contradiction='OPPOSITE_SIGN_SAMPLES' if opposite else 'NONE_OBSERVED',sample_indices=opposite[:1],relevant_claim_ids=['overpotential-minimum','overpotential-maximum','net-flux-minimum','net-flux-maximum'],reason='Sign consistency is a model check, not independent mechanism identification.'))
    out['recommendations'].append(dict(id='kinetic-characterization',purpose='Constrain heterogeneous kinetics independently of transport',required_evidence=['independent rate constant or kinetic experiment','potential reference','temperature','uncertainty'],status='PROPOSED_NOT_EXECUTED'))
    out['qualification']={'stage8a':'OPEN','stage8b':'FOCUSED_CANDIDATE','absolute_error':'NOT_ESTABLISHED','experimental':'NOT_VALIDATED'}
    return out


def interpret(raw, **fingerprints): return _reason(diagnose(raw,**fingerprints))
def interpret_bound(raw, **evidence): return _reason(bind(raw,**evidence))
