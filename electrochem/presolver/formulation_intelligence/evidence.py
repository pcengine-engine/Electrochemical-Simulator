"""Deterministic matching and bounded property screens."""

from typing import Protocol
import math

from ...constitutive import (
    F, R, conductivity_from_ions, equilibrium_distribution, equilibrium_effective_diffusion,
    resistance_from_conductivity, transfer_partition_coefficient,
)
from ...domain.schemas import Applicability, Basis, Evidence, ParameterBundle, ParameterRecord, Quantity, Reaction
from ..qualification import sourced
from ..stokes_einstein import DiffusivityRequest, screen

class EvidenceProvider(Protocol):
    version: str

    def records(self, candidate): ...


class OfflineEvidence:
    version = 'supplied-offline.v1'

    def records(self, candidate):
        return candidate.evidence


def _value_key(parameter):
    quantity = parameter.quantity
    if quantity is None:
        return parameter.categorical_value
    bounds = parameter.normalized_uncertainty()
    return (quantity.si_units, quantity.basis, quantity.si_value,
            tuple(bounds.values()) if bounds else (), parameter.uncertainty.correlation_group)


def resolve(candidate, scope, *, request, provider=None, synthetic=False):
    """Resolve compatible declarations. Matching preserves the supplied evidence class."""
    provider = provider or OfflineEvidence()
    accepted = (Evidence.MEASURED, Evidence.LITERATURE)
    if synthetic:
        accepted += (Evidence.ASSUMED, Evidence.ESTIMATED)
    if request.policy.required_evidence:
        accepted = set(accepted).intersection(request.policy.required_evidence)
    experiment = request.experiment
    ingredient_ids = sorted({item.chemical_id for item in candidate.ingredients if item.chemical_id})
    chemical_ids = set(ingredient_ids) | {ion.chemical_id for ion in candidate.ions}
    if request.reaction:
        chemical_ids.update(term.species_id for term in request.reaction.terms)
    conditions = {
        'temperature_K': candidate.temperature.si_value if candidate.temperature else None,
        'electrode_material': experiment.electrode_material if experiment else None,
        'reference_electrode': experiment.reference_electrode if experiment else None,
        'phase': candidate.phase.electrode_environment if candidate.phase else None,
        'domain': candidate.domain,
        'ingredient_ids': ingredient_ids,
        'solvent_ids': sorted({item.chemical_id for item in candidate.ingredients
                               if item.chemical_id and item.roles.intersection(('solvent', 'cosolvent'))}),
        'salt_ids': sorted({item.chemical_id for item in candidate.ingredients
                            if item.chemical_id and 'supporting salt' in item.roles}),
    }
    trace, by_target = [], {}
    for record in sorted(provider.records(candidate), key=lambda entry: entry.content_sha256):
        parameter = record.property
        declared = parameter.source.conditions
        mismatch = [name for name, target in conditions.items() if name in declared and declared[name] != target]
        if parameter.chemical_id and parameter.chemical_id not in chemical_ids:
            mismatch.append('chemical_id')
        eligible = (
            record.context_sha256 == scope and not mismatch and parameter.active and not parameter.conflicts
            and parameter.evidence in accepted and parameter.usage == 'computational'
            and parameter.applicability in (Applicability.TARGET, Applicability.MATCHED)
            and not parameter.dependencies and not parameter.dependency_roles
            and (parameter.quantity is None or parameter.quantity.basis != Basis.UNKNOWN)
        )
        trace.append({
            **record.to_dict(),
            'content_sha256': record.content_sha256,
            'decision': 'MATCHED' if eligible else ('SCOPE_MISMATCH' if mismatch or record.context_sha256 != scope else 'INELIGIBLE'),
            'contradictory_conditions': mismatch,
        })
        if eligible:
            by_target.setdefault((parameter.name, parameter.chemical_id), []).append(parameter)
    parameters, conflicts = [], []
    for (name, chemical_id), options in sorted(by_target.items(), key=lambda entry: (entry[0][0], entry[0][1] or '')):
        # ParameterBundle uses unique names, so conflicting identity assignments also block resolution.
        same_name = [key for key in by_target if key[0] == name]
        if len(same_name) > 1 or len({_value_key(option) for option in options}) > 1:
            if name not in conflicts:
                conflicts.append(name)
            continue
        parameters.append(options[0])
    return ParameterBundle(parameters=parameters), conflicts, trace, provider.version


def _number(inputs, name, unit, *, basis=Basis.NONE, positive=False):
    q = Quantity.from_dict(inputs[name])
    if q.si_units != unit or q.basis != basis or (positive and q.si_value <= 0):
        raise ValueError(f'Invalid value, units or basis for {name}')
    return q.si_value


