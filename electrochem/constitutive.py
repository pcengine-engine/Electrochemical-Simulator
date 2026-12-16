"""Explicit, unit-checked constitutive relations; no fitted coefficients implied."""
from __future__ import annotations
import math

def finite(*values):
    if not all(math.isfinite(float(v)) for v in values):
        raise ValueError("Constitutive parameters must be finite")

F=96485.33212
R=8.314462618

def conductivity_from_ions(ions, temperature_K, conducting_fraction=1.0, tortuosity=1.0, correlation_factor=1.0):
    """Nernst–Einstein approximation, corrected by effective morphology factor.
    ions: [{charge, diffusion_m2_s, concentration_mol_m3}].
    Correlation factor is phenomenological and must be calibrated.
    """
    finite(temperature_K,conducting_fraction,tortuosity,correlation_factor)
    if temperature_K<=0 or not 0<conducting_fraction<=1 or tortuosity<1 or correlation_factor<=0:
        raise ValueError('Invalid thermodynamic/morphology inputs')
    summation=0.0
    for ion in ions:
        z=float(ion['charge']); d=float(ion['diffusion_m2_s']); c=float(ion['concentration_mol_m3'])
        finite(z,d,c)
        if d<0 or c<0:raise ValueError('Negative diffusivity or concentration')
        summation+=z*z*d*c
    local=F*F/(R*temperature_K)*summation
    return {'local_S_m':local,'effective_S_m':local*correlation_factor*conducting_fraction/tortuosity,
            'assumptions':'Independent-ion Nernst-Einstein with phenomenological correction; not validated for concentrated micellar electrolytes'}

def equilibrium_distribution(total_concentration_mol_m3, environment_fractions, partition_to_reference):
    """Three-or-more environment mass balance, c_alpha=K_alpha*c_ref.
    For charged species, K must already include electrochemical-potential effects.
    """
    finite(total_concentration_mol_m3,*environment_fractions.values(),*partition_to_reference.values())
    if total_concentration_mol_m3<0:raise ValueError('Negative concentration')
    if set(environment_fractions)!=set(partition_to_reference):raise ValueError('Environment keys differ')
    if abs(sum(environment_fractions.values())-1)>1e-8:raise ValueError('Fractions must sum to one')
    if any(x<0 for x in environment_fractions.values()) or any(x<=0 for x in partition_to_reference.values()):
        raise ValueError('Invalid fractions or partition coefficients')
    denom=sum(environment_fractions[k]*partition_to_reference[k] for k in environment_fractions)
    c0=total_concentration_mol_m3/denom
    return {k:c0*partition_to_reference[k] for k in environment_fractions}

def transfer_partition_coefficient(delta_g_standard_J_mol, temperature_K, gamma_reference=1.0, gamma_target=1.0, charge=0, delta_phi_V=0.0):
    """Target/reference concentration partition ratio for compatible standard states."""
    finite(delta_g_standard_J_mol,temperature_K,gamma_reference,gamma_target,charge,delta_phi_V)
    if temperature_K<=0 or gamma_reference<=0 or gamma_target<=0:raise ValueError('Invalid T or activity coefficient')
    exponent=-(delta_g_standard_J_mol+charge*F*delta_phi_V)/(R*temperature_K)
    log_k=math.log(gamma_reference/gamma_target)+exponent
    if not -100<log_k<100: raise ValueError('Partition coefficient is outside supported numerical range')
    return math.exp(log_k)

def resistance_from_conductivity(conductivity_S_m, electrode_spacing_m, area_m2, geometry_factor=1.0):
    """Uniform-current-path R=L/(kappa*A) times calibrated geometry factor."""
    finite(conductivity_S_m,electrode_spacing_m,area_m2,geometry_factor)
    if min(conductivity_S_m,electrode_spacing_m,area_m2,geometry_factor)<=0:raise ValueError('All inputs must be positive')
    return geometry_factor*electrode_spacing_m/(conductivity_S_m*area_m2)


def effective_conductivity(config):
    e=config['electrolyte']; spec=e.get('conductivity_model',{})
    mode=spec.get('mode','measured')
    if mode=='measured':
        value=float(e['conductivity_S_m']);finite(value)
        if value<=0: raise ValueError('Conductivity must be > 0')
        return value
    if mode!='nernst_einstein': raise ValueError('Conductivity mode must be measured or nernst_einstein')
    value=conductivity_from_ions(spec['ions'],e['temperature_K'],spec.get('conducting_fraction',1),spec.get('tortuosity',1),spec.get('correlation_factor',1))['effective_S_m']
    if value<=0: raise ValueError('NE conductivity must be > 0; provide mobile ions')
    return value


def resolved_partition(spec, temperature):
    if isinstance(spec,(float,int)): value=float(spec)
    elif spec.get('mode','coefficient')=='coefficient': value=float(spec['value'])
    elif spec.get('mode')=='transfer_free_energy':
        value=transfer_partition_coefficient(spec['delta_g_standard_J_mol'],temperature,spec.get('gamma_reference',1),spec.get('gamma_target',1),spec.get('charge',0),spec.get('delta_phi_V',0))
    else: raise ValueError('Unknown partition input mode')
    finite(value)
    if not 1e-20<value<1e20: raise ValueError('Partition coefficient must be between 1e-20 and 1e20')
    return value


def volume_fractions_from_mass(mass_fractions,densities_kg_m3,*,assumption):
    """Convert feed fractions only under explicitly declared additive volumes.

    This does not identify transport environments or microemulsion morphology.
    """
    if assumption!='additive_component_volumes':raise ValueError('Declare additive_component_volumes explicitly; supply measured mixture/phase volumes otherwise')
    finite(*mass_fractions.values(),*densities_kg_m3.values())
    if set(mass_fractions)!=set(densities_kg_m3) or abs(sum(mass_fractions.values())-1)>1e-8:raise ValueError('Matching component keys and normalized mass fractions required')
    if any(w<0 for w in mass_fractions.values()) or any(r<=0 for r in densities_kg_m3.values()):raise ValueError('Nonnegative mass fractions and positive densities required')
    volumes={k:mass_fractions[k]/densities_kg_m3[k] for k in mass_fractions};total=sum(volumes.values())
    return {k:v/total for k,v in volumes.items()}


def equilibrium_effective_diffusion(environment_fractions,partition_coefficients,diffusivities_m2_s):
    """Long-wave fast-exchange limit, not a general fitted D(composition) law.

    For constant epsilon,K and local equilibrium c_alpha=K_alpha*c_ref,
    total flux yields D_eff=sum(epsilon*K*D)/sum(epsilon*K).
    Do not apply this factor again inside the phase-resolved PDE.
    """
    if set(environment_fractions)!=set(partition_coefficients) or set(environment_fractions)!=set(diffusivities_m2_s):raise ValueError('Environment keys must match')
    equilibrium_distribution(1.,environment_fractions,partition_coefficients)
    finite(*diffusivities_m2_s.values())
    if any(d<0 for d in diffusivities_m2_s.values()):raise ValueError('Diffusivities must be nonnegative')
    denominator=sum(environment_fractions[k]*partition_coefficients[k] for k in environment_fractions)
    return sum(environment_fractions[k]*partition_coefficients[k]*diffusivities_m2_s[k] for k in environment_fractions)/denominator
