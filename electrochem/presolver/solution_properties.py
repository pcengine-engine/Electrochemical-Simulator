"""General molecular and solution property calculations for exploratory CV."""

import math
import re

from ..constitutive import conductivity_from_ions
from .stokes_einstein import KB


NA = 6.02214076e23
E_CHARGE = 1.602176634e-19
EPS0 = 8.8541878128e-12
THERMO = 'https://thermo.readthedocs.io/thermo.chemical.html'
STOKES = 'https://goldbook.iupac.org/terms/view/12260'
MARCUS = 'https://www.sciencedirect.com/science/article/abs/pii/S0013468611015301'
LALIBERTE = 'https://doi.org/10.1021/je8008123'
NE = 'electrochem/constitutive.py:conductivity_from_ions'

SOLVENT_ALIASES = {'acn': 'acetonitrile', 'mecn': 'acetonitrile', 'ch3cn': 'acetonitrile',
                   'h2o': 'water', 'dmso': 'dimethyl sulfoxide', 'dmf': 'dimethylformamide',
                   'meoh': 'methanol', 'etoh': 'ethanol', 'thf': 'tetrahydrofuran',
                   'pc': 'propylene carbonate', 'dmc': 'dimethyl carbonate'}
ELECTROLYTE_ALIASES = {'tbapf6': 'tetrabutylammonium hexafluorophosphate',
                       'tbahfp': 'tetrabutylammonium hexafluorophosphate',
                       'tbabf4': 'tetrabutylammonium tetrafluoroborate',
                       'tbap': 'tetrabutylammonium perchlorate',
                       'teabf4': 'tetraethylammonium tetrafluoroborate',
                       'kcl': 'potassium chloride', 'nacl': 'sodium chloride',
                       'lipf6': 'lithium hexafluorophosphate', 'libf4': 'lithium tetrafluoroborate',
                       'litfsi': 'lithium bis(trifluoromethanesulfonyl)imide',
                       'k2so4': 'potassium sulfate', 'na2so4': 'sodium sulfate'}


def normalize(value):
    return ' '.join(value.strip().casefold().split())


def positive(value):
    try:
        value = float(value)
        return value if math.isfinite(value) and value > 0 else None
    except (ValueError, TypeError):
        return None


def quantity(value, units):
    match = re.fullmatch(r'([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*(.*)', value.strip())
    if not match:
        return None
    unit = match[2].strip().replace('²', '2').replace('³', '3').replace('^', '').replace(' ', '')
    if unit not in units:
        return None
    result = float(match[1]) * units[unit]
    return result if math.isfinite(result) else None


def electrolyte_input(text, separate_concentration=''):
    """Parse a single named supporting salt and optional molar concentration."""
    if not text.strip():
        return '', None
    match = re.search(r'(?<!\w)(\d+(?:\.\d*)?|\.\d+)\s*(mM|M|mol/L|mol/m3)\b', text)
    concentration = None
    salt = text.strip()
    if match:
        concentration = float(match[1]) * {'M': 1000, 'mM': 1, 'mol/L': 1000, 'mol/m3': 1}[match[2]]
        salt = (text[:match.start()] + ' ' + text[match.end():]).strip()
    if separate_concentration:
        concentration = quantity(separate_concentration, {'M': 1000, 'mM': 1, 'mol/L': 1000, 'mol/m3': 1})
    return ELECTROLYTE_ALIASES.get(normalize(salt), salt), positive(concentration)


def formula_atoms(formula):
    neutral_formula = re.sub(r'[+-]\d*$', '', formula)
    matches = list(re.finditer(r'([A-Z][a-z]?)(\d*)', neutral_formula))
    if ''.join(match[0] for match in matches) != neutral_formula or not matches:
        return None
    atoms = {}
    for match in matches:
        atoms[match[1]] = atoms.get(match[1], 0) + int(match[2] or '1')
    return atoms if all(atoms.values()) else None


