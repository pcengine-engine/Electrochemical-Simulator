import json
import math
from dataclasses import replace

import pytest

from electrochem.api.persistent_jobs import authorize
from electrochem.domain.schemas import (
    Basis, Component, Experiment, Formulation, ParameterRecord, Quantity, Reaction, Source, SpeciesTerm, Uncertainty,
)
from electrochem.presolver.formulation_intelligence.contracts import BulkIon, context_hash
from electrochem.presolver.formulation_intelligence.evidence import screen_property
from electrochem.presolver.formulation_intelligence.examples import historical_request, synthetic_request
from electrochem.presolver.formulation_intelligence.handoff import (
    compile_solver_request, confirm, replay_bundle, review, verify_bundle,
)
from electrochem.presolver.formulation_intelligence.migration import from_legacy_intake
from electrochem.presolver.formulation_intelligence.planner import recommend
from electrochem.presolver.formulation_intelligence.registry import IDENTITIES, recognize
from electrochem.presolver.qualification import digest


def quantity(value, units, basis=Basis.NONE):
    return Quantity(value=value, units=units, basis=basis)


def relink(request, candidate):
    scope = context_hash(request, candidate)
    for record in candidate.evidence:
        record.context_sha256 = scope


def declared_fixture():
    # These values are test declarations for exercising the generic matcher.
    request = synthetic_request()
    request.objective = 'Generic test fixture'
    for candidate in request.candidates:
        for record in candidate.evidence:
            record.property.evidence = 'measured'
    return request


@pytest.mark.parametrize('query,chemical_id,result', [
    ('  nMPi  ', None, 'EXACT_MATCH'),
    ('C3H8O', None, 'AMBIGUOUS'),
    ('c3h8o', None, 'NOT_FOUND'),
    ('propanol', 'cas:67-63-0', 'EXACT_MATCH'),
    ('1-propanol', 'cas:67-63-0', 'CONFLICT'),
    ('SDS', 'pubchem:5234', 'CONFLICT'),
    ('SLS', None, 'EXACT_MATCH'),
    ('C6FeN6-4', None, 'EXACT_MATCH'),
    ('unknown-ID', None, 'NOT_FOUND'),
])
def test_registry(query, chemical_id, result):
    assert recognize(query, chemical_id)['status'] == result


def test_historical_recipe_resolves_no_properties():
    report = review(historical_request())
    row = report['candidates'][0]
    assert row['status'] == 'UNRESOLVED'
    assert [r['matches'][0]['canonical_id'] for r in row['constituents']] == [
        'pubchem:962', 'pubchem:1140', 'pubchem:3423265', 'pubchem:11074',
    ]
    assert {r['confirmation'] for r in row['constituents']} == {'user_entered'}
    assert row['parameter_bundle']['parameters'] == []
    assert report['predictive_authorized'] is False
    with pytest.raises(ValueError, match='ready for review'):
        confirm(report, row['candidate_id'], expected_sha256=report['manifest_sha256'], consent=True)


def test_supported_synthetic_handoff_still_uses_the_api_gate():
    report = review(synthetic_request())
    assert report['candidates'][0]['status'] == 'READY_FOR_REVIEW'
    chosen = confirm(report, 'closed-synthetic', expected_sha256=report['manifest_sha256'], consent=True)
    assert compile_solver_request(chosen, expected_sha256=chosen.sha256)['status'] == 'BLOCKED'
    chosen = confirm(report, 'closed-synthetic', expected_sha256=report['manifest_sha256'],
                     consent=True, assumed_consent=True)
    payload = compile_solver_request(chosen, expected_sha256=chosen.sha256)
    assert payload['status'] == 'EXPLORATORY_READY'
    assert 'qualification_consent' not in payload
    assert authorize({**payload, 'qualification_consent': True}).status == 'EXPLORATORY_READY'
    assert not payload['predictive_authorized']
    assert payload['solver_execution'] == 'NOT_STARTED'
    bundle = replay_bundle(report, chosen)
    assert digest({k: v for k, v in bundle.items() if k != 'bundle_sha256'}) == bundle['bundle_sha256']
    assert verify_bundle(json.loads(json.dumps(bundle))) == bundle
    with pytest.raises(ValueError, match='reproducible snapshot'):
        verify_bundle({**bundle, 'handoff': {}})
    assert compile_solver_request(chosen, expected_sha256='0' * 64)['status'] == 'BLOCKED'
    changed = json.loads(chosen.snapshot_json)
    changed['report']['request']['objective'] = 'altered'
    altered = replace(chosen, snapshot_json=json.dumps(changed), sha256=digest(changed))
    assert compile_solver_request(altered, expected_sha256=altered.sha256)['status'] == 'BLOCKED'
    with pytest.raises(ValueError, match='different report'):
        replay_bundle(report, altered)


