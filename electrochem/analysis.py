"""Conductivity and battery inventory calculations with explicit validity limits."""
import numpy as np
from .model import F,R,concentration_molm3


def conductivity_nernst_einstein(ions,temperature_K,correlation_factor=1.0,conducting_fraction=1.0,tortuosity=1.0):
    """ions: list of {charge, diffusion_m2_s, concentration_mol_m3}.
    Independent-carrier approximation; micellar correlations require calibration.
    """
    from .constitutive import conductivity_from_ions
    values=conductivity_from_ions(ions,temperature_K,conducting_fraction,tortuosity,correlation_factor)
    return {'local_nernst_einstein_S_m':values['local_S_m'],'effective_S_m':values['effective_S_m']}


def battery_inventory(config,utilization=1.0):
    """Single-side upper-bound redox charge; NOT full-cell battery prediction."""
    if not 0<=utilization<=1:raise ValueError('utilization 0..1')
    molarity=concentration_molm3(config['electrolyte'])/1000
    vol_L=float(config['cell']['electrolyte_volume_mL'])/1000
    n=int(config['redox']['electrons'])
    q_C=n*F*molarity*vol_L
    return {'nominal_redox_M':molarity,'redox_moles':molarity*vol_L,'single_side_theoretical_C':q_C,'single_side_theoretical_mAh':q_C/3.6,'single_side_utilized_mAh':q_C/3.6*utilization,'warning':'A full battery requires both half-cells, membrane, flow, SOC and polarization models.'}
