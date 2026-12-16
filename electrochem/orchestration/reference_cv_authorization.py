"""Exact synthetic formal CV benchmark only; never a real material approval."""
from dataclasses import dataclass
from .ideal_reference import authorize_reference, POLICY
from .interpretation import interpret
from .authorization import authorize
from ..general_cv import CVRequest, Species, ReactionSpec, VERSION, ASSUMPTIONS
from ..domain.schemas import Source, ParameterRecord, Quantity, Evidence, Applicability, Basis, Uncertainty

FORMULATION='ideal-synthetic-cv.v1'
POLICY_VERSION='reference-cv.authorization.v1'

@dataclass(frozen=True, slots=True)
class Decision:
    status: str
    reason: str
    configuration_sha256: str | None = None
    configuration_json: str | None = None
    estimated_path: str | None = None
    interval: tuple | None = None
    policy: str = POLICY_VERSION
    experimental_validity: str = 'NOT_VALIDATED'
    predictive_authorized: bool = False
    solver_execution: str = 'NOT_STARTED'
    numerical_verification: str = 'NOT_ESTABLISHED'
    model_discrepancy: str = 'UNKNOWN'


def reference_request():
    """Closed hypothetical redox-active spheres; all other inputs assumed."""
    ref=authorize_reference(scenario=POLICY, exploratory_consent=True, assumed_consent=True)
    if ref.status!='IDEAL_REFERENCE_READY': raise ValueError('reference failed')
    s=Source(source_id=FORMULATION, locator='fixed hypothetical benchmark', method='declared ideal assumptions', version='1', conditions=dict(formulation=FORMULATION,phase='bulk',temperature_K=300.))
    def p(name,x,u,b=Basis.NONE,identity=None):
        return ParameterRecord(name=name,quantity=Quantity(value=x,units=u,basis=b),source=s,evidence=Evidence.ASSUMED,applicability=Applicability.TARGET,origin='supplied',chemical_id=identity)
    a,b='synthetic_sphere_ox','synthetic_sphere_red'
    da=p('D_ox',ref.diffusivity,'m2/s',identity=a)
    da.evidence=Evidence.ESTIMATED
    da.source=Source(source_id=POLICY,locator='ideal reference drag mobility',method='Stokes-Einstein',version='1',conditions=s.conditions.copy())
    da.uncertainty=Uncertainty(kind='interval',lower=ref.interval[0],upper=ref.interval[1])
    da.limitations=['hypothetical continuum sphere only; model discrepancy unknown']
    return CVRequest(model_version=VERSION,species=[Species(species_id=a,phase='bulk',identity_state='user_confirmed',identity_source=s,charge=1,atoms=None,diffusivity=da,initial_concentration=p('c_ox',1e-12,'mol/m3',Basis.ENVIRONMENT,a)),Species(species_id=b,phase='bulk',identity_state='user_confirmed',identity_source=s,charge=0,atoms=None,diffusivity=p('D_red',ref.diffusivity,'m2/s',identity=b),initial_concentration=p('c_red',0.,'mol/m3',Basis.ENVIRONMENT,b))],reaction=ReactionSpec(reaction_id='hypothetical_pair',stoichiometry={a:-1,b:1},electrons=1,source=s,potential=p('E0',0.,'V'),potential_kind='formal',reference_electrode='hypothetical',activity_convention='concentration_formal',kinetic_model='concentration_bv',rate_constant=p('k0',1e-7,'m/s'),transfer_coefficient=p('alpha',.5,'1')),temperature=p('T',300.,'K'),area=p('A',1e-6,'m2'),length=p('L',1e-4,'m'),start=p('start',.1,'V'),vertex=p('vertex',-.1,'V'),end=p('end',.1,'V'),scan_rate=p('scan',.001,'V/s'),time_step=p('dt',.1,'s'),grid_points=100,cycles=1,assumptions=sorted(ASSUMPTIONS))


def authorize_reference_cv(raw, *, expected_sha256, exploratory_consent=False, assumed_consent=False):
    """Recompute closed reference; authorize only exact canonical snapshot.

    The explicit-input gate checks a shadow snapshot with the one estimated
    record represented as an assumed reference value. This shadow is never
    returned or dispatched; original estimate provenance remains intact.
    """
    def block(reason): return Decision('BLOCKED',reason)
    try:
        if exploratory_consent is not True or assumed_consent is not True: return block('both consents required')
        q=interpret(raw); fixed=reference_request(); r=interpret(fixed)
        if not q.proposal or q.errors or q.missing or q.unresolved or not r.proposal or r.errors or r.missing or r.unresolved: return block('invalid request')
        if q.configuration_sha256!=expected_sha256 or q.normalized_request_json!=r.normalized_request_json or q.configuration_sha256!=r.configuration_sha256: return block('exact reference snapshot required')
        shadow=CVRequest.from_json(q.normalized_request_json)
        shadow.species[0].diffusivity.evidence=Evidence.ASSUMED
        sr=interpret(shadow)
        gate=authorize(shadow,expected_sha256=sr.configuration_sha256,formulation=FORMULATION,exploratory_consent=True,assumed_consent=True)
        if gate.status!='EXPLORATORY_READY': return block('explicit input gate rejected reference')
        u=fixed.species[0].diffusivity.uncertainty
        return Decision('EXPLORATORY_READY','closed synthetic reference only; no dispatch',q.configuration_sha256,q.normalized_request_json,'/species/0/diffusivity',(u.lower,u.upper))
    except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError,RecursionError): return block('invalid reference request')