def test_generic_candidates_rank_deterministically_and_cannot_expand_the_route():
    request = declared_fixture()
    template = request.candidates[0]
    for label in ('a', 'b'):
        row = type(template).from_dict(template.to_dict())
        row.candidate_id = label
        request.candidates.append(row)
        relink(request, row)
    report = review(request)
    assert [row['candidate_id'] for row in report['candidates']] == ['a', 'b', 'closed-synthetic']
    assert report['candidates'][0]['score'] == pytest.approx(.95)
    assert review(request) == report
    selection = confirm(report, 'a', expected_sha256=report['manifest_sha256'], consent=True, assumed_consent=True)
    assert compile_solver_request(selection, expected_sha256=selection.sha256)['status'] == 'BLOCKED'


def test_real_charged_identities_can_be_reviewed_without_solver_authorization():
    request = declared_fixture()
    candidate = request.candidates[0]
    oxidized, reduced = (IDENTITIES[key] for key in ('pubchem:439210', 'pubchem:9552077'))
    request.reaction.terms = [SpeciesTerm(species_id=item.canonical_id, charge=item.charge, atoms=dict(item.atoms),
                                          coefficient=coefficient)
                              for item, coefficient in ((oxidized, -1), (reduced, 1))]
    candidate.ingredients[1].query = oxidized.name
    candidate.ingredients[1].chemical_id = oxidized.canonical_id
    for record in candidate.evidence:
        if record.property.name.endswith('diffusivity'):
            identity = oxidized if record.property.name.startswith('oxidized') else reduced
            record.property.chemical_id = identity.canonical_id
    relink(request, candidate)
    report = review(request)
    assert report['candidates'][0]['status'] == 'READY_FOR_REVIEW'
    selection = confirm(report, candidate.candidate_id, expected_sha256=report['manifest_sha256'], consent=True)
    assert compile_solver_request(selection, expected_sha256=selection.sha256)['status'] == 'BLOCKED'