def screen_property(method, domain, inputs):
    """Evaluate a stated closure without producing an accepted solver input."""
    def read(name, unit, **options):
        return _number(inputs, name, unit, **options)

    def require(expected, *conditions):
        if domain != expected or any(inputs.get(condition) is not True for condition in conditions):
            raise ValueError('The declared domain or required model assumptions are missing')

    try:
        if method == 'stokes_einstein':
            request = DiffusivityRequest.from_dict(inputs)
            require('homogeneous_liquid')
            result = screen(request)
            return {'status': 'SCREENING_ONLY' if result.quantity else 'UNRESOLVED', 'method': method,
                    'domain': domain, 'record': result.to_dict(), 'reason': ' '.join(result.limitations)}
        if method == 'conductivity':
            require('homogeneous_liquid', 'dilute_independent_ions')
            ions = []
            identities = set()
            for ion in inputs['ions']:
                identity = ion['chemical_id']
                if not isinstance(identity, str) or not identity.strip() or identity in identities:
                    raise ValueError('Supply distinct declared mobile ion identities')
                if type(ion['charge']) is not int or not ion['charge']:
                    raise ValueError('Supply the nonzero integer charge of every declared mobile ion')
                identities.add(identity)
                ions.append({
                    'charge': ion['charge'],
                    'diffusion_m2_s': _number(ion, 'diffusivity', 'm2/s', positive=True),
                    'concentration_mol_m3': _number(ion, 'concentration', 'mol/m3', basis=Basis.ENVIRONMENT),
                })
            if (not ions or abs(math.fsum(i['charge'] * i['concentration_mol_m3'] for i in ions)) > 1e-6
                    or not any(i['concentration_mol_m3'] > 0 for i in ions)):
                raise ValueError('Supply a nonempty electroneutral bulk ion inventory')
            value, unit = conductivity_from_ions(ions, read('temperature', 'K', positive=True))['local_S_m'], 'S/m'
        elif method == 'resistance':
            require('uniform_path', 'uniform_current_path')
            value = resistance_from_conductivity(read('conductivity', 'S/m'), read('length', 'm'),
                                                 read('area', 'm2'), read('geometry_factor', '1'))
            unit = 'ohm'
        elif method == 'partition':
            require('partition_equilibrium', 'compatible_standard_states')
            charge = inputs['charge']
            if type(charge) is not int:
                raise ValueError('Supply an explicit species charge')
            value = transfer_partition_coefficient(
                read('transfer_free_energy', 'J/mol'), read('temperature', 'K'),
                read('gamma_reference', '1'), read('gamma_target', '1'), charge,
                read('phase_potential', 'V') if charge else 0.,
            )
            unit = '1'
        elif method in ('distribution', 'effective_diffusion'):
            require('partition_equilibrium', 'observed_fractions', 'fast_exchange' if method == 'effective_diffusion' else 'equilibrium')
            fractions = {key: _number({'q': value}, 'q', '1', basis=Basis.VOLUME)
                         for key, value in inputs['environment_fractions'].items()}
            ratios = {key: _number({'q': value}, 'q', '1', positive=True) for key, value in inputs['partition'].items()}
            if method == 'distribution':
                value = equilibrium_distribution(read('loading', 'mol/m3', basis=Basis.MIXTURE), fractions, ratios)
                unit = 'mol/m3'
            else:
                diffusion = {key: _number({'q': value}, 'q', 'm2/s') for key, value in inputs['diffusivities'].items()}
                value, unit = equilibrium_effective_diffusion(fractions, ratios, diffusion), 'm2/s'
        elif method == 'equilibrium_potential':
            require('confirmed_reaction', 'compatible_quotient')
            reaction = Reaction.from_dict(inputs['reaction'])
            potential = ParameterRecord.from_dict(inputs['formal_potential'])
            if (not reaction.confirmed or not reaction.reference_electrode.strip() or not sourced(reaction.source)
                    or any(term.charge is None or not term.atoms for term in reaction.terms)):
                raise ValueError('Supply a sourced, confirmed and balanced reaction on an explicit reference scale')
            if (not potential.active or not potential.quantity or not sourced(potential.source)
                    or potential.quantity.si_units != 'V' or potential.quantity.basis != Basis.NONE
                    or potential.source.conditions.get('reference_electrode') != reaction.reference_electrode):
                raise ValueError('Supply a sourced formal potential on the reaction reference scale')
            value = potential.quantity.si_value - R * read('temperature', 'K', positive=True) * math.log(
                read('quotient', '1', positive=True)) / (reaction.electrons * F)
            unit = 'V'
        else:
            raise ValueError('Unsupported property closure')
        values = value.values() if isinstance(value, dict) else (value,)
        if not all(math.isfinite(item) for item in values):
            raise ValueError('Nonfinite model output')
        return {'status': 'SCREENING_ONLY', 'method': method, 'domain': domain, 'value': value, 'units': unit,
                'basis': Basis.ENVIRONMENT.value if method == 'distribution' else Basis.NONE.value,
                'inputs': inputs, 'applicability': 'proxy', 'uncertainty': 'unknown'}
    except (ValueError, KeyError, TypeError, ArithmeticError, AttributeError) as exc:
        return {'status': 'UNRESOLVED', 'method': method, 'reason': str(exc)}
