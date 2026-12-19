"""Versioned offline chemical identities. Role suggestions describe possible uses."""

from dataclasses import dataclass
from types import MappingProxyType


VERSION = 'formulation-identities.v1'
ROLES = ('electroactive species', 'solvent', 'cosolvent', 'supporting salt', 'surfactant', 'buffer', 'additive', 'unknown')


@dataclass(frozen=True)
class ChemicalIdentity:
    canonical_id: str
    name: str
    formula: str
    charge: int
    atoms: tuple[tuple[str, int], ...]
    aliases: tuple[str, ...]
    roles: tuple[str, ...]
    locator: str
    cas: str | None = None
    inchikey: str | None = None
    confirmation: str = 'registry_confirmed'


IDENTITIES = MappingProxyType({item.canonical_id: item for item in (
    ChemicalIdentity('pubchem:11074', 'N-Methylphthalimide', 'C9H7NO2', 0,
                     (('C', 9), ('H', 7), ('N', 1), ('O', 2)), ('NMPI',), ('electroactive species',),
                     'https://pubchem.ncbi.nlm.nih.gov/compound/11074'),
    ChemicalIdentity('pubchem:962', 'Water', 'H2O', 0, (('H', 2), ('O', 1)), (),
                     ('solvent', 'cosolvent'), 'https://pubchem.ncbi.nlm.nih.gov/compound/962', '7732-18-5'),
    ChemicalIdentity('pubchem:1140', 'Toluene', 'C7H8', 0, (('C', 7), ('H', 8)), ('Methylbenzene',),
                     ('solvent', 'cosolvent'), 'https://pubchem.ncbi.nlm.nih.gov/compound/1140', '108-88-3'),
    ChemicalIdentity('pubchem:3423265', 'Sodium dodecyl sulfate', 'C12H25NaO4S', 0,
                     (('C', 12), ('H', 25), ('Na', 1), ('O', 4), ('S', 1)),
                     ('SDS', 'SLS', 'Sodium lauryl sulfate'), ('surfactant',),
                     'https://pubchem.ncbi.nlm.nih.gov/compound/3423265', '151-21-3'),
    ChemicalIdentity('pubchem:5234', 'Sodium chloride', 'NaCl', 0, (('Na', 1), ('Cl', 1)), ('NaCl salt',),
                     ('supporting salt',), 'https://pubchem.ncbi.nlm.nih.gov/compound/5234', '7647-14-5'),
    ChemicalIdentity('cas:71-23-8', '1-Propanol', 'C3H8O', 0, (('C', 3), ('H', 8), ('O', 1)),
                     ('Propanol', 'n-Propanol', 'Propan-1-ol'), ('solvent', 'cosolvent'),
                     'https://webbook.nist.gov/cgi/cbook.cgi?ID=C71238', '71-23-8'),
    ChemicalIdentity('cas:67-63-0', '2-Propanol', 'C3H8O', 0, (('C', 3), ('H', 8), ('O', 1)),
                     ('Propanol', 'Isopropanol', 'Propan-2-ol'), ('solvent', 'cosolvent'),
                     'https://webbook.nist.gov/cgi/cbook.cgi?ID=C67630', '67-63-0'),
    ChemicalIdentity('pubchem:439210', 'Ferricyanide ion', 'C6FeN6-3', -3, (('C', 6), ('Fe', 1), ('N', 6)),
                     ('Ferricyanide', 'Hexacyanoferrate(III)'), ('electroactive species',),
                     'https://pubchem.ncbi.nlm.nih.gov/compound/439210'),
    ChemicalIdentity('pubchem:9552077', 'Ferrocyanide ion', 'C6FeN6-4', -4, (('C', 6), ('Fe', 1), ('N', 6)),
                     ('Ferrocyanide', 'Hexacyanoferrate(II)'), ('electroactive species',),
                     'https://pubchem.ncbi.nlm.nih.gov/compound/9552077'),
    ChemicalIdentity('synthetic_sphere_ox', 'Synthetic oxidized sphere', 'X', 1, (('X', 1),), (),
                     ('electroactive species',), 'electrochem/orchestration/reference_cv_authorization.py'),
    ChemicalIdentity('synthetic_sphere_red', 'Synthetic reduced sphere', 'X', 0, (('X', 1),), (),
                     ('electroactive species',), 'electrochem/orchestration/reference_cv_authorization.py'),
)})


def recognize(query, chemical_id=None, *, formula=None, charge=None):
    """Resolve exact identifiers, names and case-sensitive formulae without fuzzy promotion."""
    normalized = ' '.join(query.split())
    name = normalized.casefold()
    matches = [
        item for item in IDENTITIES.values()
        if name and (
            normalized == item.formula
            or name in {v.casefold() for v in (item.canonical_id, item.name, *item.aliases, item.cas, item.inchikey) if v}
        )
    ]
    filtered = [item for item in matches if (
        (chemical_id is None or chemical_id == item.canonical_id)
        and (formula is None or formula == item.formula)
        and (charge is None or charge == item.charge)
    )]
    if chemical_id and chemical_id not in IDENTITIES:
        status = 'NOT_FOUND'
    elif (matches and not filtered) or (chemical_id and normalized and not matches):
        status = 'CONFLICT'
    else:
        status = {0: 'NOT_FOUND', 1: 'EXACT_MATCH'}.get(len(filtered), 'AMBIGUOUS')
    return {'raw': query, 'normalized': normalized, 'status': status,
            'candidates': tuple(filtered if status != 'CONFLICT' else matches)}
