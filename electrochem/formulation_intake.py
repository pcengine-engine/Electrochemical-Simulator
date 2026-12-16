"""Non-executable scientific intake using existing domain contracts."""
from electrochem.domain.schemas import Formulation, Experiment, Reaction, ParameterBundle, Basis

def review(formulation, experiment, reaction, properties):
    f=Formulation.from_dict(formulation)
    e=Experiment.from_dict(experiment)
    r=Reaction.from_dict(reaction)
    p=ParameterBundle.from_dict({'parameters':properties})
    if not f.components or any(not c.name.strip() for c in f.components):
        raise ValueError('Named components required')
    if len({c.name.strip().casefold() for c in f.components})!=len(f.components):
        raise ValueError('Duplicate component names')
    if any(c.amount.basis==Basis.UNKNOWN for c in f.components):
        raise ValueError('Explicit amount basis required')
    if any(not x.strip() for x in (e.electrode_material,e.geometry,e.reference_electrode)):
        raise ValueError('Electrode details required')
    if r.reference_electrode!=e.reference_electrode:
        raise ValueError('Reference electrode mismatch')
    if len({t.species_id for t in r.terms})!=len(r.terms) or not any(t.coefficient<0 for t in r.terms) or not any(t.coefficient>0 for t in r.terms):
        raise ValueError('Distinct reactants and products required')
    questions=['Provide measured phase count and morphology or applicable phase-map evidence.', 'Establish transport environments and model applicability.']
    if any(not c.chemical_id for c in f.components): questions.append('Confirm component chemical identities.')
    if not r.confirmed or not r.source: questions.append('Provide reaction confirmation and source.')
    if any(t.charge is None or t.atoms is None for t in r.terms): questions.append('Provide species charges and elemental compositions for balance checks.')
    if not p.parameters or any(x.evidence.value=='unresolved' for x in p.parameters): questions.append('Supply applicable physical property evidence.')
    return dict(status='INTAKE_ONLY',formulation=f.to_dict(),experiment=e.to_dict(),reaction=r.to_dict(),properties=p.to_dict(),questions=questions,phase_assessment='unknown',execution_authorized=False,experimental_validity='NOT_VALIDATED',predictive_authorized=False)