@pytest.mark.parametrize('problem,status', [
    ('conflict', 'UNRESOLVED'), ('missing_window', 'UNRESOLVED'), ('incompatible', 'REJECTED'),
    ('scope', 'UNRESOLVED'), ('ionic', 'REJECTED'), ('phase', 'UNRESOLVED'), ('mixed_basis', 'REJECTED'),
    ('source_context', 'UNRESOLVED'), ('foreign_chemical', 'UNRESOLVED'), ('units', 'REJECTED'),
    ('phase_conflict', 'REJECTED'), ('required_evidence', 'UNRESOLVED'), ('duplicate', 'REJECTED'),
    ('missing_density', 'UNRESOLVED'),
])
def test_formulation_constraints(problem, status):
    request = declared_fixture()
    candidate = request.candidates[0]
    if problem == 'conflict':
        conductivity = next(record for record in candidate.evidence if record.property.name == 'conductivity')
        other = type(conductivity).from_dict(conductivity.to_dict())
        other.property.quantity = quantity(2, 'S/m')
        candidate.evidence.append(other)
    elif problem == 'missing_window':
        candidate.evidence = [record for record in candidate.evidence if record.property.name != 'window_lower']
    elif problem == 'incompatible':
        next(record for record in candidate.evidence if record.property.name == 'miscibility').property.categorical_value = 'incompatible'
    elif problem == 'scope':
        request.experiment = Experiment.from_dict({**request.experiment.to_dict(), 'reference_electrode': 'different'})
        request.reaction = Reaction.from_dict({**request.reaction.to_dict(), 'reference_electrode': 'different'})
    elif problem == 'ionic':
        candidate.ions = [BulkIon(chemical_id='ion', charge=1, concentration=quantity(1, 'mM', Basis.ENVIRONMENT))]
        relink(request, candidate)
    elif problem == 'phase':
        candidate.phase = None
        relink(request, candidate)
    elif problem == 'phase_conflict':
        candidate.phase.observed_phase_fractions = {'water': .5, 'oil': .5}
        relink(request, candidate)
    elif problem == 'source_context':
        next(record for record in candidate.evidence if record.property.name == 'viscosity').property.source.conditions = {
            'temperature_K': 500,
        }
    elif problem == 'foreign_chemical':
        next(record for record in candidate.evidence if record.property.name == 'solubility').property.chemical_id = 'other'
    elif problem == 'units':
        candidate.ingredients[0].amount = quantity(-3, 'V', Basis.TOTAL)
        relink(request, candidate)
    elif problem == 'required_evidence':
        request.policy.required_evidence = ['literature']
    elif problem in ('duplicate', 'missing_density'):
        extra = type(candidate.ingredients[0]).from_dict(candidate.ingredients[0].to_dict())
        if problem == 'missing_density':
            extra.query, extra.chemical_id, extra.role = '1-Propanol', 'cas:71-23-8', 'cosolvent'
            extra.amount = quantity(1, 'kg', Basis.TOTAL)
        candidate.ingredients.append(extra)
        relink(request, candidate)
    else:
        candidate.ingredients[0].amount = quantity(100, '%', Basis.VOLUME)
        relink(request, candidate)
    row = recommend(request)['candidates'][0]
    assert row['status'] == status
    assert row['score'] is None


def test_reaction_and_uncertainty_use_existing_validators():
    with pytest.raises(ValueError, match='charge imbalance'):
        Reaction(electrons=1, reference_electrode='ref', terms=[
            SpeciesTerm(species_id='a', coefficient=-1, charge=1, atoms={'C': 1}),
            SpeciesTerm(species_id='b', coefficient=1, charge=1, atoms={'C': 2}),
        ])
    with pytest.raises(ValueError, match='atom imbalance'):
        Reaction(electrons=1, reference_electrode='ref', terms=[
            SpeciesTerm(species_id='a', coefficient=-1, charge=1, atoms={'C': 1}),
            SpeciesTerm(species_id='b', coefficient=1, charge=0, atoms={'C': 2}),
        ])
    with pytest.raises(ValueError, match='invalid interval'):
        Uncertainty(kind='interval', lower=2., upper=1.)
    with pytest.raises(ValueError, match='ambiguous or incomplete feed fractions'):
        Formulation(components=[Component(name='Water', amount=quantity(70, '%', Basis.MASS))],
                    temperature=quantity(300, 'K'))


def test_migration_does_not_promote_identity_or_phase():
    old = synthetic_request()
    draft = {'status': 'INTAKE_ONLY', 'experiment': old.experiment.to_dict(), 'reaction': old.reaction.to_dict(),
             'formulation': Formulation(
                 components=[Component(name='Water', chemical_id='pubchem:962', amount=quantity(100, '%', Basis.MASS))],
                 temperature=quantity(300, 'K'),
             ).to_dict()}
    row = review(from_legacy_intake(draft))['candidates'][0]
    assert row['status'] == 'UNRESOLVED'
    assert row['constituents'][0]['confirmation'] == 'user_entered'
    assert row['constituents'][0]['matches'][0]['confirmation'] == 'registry_confirmed'
    assert row['parameter_bundle']['parameters'] == []