def thermo_chemical(identity, temperature):
    """Resolve the same chemical in Thermo's database and verify its identity."""
    try:
        from thermo import Chemical
    except ImportError:
        return None
    for identifier in (identity.get('cas'), identity.get('inchikey'), identity.get('smiles'), identity.get('name')):
        if not identifier:
            continue
        try:
            chemical = Chemical(identifier, T=temperature, P=101325)
            cid = identity.get('canonical_id', '')
            cas_matches = bool(identity.get('cas') and chemical.CAS == identity['cas'])
            inchikey_matches = bool(identity.get('inchikey') and getattr(chemical, 'InChI_Key', None) == identity['inchikey'])
            cid_matches = cid.startswith('pubchem:') and str(getattr(chemical, 'PubChem', '')) == cid.split(':')[1]
            if cas_matches or inchikey_matches or cid_matches:
                return chemical
        except (ValueError, TypeError, AttributeError, ArithmeticError, KeyError):
            continue
    return None


def solvent_data(identity, temperature):
    chemical = thermo_chemical(identity, temperature)
    if chemical is None or chemical.phase != 'l':
        return {}
    try:
        chemical.ViscosityLiquid.extrapolation = None
        viscosity = positive(chemical.ViscosityLiquid.T_dependent_property(temperature))
        return {'viscosity_Pa_s': viscosity, 'density_kg_m3': positive(chemical.rhol),
                'dielectric_constant': positive(chemical.permittivity), 'refractive_index': positive(chemical.RI),
                'CAS': chemical.CAS, 'temperature_K': temperature, 'source': THERMO,
                'method': str(chemical.ViscosityLiquid.method), 'phase': chemical.phase}
    except (ValueError, TypeError, AttributeError, ArithmeticError, KeyError):
        return {}


def molecule_radius(identity, descriptors, temperature):
    """Estimate an effective spherical radius and retain the origin of its volume."""
    volume = positive(descriptors.get('Volume3D'))
    if volume:
        return (3 * volume * 1e-30 / (4 * math.pi)) ** (1/3), 'PubChem conformer volume', identity['locator']
    try:
        from rdkit import Chem
        from rdkit.Chem import AllChem
        molecule = Chem.MolFromSmiles(identity.get('smiles') or descriptors.get('SMILES') or '')
        if molecule and 0 < molecule.GetNumAtoms() <= 100 and len(Chem.GetMolFrags(molecule)) == 1:
            molecule = Chem.AddHs(molecule)
            parameters = AllChem.ETKDGv3()
            parameters.randomSeed = 1729
            parameters.maxIterations = 20
            if AllChem.EmbedMolecule(molecule, parameters) == 0:
                volume = positive(AllChem.ComputeMolVolume(molecule))
                if volume:
                    return (3 * volume * 1e-30 / (4 * math.pi)) ** (1/3), 'RDKit ETKDG conformer geometric volume', 'https://www.rdkit.org/docs/'
    except (ImportError, ValueError, RuntimeError, AttributeError, TypeError):
        pass
    mass = positive(descriptors.get('MolecularWeight') or identity.get('molecular_weight_g_mol'))
    chemical = thermo_chemical(identity, temperature)
    if chemical is not None:
        mass = mass or positive(chemical.MW)
        density = positive(chemical.rho) if chemical.phase in ('s', 'l') else None
        if mass and density:
            return mass_radius(mass, density), 'Equivalent sphere from pure-compound mass and bulk density', THERMO
    if mass:
        return mass_radius(mass, 1000), 'Equivalent sphere from molecular mass and assumed density 1000 kg/m3', 'PHYSIMESH molecular-volume approximation'
    return None, 'Molecular volume and mass unavailable', identity['locator']


def mass_radius(mass_g_mol, density_kg_m3):
    return (3 * mass_g_mol / (1000 * NA * density_kg_m3 * 4 * math.pi)) ** (1/3)


