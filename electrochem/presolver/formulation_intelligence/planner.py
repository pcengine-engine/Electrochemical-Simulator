"""Review user-proposed formulations against exact-context evidence."""

from dataclasses import asdict
from copy import deepcopy
import math

from ...domain.schemas import Basis, Component, Formulation
from ..qualification import digest, sourced
from .contracts import VERSION, FormulationRequest, context_hash
from .evidence import resolve, screen_property
from .registry import IDENTITIES, VERSION as REGISTRY_VERSION, recognize


COMPATIBILITY = ('solubility', 'miscibility', 'reaction_compatibility', 'electrode_stability', 'safety_review',
                 'supporting_electrolyte')
REQUIRED_PROPERTIES = {
    'conductivity': 'S/m', 'viscosity': 'Pa s', 'formal_potential': 'V',
    'oxidized_diffusivity': 'm2/s', 'reduced_diffusivity': 'm2/s', 'kinetics': 'm/s', 'transfer_coefficient': '1',
}
RANKING = {
    'version': 'dilute-planar-ranking.v1',
    'conductivity': {'weight': .5, 'scale': 1., 'units': 'S/m', 'preference': 'higher'},
    'viscosity': {'weight': .5, 'scale': .01, 'units': 'Pa s', 'preference': 'lower'},
}


def _reaction_checks(reaction, experiment, properties, candidate, rejected, missing):
    if reaction is None:
        missing.append('Supply an explicit reaction candidate and its evidence')
        return
    if experiment and (reaction.reference_electrode != experiment.reference_electrode):
        rejected.append('Reaction and waveform reference electrodes disagree')
    if not reaction.confirmed or not sourced(reaction.source):
        missing.append('Confirm the reaction and attach a traceable source')
    if (len(reaction.terms) != 2 or sorted(term.coefficient for term in reaction.terms) != [-1, 1]
            or len({term.species_id for term in reaction.terms}) != 2):
        rejected.append('The available CV route requires a single 1:1 redox pair')
    reactants = {term.species_id for term in reaction.terms if term.coefficient < 0}
    loaded = {item.chemical_id for item in candidate.ingredients if item.confirmed and 'electroactive species' in item.roles}
    if loaded and loaded != reactants:
        rejected.append('Confirmed electroactive feed and reaction reactant differ')
    if any(term.charge is None or not term.atoms for term in reaction.terms):
        missing.append('Supply charges and elemental compositions for every reaction species')
    for term in reaction.terms:
        identity = IDENTITIES.get(term.species_id)
        if identity is None:
            missing.append(f'Reaction species {term.species_id} lacks a registry identity')
        elif term.charge is not None and term.atoms and (term.charge != identity.charge or term.atoms != dict(identity.atoms)):
            rejected.append(f'Reaction species {term.species_id} conflicts with its registry identity')
        property_name = 'oxidized_diffusivity' if term.coefficient < 0 else 'reduced_diffusivity'
        if property_name in properties and properties[property_name].chemical_id != term.species_id:
            rejected.append(f'{property_name} is bound to a different chemical')
    if reaction.confirmed and (reaction.standard_state, reaction.activity_convention, reaction.phase_applicability) != (
        'concentration', 'concentration_formal', 'bulk',
    ):
        rejected.append('Reaction conventions are outside the homogeneous formal-potential CV route')


def _composition(candidate, missing, rejected):
    if candidate.temperature is None or not candidate.preparation or not candidate.preparation.strip():
        missing.append('Supply temperature and preparation details')
    supported_amounts = {
        Basis.TOTAL: {'kg', 'm3', 'mol'},
        Basis.MASS: {'1'}, Basis.VOLUME: {'1'}, Basis.MOLE: {'1'},
        Basis.ENVIRONMENT: {'mol/m3'}, Basis.MIXTURE: {'mol/m3'}, Basis.OIL: {'mol/m3'},
        Basis.MASS_LOADING: {'mol/kg'},
    }
    labels = [' '.join(item.query.casefold().split()) for item in candidate.ingredients]
    ids = [item.chemical_id for item in candidate.ingredients if item.chemical_id]
    if len(set(labels)) != len(labels) or len(set(ids)) != len(ids):
        rejected.append('Feed contains duplicate constituents')
    for item in candidate.ingredients:
        amount = item.amount
        if amount is None or amount.basis in (Basis.NONE, Basis.UNKNOWN):
            missing.append(f'{item.query}: supply amount and its composition basis')
        elif amount.si_units not in supported_amounts.get(amount.basis, ()) or amount.si_value <= 0:
            rejected.append(f'{item.query}: amount has incompatible units, basis or magnitude')
    if any(item.amount is None or item.amount.basis in (Basis.NONE, Basis.UNKNOWN) for item in candidate.ingredients):
        return
    totals = [item for item in candidate.ingredients if item.amount.basis == Basis.TOTAL]
    total_units = {item.amount.si_units for item in totals}
    if {'kg', 'm3'} <= total_units and any(item.density is None for item in totals if item.amount.si_units == 'kg'):
        missing.append('Supply applicable density data or express absolute feed amounts on a common basis')
    if 'mol' in total_units and len(total_units) > 1:
        missing.append('Express absolute feed amounts on a common mass, volume or amount-of-substance basis')
    if candidate.temperature is None:
        return
    try:
        Formulation(
            components=[Component(name=item.query, chemical_id=item.chemical_id, amount=item.amount, density=item.density)
                        for item in candidate.ingredients],
            temperature=candidate.temperature, preparation=candidate.preparation, redox_loading=candidate.redox_loading,
        )
    except ValueError as exc:
        rejected.append(str(exc))
    if candidate.redox_loading is None or candidate.redox_loading.basis == Basis.UNKNOWN:
        missing.append('Supply electroactive loading and its concentration basis')
    elif candidate.redox_loading.si_units != 'mol/m3' or candidate.redox_loading.basis not in (Basis.MIXTURE, Basis.ENVIRONMENT):
        missing.append('Supply measured bulk-volume loading or an applicable conversion with density and phase evidence')


