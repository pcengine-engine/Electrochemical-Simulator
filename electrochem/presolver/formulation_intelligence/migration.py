"""Import the existing intake draft without upgrading its identity or phase evidence."""

from ...domain.schemas import Experiment, Formulation, Reaction
from .contracts import FormulationCandidate, FormulationRequest, Ingredient


def from_legacy_intake(draft):
    if draft.get('status') != 'INTAKE_ONLY':
        raise ValueError('Expected a legacy formulation intake draft')
    formulation = Formulation.from_dict(draft['formulation'])
    experiment = Experiment.from_dict(draft['experiment'])
    reaction = Reaction.from_dict(draft['reaction'])
    candidate = FormulationCandidate(
        candidate_id='legacy-intake',
        ingredients=[Ingredient(query=component.name, chemical_id=component.chemical_id, amount=component.amount,
                                density=component.density) for component in formulation.components],
        temperature=formulation.temperature, preparation=formulation.preparation, redox_loading=formulation.redox_loading,
    )
    return FormulationRequest(objective='Review imported formulation intake', candidates=[candidate],
                              experiment=experiment, reaction=reaction)
