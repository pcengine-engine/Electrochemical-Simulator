"""Read-only deterministic scientific explanations of audited diagnostics."""
from .scientific_interpretation import _render
from .scientific_diagnostics import diagnose
from .diagnostic_evidence import bind


def _extend(d):
    out = _render(d)
    out['policy'] = 'synthetic-formal-cv.interpretation.v2'
    def claim(identifier, path, value, unit, explanation):
        out['claims'].append(dict(id=identifier,evidence_path=path,value=value,unit=unit,explanation=explanation))
    th=d['thermodynamics']; k=d['kinetics']
    # Sample the final solved state; no interpolation or inferred missing values.
    for name in ('equilibrium_potential_V','overpotential_V'):
        idx=len(th[name])-1; value=th[name][idx]
        claim(name,f'/thermodynamics/{name}/{idx}',value,'V',
              ('Undefined under the declared concentration convention.' if value is None else
               'Local surface concentration equilibrium potential, not an independently measured formal potential.' if name=='equilibrium_potential_V' else
               'Applied potential minus local equilibrium potential; negative favors reduction, positive favors oxidation under the supported kinetic convention.'))
    for name,description in [('forward_flux_mol_m2_s','Forward reduction flux'),('reverse_flux_mol_m2_s','Reverse oxidation flux'),('net_reduction_flux_mol_m2_s','Signed net reduction flux')]:
        idx=len(k[name])-1
        claim(name,f'/kinetics/{name}/{idx}',k[name][idx],'mol/m²/s',description+' at the final solved sample; not an experimentally measured rate.')
    for idx,s in enumerate(d['transport']):
        for name,unit,description in [('maximum_surface_depletion_fraction','1','Maximum sampled depletion relative to initial concentration; undefined for zero initial concentration.'),('domain_diffusion_time_s','s','Diffusion timescale based on numerical domain length, not a measured physical relaxation time.')]:
            claim(f'{name}-{idx}',f'/transport/{idx}/{name}',s[name],unit,description)
    out['hypotheses']=[dict(id='transport-limitation',status='UNRESOLVED',relevant_claim_ids=[c['id'] for c in out['claims'] if c['id'].startswith(('domain-ratio-','maximum_surface_depletion_fraction-'))],support='NOT_ESTABLISHED',contradiction='NOT_ESTABLISHED',reason='Domain-based ratios and depletion alone cannot distinguish kinetic and transport control.'),dict(id='side-reaction-or-passivation',status='OUT_OF_SCOPE',relevant_claim_ids=[],support='NOT_ESTABLISHED',contradiction='NOT_ESTABLISHED',reason='The supported model does not represent these mechanisms.')]
    out['recommendations']=[dict(id='scan-rate-series',purpose='Assess scan-rate dependence of peak current and separation',required_evidence=['measured CV at multiple scan rates','electrode area','temperature','potential reference'],status='PROPOSED_NOT_EXECUTED'),dict(id='independent-transport',purpose='Constrain diffusion and distinguish transport from kinetics',required_evidence=['species-specific diffusivity','measurement conditions','uncertainty'],status='PROPOSED_NOT_EXECUTED')]
    out['confidence']={'numerical':'AUDIT_PASSED_NOT_ABSOLUTE_ERROR_BOUND','experimental':'NOT_ESTABLISHED','probability':None}
    return out


def interpret(raw, **fingerprints):
    return _extend(diagnose(raw,**fingerprints))


def interpret_bound(raw, **evidence):
    return _extend(bind(raw,**evidence))