def _compatibility(request, candidate, properties, missing, rejected):
    for name in COMPATIBILITY:
        record = properties.get(name)
        decision = record.categorical_value if record else None
        if decision == 'incompatible':
            rejected.append(f'{name}: evidence reports incompatibility')
        elif decision != 'compatible':
            missing.append(f'{name}: supply applicable evidence')

    phase = candidate.phase
    phase_evidence = properties.get('phase_assessment')
    if candidate.domain not in ('unknown', 'homogeneous_liquid') or (phase and phase.morphology != 'unknown'):
        rejected.append('Structured or concentrated regimes require a separately qualified transport route')
    if (candidate.domain != 'homogeneous_liquid' or not phase or phase.macroscopic_phase_count != 1
            or phase.transport_environment_fractions != {'bulk': 1.}
            or phase.electrode_environment != 'bulk' or not phase_evidence
            or phase_evidence.categorical_value != 'homogeneous_liquid' or phase.source != phase_evidence.source):
        missing.append('Establish a homogeneous bulk electrolyte and verify electrode contact')
    if phase and candidate.domain == 'homogeneous_liquid' and (
        (phase.macroscopic_phase_count is not None and phase.macroscopic_phase_count != 1)
        or sum(fraction > 0 for fraction in phase.observed_phase_fractions.values()) > 1
    ):
        rejected.append('Observed phases contradict the declared homogeneous bulk')

    if any('supporting salt' in item.roles for item in candidate.ingredients):
        if not candidate.ions or not any(ion.concentration.si_value > 0 for ion in candidate.ions):
            missing.append('Provide an explicit bulk ion inventory and dissociation basis for the supporting salt')
    if candidate.ions:
        if (len({ion.chemical_id for ion in candidate.ions}) != len(candidate.ions)
                or any(not ion.chemical_id.strip() or not ion.charge or ion.concentration.si_units != 'mol/m3'
                       or ion.concentration.basis != Basis.ENVIRONMENT for ion in candidate.ions)):
            rejected.append('Bulk ions need distinct IDs, nonzero charges and environment-volume concentrations')
        elif abs(math.fsum(ion.charge * ion.concentration.si_value for ion in candidate.ions)) > 1e-6:
            rejected.append('Declared bulk ions fail electroneutrality')

    if not request.experiment:
        missing.append('Supply electrode, reference and potential program')
        return
    if not request.experiment.electrode_material.strip() or not request.experiment.reference_electrode.strip():
        missing.append('Identify the working electrode material and reference scale')
    if request.experiment.geometry not in ('planar_disk', 'planar_rectangle'):
        rejected.append('Electrode geometry is outside the planar route')
    window = []
    for name in ('window_lower', 'window_upper'):
        record = properties.get(name)
        if not record or not record.quantity or record.quantity.si_units != 'V' or record.quantity.basis != Basis.NONE:
            missing.append(f'{name}: supply the potential limit for this solvent, salt, electrode and reference')
        else:
            bounds = record.normalized_uncertainty()
            window.append(bounds['upper' if name == 'window_lower' else 'lower'] if bounds else record.quantity.si_value)
    if len(window) == 2:
        sweep = [q.si_value for q in (request.experiment.start, request.experiment.vertex, request.experiment.end)]
        if window[0] >= window[1] or min(sweep) < window[0] or max(sweep) > window[1]:
            rejected.append('Waveform exceeds the applicable electrochemical stability window')