def diffusivity(temperature, viscosity, radius):
    value = KB * temperature / (6 * math.pi * viscosity * radius)
    return positive(value)


def aqueous_viscosity(solvent, electrolyte, concentration, temperature):
    """Laliberte single-electrolyte viscosity where fitted parameters exist."""
    if solvent.get('CAS') != '7732-18-5' or not concentration or not 273.15 <= temperature <= 373.15:
        return None
    chemical = thermo_chemical(electrolyte, temperature)
    if chemical is None or not solvent.get('density_kg_m3'):
        return None
    mass = concentration * chemical.MW / 1000
    fraction = mass / (solvent['density_kg_m3'] + mass)
    if not 0 < fraction <= .1:
        return None
    try:
        from thermo.electrochem import Laliberte_viscosity
        return positive(Laliberte_viscosity(temperature, [fraction], [chemical.CAS]))
    except (ImportError, KeyError, ValueError, TypeError, ArithmeticError):
        return None


def electrolyte_conductivity(identity, descriptors, concentration, temperature, viscosity):
    """Ideal fully dissociated Nernst–Einstein estimate from explicit charged fragments."""
    if not concentration or not viscosity:
        return None
    try:
        from rdkit import Chem
        from rdkit.Chem import Descriptors
        molecule = Chem.MolFromSmiles(identity.get('smiles') or descriptors.get('SMILES') or '')
        if molecule is None:
            return None
        fragments = Chem.GetMolFrags(molecule, asMols=True)
        charges = [Chem.GetFormalCharge(fragment) for fragment in fragments]
        if len(charges) < 2 or sum(charges) or not all(charges):
            return None
        ions = []
        for fragment, charge in zip(fragments, charges):
            radius = mass_radius(Descriptors.MolWt(fragment), 1000)
            ions.append({'charge': charge, 'diffusion_m2_s': diffusivity(temperature, viscosity, radius),
                         'concentration_mol_m3': concentration})
        calculated = conductivity_from_ions(ions, temperature)
        return {'conductivity_S_m': calculated['effective_S_m'], 'ions': ions,
                'ionic_strength_mol_m3': .5 * sum(ion['charge']**2 * concentration for ion in ions),
                'method': 'Nernst–Einstein, charged molecular fragments, assumed spherical ion density 1000 kg/m3',
                'limitations': ['Complete dissociation and independent ions assumed; ion pairing and activity correlations omitted.']}
    except (ImportError, ValueError, RuntimeError, TypeError, ArithmeticError):
        return None


def kinetic_proxy(temperature, diffusion, radius, dielectric, refractive_index):
    """Outer-sphere contact barrier with a declared diffusion-based prefactor."""
    if not all(positive(item) for item in (temperature, diffusion, radius, dielectric, refractive_index)):
        return None
    optical = refractive_index**2
    if dielectric <= optical:
        return None
    # d=r: closest approach to an ideal, flat metal interface.
    reorganization = E_CHARGE**2 / (8 * math.pi * EPS0) * (.5 / radius) * (1 / optical - 1 / dielectric)
    rate = diffusion / radius * math.exp(-reorganization / (4 * KB * temperature))
    if not positive(rate):
        return None
    return {'rate_m_s': rate, 'outer_reorganization_J_mol': reorganization * NA,
            'method': 'Marcus outer-sphere contact barrier with assumed D/r prefactor', 'source': MARCUS,
            'limitations': ['Electrode electronic coupling, inner-sphere reorganization, adsorption and ion pairing unknown; screening only.']}


def exploratory_kinetic_start(candidate, diffusion, temperature, scan_rate):
    """Choose a separate scenario input with room for the default CV time-step resolution."""
    thermal_voltage = KB * temperature / E_CHARGE
    # Automatic discretization uses 20 steps per thermal voltage and D/k^2.
    # Half this kinetic threshold gives a factor-four timescale margin.
    limit = .5 * math.sqrt(20 * diffusion * scan_rate / thermal_voltage)
    return min(candidate, limit)