def test_independent_property_limits():
    k = quantity(2., 'S/m').to_dict()
    length = quantity(2., 'mm').to_dict()
    area = quantity(1., 'cm2').to_dict()
    inputs = {'uniform_current_path': True, 'conductivity': k, 'length': length, 'area': area,
              'geometry_factor': quantity(1., '1').to_dict()}
    assert screen_property('resistance', 'uniform_path', inputs)['value'] == pytest.approx(10.)
    assert screen_property('resistance', 'multiphase', inputs)['status'] == 'UNRESOLVED'
    ions = [{'chemical_id': identity, 'charge': charge, 'diffusivity': quantity(1e-9, 'm2/s').to_dict(),
             'concentration': quantity(1., 'mM', Basis.ENVIRONMENT).to_dict()}
            for identity, charge in (('chloride', -1), ('sodium', 1))]
    result = screen_property('conductivity', 'homogeneous_liquid', {
        'ions': ions, 'temperature': quantity(300., 'K').to_dict(), 'dilute_independent_ions': True,
    })
    assert result['value'] == pytest.approx(96485.33212**2 * 2e-9 / (8.314462618 * 300))
    result = screen_property('partition', 'partition_equilibrium', {
        'compatible_standard_states': True, 'charge': 0, 'temperature': quantity(300., 'K').to_dict(),
        'transfer_free_energy': quantity(8.314462618 * 300 * math.log(2), 'J/mol').to_dict(),
        'gamma_reference': quantity(1., '1').to_dict(), 'gamma_target': quantity(1., '1').to_dict(),
    })
    assert result['value'] == pytest.approx(.5)


def test_partition_transport_and_potential_limits():
    def q(value, units, basis=Basis.NONE):
        return quantity(value, units, basis).to_dict()

    inputs = {'environment_fractions': {'a': q(.8, '1', Basis.VOLUME), 'b': q(.2, '1', Basis.VOLUME)},
              'partition': {'a': q(1, '1'), 'b': q(6, '1')}, 'observed_fractions': True,
              'equilibrium': True, 'fast_exchange': True, 'loading': q(10, 'mM', Basis.MIXTURE),
              'diffusivities': {'a': q(1e-9, 'm2/s'), 'b': q(2e-9, 'm2/s')}}
    distribution = screen_property('distribution', 'partition_equilibrium', inputs)
    assert distribution['value'] == pytest.approx({'a': 5., 'b': 30.})
    assert distribution['basis'] == Basis.ENVIRONMENT
    assert screen_property('effective_diffusion', 'partition_equilibrium', inputs)['value'] == pytest.approx(1.6e-9)
    assert screen_property('effective_diffusion', 'partition_equilibrium', {
        **inputs, 'fast_exchange': False,
    })['status'] == 'UNRESOLVED'
    reaction = synthetic_request().reaction
    formal = ParameterRecord(name='formal_potential', quantity=quantity(.25, 'V'), evidence='assumed', source=Source(
        source_id='fixture', locator=__file__, method='Independent arithmetic fixture', version='1',
        conditions={'reference_electrode': reaction.reference_electrode},
    ))
    inputs = {'compatible_quotient': True, 'reaction': reaction.to_dict(), 'formal_potential': formal.to_dict(),
              'temperature': q(300, 'K'), 'quotient': q(10, '1')}
    potential = screen_property('equilibrium_potential', 'confirmed_reaction', inputs)
    assert potential['value'] == pytest.approx(.25 - math.log(10.) * 8.314462618 * 300 / 96485.33212)
    assert screen_property('equilibrium_potential', 'confirmed_reaction', {
        **inputs, 'formal_potential': q(.25, 'V'),
    })['status'] == 'UNRESOLVED'