def _evaluate(request, candidate, synthetic):
    scope = context_hash(request, candidate)
    bundle, conflicts, evidence, provider_version = resolve(candidate, scope, request=request, synthetic=synthetic)
    properties = {p.name: p for p in bundle.parameters}
    missing, rejected, constituents = [], [], []
    for item in candidate.ingredients:
        found = recognize(item.query, item.chemical_id)
        constituents.append({
            'input': item.to_dict(), 'status': found['status'],
            'confirmation': 'user_confirmed' if item.confirmed and found['status'] == 'EXACT_MATCH' else 'user_entered',
            'matches': [asdict(value) for value in found['candidates']],
        })
        if found['status'] == 'CONFLICT':
            rejected.append(f'{item.query}: supplied identity conflicts with registry')
        elif found['status'] != 'EXACT_MATCH' or not item.confirmed:
            missing.append(f'{item.query}: confirm the identity and experimental role')
        if item.chemical_id in request.forbidden_chemical_ids:
            rejected.append(f'{item.query}: excluded by experiment policy')
    if not any('solvent' in item.roles for item in candidate.ingredients):
        missing.append('Identify the solvent')
    if not any('electroactive species' in item.roles for item in candidate.ingredients):
        missing.append('Identify the electroactive species')
    _composition(candidate, missing, rejected)
    _compatibility(request, candidate, properties, missing, rejected)
    _reaction_checks(request.reaction, request.experiment, properties, candidate, rejected, missing)
    screens = [{'target': item.target, **screen_property(item.method, item.domain, item.inputs)}
               for item in candidate.screens]
    unresolved_properties = []
    for name, unit in REQUIRED_PROPERTIES.items():
        record = properties.get(name)
        q = record.quantity if record else None
        if not q or q.si_units != unit or q.basis != Basis.NONE:
            unresolved_properties.append(name)
        elif name != 'formal_potential':
            bounds = record.normalized_uncertainty()
            low, high = (bounds['lower'], bounds['upper']) if bounds else (q.si_value, q.si_value)
            if low <= 0 or (name == 'transfer_coefficient' and high >= 1):
                rejected.append(f'{name}: value or uncertainty outside its physical domain')
    screened = {item['target'] for item in screens if item['status'] == 'SCREENING_ONLY' and (
        (item['target'], item['method']) == ('conductivity', 'conductivity')
        or (item['target'] in ('oxidized_diffusivity', 'reduced_diffusivity')
            and item['method'] == 'stokes_einstein' and request.reaction
            and any(term.species_id == item['record']['chemical_id'] and
                    item['target'] == ('oxidized_diffusivity' if term.coefficient < 0 else 'reduced_diffusivity')
                    for term in request.reaction.terms)))}
    status = ('REJECTED' if rejected else
              'UNRESOLVED' if missing or conflicts or set(unresolved_properties) - screened else
              'SCREENING_ONLY' if unresolved_properties else 'READY_FOR_REVIEW')
    score, metrics = None, []
    if status == 'READY_FOR_REVIEW':
        for name in ('conductivity', 'viscosity'):
            rule = RANKING[name]
            record = properties[name]
            bounds = record.normalized_uncertainty()
            prefer_higher = rule['preference'] == 'higher'
            value = record.quantity.si_value
            used = bounds['lower' if prefer_higher else 'upper'] if bounds else value
            normalized = min(used / rule['scale'], 1.)
            metrics.append({'name': name, **rule, 'source': record.source.to_dict(),
                            'applicability': record.applicability.value, 'evidence_class': record.evidence.value,
                            'value': value, 'bounds': bounds, 'scored_value': used,
                            'normalized_score': normalized if prefer_higher else 1. - normalized})
        score = math.fsum(metric['weight'] * metric['normalized_score'] for metric in metrics)
    return {
        'candidate_id': candidate.candidate_id, 'context_sha256': scope, 'status': status, 'score': score,
        'ranking_vector': metrics, 'constituents': constituents, 'parameter_bundle': bundle.to_dict(),
        'evidence': evidence, 'property_screens': screens, 'provider_version': provider_version, 'missing': missing,
        'unresolved_properties': unresolved_properties, 'conflicts': conflicts, 'reasons': rejected,
    }


def recommend(request, *, _synthetic=False):
    request = FormulationRequest.from_dict(request.to_dict())
    candidates = [_evaluate(request, candidate, _synthetic) for candidate in request.candidates]
    candidates.sort(key=lambda row: (row['score'] is None, -(row['score'] or 0), row['candidate_id']))
    records = [asdict(item) for item in IDENTITIES.values()]
    result = {
        'version': VERSION, 'registry_version': REGISTRY_VERSION, 'registry_sha256': digest(records),
        'request': request.to_dict(), 'ranking_policy': deepcopy(RANKING), 'candidates': candidates,
        'identity_options': {role: [item.canonical_id for item in IDENTITIES.values()
                                    if role in item.roles and not item.canonical_id.startswith('synthetic')
                                    and item.canonical_id not in request.forbidden_chemical_ids]
                             for role in ('solvent', 'cosolvent', 'supporting salt')},
        'experimental_validity': 'NOT_VALIDATED', 'predictive_authorized': False,
        'numerical_verification': 'NOT_ESTABLISHED', 'solver_execution': 'NOT_STARTED',
    }
    return {**result, 'manifest_sha256': digest(result)}
