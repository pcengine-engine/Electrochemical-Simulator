"""Historical intake and a closed synthetic reference replay."""

from ...domain.schemas import (
    Applicability, Basis, Evidence, Experiment, ParameterRecord, PhaseAssessment, Quantity, Reaction,
    RunPolicy, Source, SpeciesTerm,
)
from ...orchestration.reference_cv_authorization import reference_request
from .contracts import EvidenceRecord, FormulationCandidate, FormulationRequest, Ingredient, context_hash


def historical_request():
    # Preserve the reported numbers. The composition basis and temperature were not supplied.
    return FormulationRequest(
        objective='Assess the historical N-methylphthalimide CV formulation',
        observations=['Historical report mentions a reduction peak near −1.5 V. Reference scale and raw CV were not supplied.'],
        candidates=[FormulationCandidate(candidate_id='historical-nmpi', ingredients=[
            Ingredient(query='water', amount=Quantity(value=80, units='%', basis=Basis.UNKNOWN)),
            Ingredient(query='toluene', amount=Quantity(value=5, units='%', basis=Basis.UNKNOWN)),
            Ingredient(query='SLS', amount=Quantity(value=15, units='%', basis=Basis.UNKNOWN)),
            Ingredient(query='N-methylphthalimide', role='electroactive species'),
        ], redox_loading=Quantity(value=.01, units='M', basis=Basis.OIL))],
    )


def synthetic_request():
    reference = reference_request()
    source = Source(
        source_id='closed-synthetic-formulation', locator='electrochem/presolver/formulation_intelligence/examples.py',
        method='Constructed compatibility assertions for the closed synthetic fixture', version='1',
    )
    experiment = Experiment(
        electrode_material='hypothetical', geometry='planar_disk',
        reference_electrode=reference.reaction.reference_electrode, start=reference.start.quantity,
        vertex=reference.vertex.quantity, end=reference.end.quantity, scan_rate=reference.scan_rate.quantity,
        cycles=reference.cycles,
    )
    reaction = Reaction(
        reaction_id=reference.reaction.reaction_id, electrons=reference.reaction.electrons,
        terms=[SpeciesTerm(species_id=species.species_id, coefficient=reference.reaction.stoichiometry[species.species_id],
                           charge=species.charge, atoms={'X': 1}) for species in reference.species],
        confirmed=True, reference_electrode=experiment.reference_electrode, standard_state='concentration',
        activity_convention='concentration_formal', phase_applicability='bulk', source=source,
    )
    candidate = FormulationCandidate(
        candidate_id='closed-synthetic', temperature=reference.temperature.quantity,
        preparation='Declared hypothetical benchmark', domain='homogeneous_liquid',
        phase=PhaseAssessment(macroscopic_phase_count=1, transport_environment_fractions={'bulk': 1.},
                              electrode_environment='bulk', source=source),
        ingredients=[
            Ingredient(query='Water', chemical_id='pubchem:962', role='solvent', confirmed=True,
                       amount=Quantity(value=1., units='m3', basis=Basis.TOTAL)),
            Ingredient(query='Synthetic oxidized sphere', chemical_id=reference.species[0].species_id,
                       role='electroactive species', confirmed=True,
                       amount=reference.species[0].initial_concentration.quantity),
        ],
        redox_loading=reference.species[0].initial_concentration.quantity,
    )
    request = FormulationRequest(
        objective='Replay the closed hypothetical CV benchmark', candidates=[candidate], experiment=experiment,
        reaction=reaction, policy=RunPolicy(allow_exploratory=True, verification_requested=True),
    )
    candidate = request.candidates[0]
    scope = context_hash(request, candidate)
    declarations = {
        'solubility': 'compatible', 'miscibility': 'compatible', 'reaction_compatibility': 'compatible',
        'electrode_stability': 'compatible', 'safety_review': 'compatible',
        'supporting_electrolyte': 'compatible', 'phase_assessment': 'homogeneous_liquid',
    }
    properties = [ParameterRecord(name=name, quantity=None, categorical_value=value, evidence=Evidence.ASSUMED,
                                 source=source, applicability=Applicability.TARGET) for name, value in declarations.items()]
    properties.extend(ParameterRecord(
        name=name, quantity=Quantity(value=value, units=unit, basis=Basis.NONE),
        evidence=Evidence.ASSUMED, source=source, applicability=Applicability.TARGET,
    ) for name, value, unit in (
        ('conductivity', 1., 'S/m'), ('viscosity', .001, 'Pa s'), ('window_lower', -.1, 'V'), ('window_upper', .1, 'V'),
    ))
    for name, record in (
        ('formal_potential', reference.reaction.potential), ('kinetics', reference.reaction.rate_constant),
        ('transfer_coefficient', reference.reaction.transfer_coefficient),
        ('oxidized_diffusivity', reference.species[0].diffusivity), ('reduced_diffusivity', reference.species[1].diffusivity),
    ):
        properties.append(ParameterRecord.from_dict({**record.to_dict(), 'name': name}))
    candidate.evidence = [EvidenceRecord(context_sha256=scope, property=p, quality='hypothetical fixture',
                                         license='repository-authored synthetic fixture') for p in properties]
    return request
