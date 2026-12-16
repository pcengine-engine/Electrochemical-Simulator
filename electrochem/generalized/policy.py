"""Fail-closed authorization for the bounded, exploratory generalized CV routes."""

from dataclasses import dataclass
from hashlib import sha256
import json
import math
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ..activity_cv import ActivityCVRequest, VERSION as ACTIVITY
from ..domain.schemas import Applicability, Basis, Evidence, Experiment, Formulation, ParameterRecord, PhaseAssessment, Quantity, Source
from ..general_cv import CVRequest, VERSION as FORMAL, source_ok, value
from ..model import F, R
from ..orchestration.authorization import _authorize_configuration
from ..orchestration.interpretation import interpret, walk
from ..orchestration.model_qualification import qualify as qualify_stokes_einstein
from ..presolver.stokes_einstein import DiffusivityRequest, REQUIRED as DRAG_ASSUMPTIONS, screen as screen_stokes_einstein
from ..orchestration.property_models import REGISTRY, screen_model

POLICY = "generalized_cv.policy.2"
MAX_GRID = 512
MAX_HALF_STEPS = 4000
MAX_PROFILE_VALUES = 250_000
AVOGADRO_MOL_INV = 6.02214076e23
MAX_DRAG_OCCUPANCY = 0.01
CONFIGURATION_BYTES = 200_000
MODELS = {FORMAL: CVRequest, ACTIVITY: ActivityCVRequest}
CONVENTIONS = {
    ("formal", "concentration_formal", "concentration_bv"): FORMAL,
    ("standard", "constant_gamma_concentration_standard", "activity_bv"): ACTIVITY,
}
Label = Annotated[str, Field(min_length=1, max_length=256)]


class ScientificRejection(ValueError):
    def __init__(self, status, reason):
        super().__init__(reason)
        self.status = status


class FormulationContext(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)

    phase: Label | None = None
    electrode_geometry: Literal["planar"] | None = None
    electrode_material: Label | None = None
    migration: Literal["neglected_supporting_electrolyte"] | None = None
    convection: Literal["none"] | None = None
    resistance_ohm: Annotated[float, Field(ge=0, le=0, allow_inf_nan=False)] | None = None
    composition: dict[str, Any] | None = None
    experiment: dict[str, Any] | None = None
    phase_assessment: dict[str, Any] | None = None
    ph: Annotated[float, Field(allow_inf_nan=False)] | None = None
    equilibration: Label | None = None



class StokesEinsteinBinding(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)

    species_id: Label
    inputs: dict[str, Any]
    no_known_strong_solute_interactions: bool = False


class GeneralizedRequest(BaseModel):
    """Only structured declarations can enter the generalized execution boundary."""

    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)

    configuration: dict[str, Any]
    formulation: Label
    formulation_context: FormulationContext | None = None
    exploratory_consent: bool
    assumed_consent: bool
    estimated_consent: bool = False
    stokes_einstein: Annotated[list[StokesEinsteinBinding], Field(max_length=2)] = Field(default_factory=list)
    expected_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")] | None = None
    numerics: Literal["automatic", "explicit"] = "automatic"


@dataclass(frozen=True, slots=True)
class AuthorizedRun:
    configuration_json: str
    configuration_sha256: str
    submitted_configuration_sha256: str
    model_version: str
    formulation: str
    numerical_setup: dict
    parameter_evidence: tuple[tuple[str, str, str], ...]
    authorization_policy: str = POLICY
    status: str = "EXPLORATORY_READY"
    experimental_validity: str = "NOT_VALIDATED"
    predictive_authorized: bool = False


def _submitted_json(config):
    for _ in walk(config):
        pass
    raw = json.dumps(config, sort_keys=True, allow_nan=False)
    if len(raw.encode("utf-8")) > CONFIGURATION_BYTES:
        raise ValueError("Scientific configuration exceeds the input limit")
    return raw


def _parameter(data, unit, **kwargs):
    return value(ParameterRecord.from_dict(data), unit, **kwargs)


def _route(config):
    declared = config.get("model_version")
    if "model_version" in config and (type(declared) is not str or declared not in MODELS):
        raise ScientificRejection("PHYSICS_UNSUPPORTED", "Only the planar homogeneous formal and constant-activity CV routes are supported")
    reaction = config["reaction"]
    convention = tuple(reaction.get(key) for key in ("potential_kind", "activity_convention", "kinetic_model"))
    if not all(type(item) is str for item in convention) or convention not in CONVENTIONS:
        raise ScientificRejection("MODEL_NOT_APPLICABLE", "A supported exact potential, activity and kinetic convention is required")
    selected = CONVENTIONS[convention]
    if declared is not None and declared != selected:
        raise ScientificRejection("EVIDENCE_CONFLICT", "Declared model version conflicts with reaction conventions")
    config["model_version"] = selected
    return selected


def _check_context(config, context):
    if context is None:
        return None
    normalized = context.model_dump()
    if context.composition is not None:
        formulation = Formulation.from_dict(context.composition)
        components = formulation.components
        if (not components or len({component.name.casefold() for component in components}) != len(components)
                or any(not component.name.strip() or not component.chemical_id
                       or component.amount.basis == Basis.UNKNOWN or component.amount.si_value < 0
                       for component in components)):
            raise ValueError("Composition requires distinct named components, identities and explicit nonnegative basis")
        if formulation.temperature.si_value != _parameter(config["temperature"], "K"):
            raise ValueError("Composition temperature conflicts with solver temperature")
        normalized["composition"] = formulation.to_dict()
    if context.experiment is not None:
        experiment = Experiment.from_dict(context.experiment)
        if (experiment.geometry != "planar"
                or experiment.reference_electrode != config["reaction"]["reference_electrode"]
                or experiment.cycles != config["cycles"]
                or (context.electrode_material and experiment.electrode_material != context.electrode_material)
                or any(getattr(experiment, field).si_value != _parameter(config[field], unit)
                       for field, unit in (("start", "V"), ("vertex", "V"), ("end", "V"), ("scan_rate", "V/s")))):
            raise ValueError("Experiment geometry, reference, waveform or material conflicts with solver request")
        for name, quantity in experiment.geometry_inputs.items():
            if name != "area" or quantity.si_units != "m2" or not math.isclose(quantity.si_value, _parameter(config["area"], "m2"), rel_tol=2e-15):
                raise ValueError("Unsupported or conflicting experiment geometry input")
        if experiment.compensation is not None and experiment.compensation != "none":
            raise ValueError("Compensated experimental resistance is outside this zero-resistance route")
        normalized["experiment"] = experiment.to_dict()
    if context.phase_assessment is not None:
        phase = PhaseAssessment.from_dict(context.phase_assessment)
        if (phase.morphology != "unknown" or phase.macroscopic_phase_count not in (None, 1)
                or phase.transport_environment_fractions):
            raise ScientificRejection("PHYSICS_UNSUPPORTED", "Observed structured or multiphase transport requires a separately qualified route")
        normalized["phase_assessment"] = phase.to_dict()
    if context.phase is not None and any(s.get("phase") != context.phase for s in config["species"]):
        raise ScientificRejection("EVIDENCE_CONFLICT", "Declared formulation phase conflicts with species phase")
    if context.electrode_material is not None:
        for path, entry in walk(config):
            if isinstance(entry, dict) and {"source_id", "locator", "method", "conditions"} <= entry.keys():
                stated = entry["conditions"].get("electrode_material")
                if stated is not None and stated != context.electrode_material:
                    raise ValueError("Electrode material conflicts with source conditions at " + path)
    return normalized


class PropertyScreeningRequest(BaseModel):
    """Offline property screening with typed, provider-owned declarations."""

    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)

    model: Label
    inputs: dict[str, Any]


def screen_property(request: PropertyScreeningRequest) -> dict:
    """Return a versioned, explicitly non-executable registry result."""
    try:
        spec = REGISTRY.get(request.model)
        if spec is None:
            raise ValueError("Unsupported offline property screening model")
        raw = _submitted_json(request.inputs)
        typed = spec.request_type.from_json(raw)
        records = screen_model(spec.identifier, typed)
        has_estimate = all(record.quantity is not None for record in records)
        return {
            "status": "SCREENED_ONLY" if has_estimate else "UNRESOLVED",
            "model": spec.identifier, "scope": spec.scope,
            "request_sha256": sha256(raw.encode("utf-8")).hexdigest(),
            "records": [record.to_dict() for record in records],
            "property_execution_authorized": False, "experimental_validity": "NOT_VALIDATED",
            "predictive_authorized": False,
        }
    except (KeyError, TypeError, ArithmeticError, AttributeError, RecursionError) as exc:
        raise ValueError("Malformed or unsupported property screening request") from exc


def _input_scales(config):
    start = _parameter(config["start"], "V")
    vertex = _parameter(config["vertex"], "V")
    end = _parameter(config["end"], "V")
    rate = _parameter(config["scan_rate"], "V/s", positive=True)
    temperature = _parameter(config["temperature"], "K", positive=True)
    electrons = config["reaction"]["electrons"]
    if (start != end or start == vertex or type(config["cycles"]) is not int or config["cycles"] != 1
            or type(electrons) is not int or electrons < 1):
        raise ValueError("A single complete triangular cycle and explicit positive electron count are required")
    leg_s = abs(vertex - start) / rate
    thermal_v = R * temperature / (electrons * F)
    if not math.isfinite(leg_s) or leg_s <= 0 or not math.isfinite(thermal_v) or thermal_v <= 0:
        raise ValueError("Invalid physical time or thermal potential scale")
    return leg_s, thermal_v, rate, temperature


def _generated_parameter(name, scalar, unit, source):
    return ParameterRecord(
        name=name, quantity=Quantity(value=scalar, units=unit, basis=Basis.NONE),
        source=source, evidence=Evidence.ASSUMED, applicability=Applicability.TARGET, origin="supplied",
        limitations=["Generated numerical starting value requiring numerical verification"],
    ).to_dict()


def _bind_stokes_einstein(config, request, temperature, context):
    if not request.stokes_einstein:
        return {}
    if not request.estimated_consent or not request.assumed_consent:
        raise ScientificRejection("PROPERTY_UNRESOLVED", "Stokes–Einstein requires explicit estimate and assumption consent")
    if not context or not context["composition"] or not context["phase"] or not context["phase_assessment"]:
        raise ScientificRejection("INPUT_INCOMPLETE", "Drag estimates require an explicit composition and sourced homogeneous phase")
    phase = PhaseAssessment.from_dict(context["phase_assessment"])
    composition_hash = sha256(_submitted_json(context["composition"]).encode()).hexdigest()
    conditions = {"formulation": request.formulation, "phase": context["phase"], "temperature_K": temperature,
                  "formulation_composition_sha256": composition_hash}
    if (phase.macroscopic_phase_count != 1 or not source_ok(phase.source)
            or any(phase.source.conditions.get(key) != item for key, item in conditions.items())):
        raise ScientificRejection("EVIDENCE_CONFLICT", "Single homogeneous phase source must match the composition, phase, formulation and temperature")
    species_by_id = {entry["species_id"]: entry for entry in config["species"]}
    pair_loading = math.fsum(
        _parameter(entry["initial_concentration"], "mol/m3", basis=Basis.ENVIRONMENT, nonnegative=True)
        for entry in species_by_id.values()
    )
    resolved = {}
    for binding in request.stokes_einstein:
        species = species_by_id.get(binding.species_id)
        if species is None or binding.species_id in resolved:
            raise ScientificRejection("EVIDENCE_CONFLICT", "Each drag estimate requires a distinct declared species")
        existing = species.get("diffusivity")
        if "diffusivity" in species:
            existing = ParameterRecord.from_dict(existing)
            if existing.evidence != Evidence.UNRESOLVED or existing.conflicts or not existing.active:
                raise ScientificRejection("EVIDENCE_CONFLICT", "A drag estimate cannot replace supplied, conflicted or disabled diffusivity")
        inputs = DiffusivityRequest.from_json(_submitted_json(binding.inputs))
        if (inputs.phase != species["phase"] or inputs.domain != "homogeneous_liquid"
                or set(inputs.assumptions) != DRAG_ASSUMPTIONS):
            raise ScientificRejection("MODEL_NOT_APPLICABLE", "Drag model requires explicit ideal homogeneous dilute tracer assumptions and phase")
        if not binding.no_known_strong_solute_interactions:
            raise ScientificRejection("MODEL_NOT_APPLICABLE", "Drag estimate requires an explicit declaration of no known strong solute interactions")
        if any(p.source is None or p.source.conditions.get("formulation_composition_sha256") != composition_hash
               for p in inputs.inputs.parameters):
            raise ScientificRejection("EVIDENCE_CONFLICT", "Drag dependencies are not bound to the declared composition snapshot")
        screened = screen_stokes_einstein(inputs)
        if screened.quantity is None:
            raise ScientificRejection("PROPERTY_UNRESOLVED", "Stokes–Einstein screening refused. " + "; ".join(screened.limitations))
        hydrodynamic_radius = next(p for p in inputs.inputs.parameters if p.name == "hydrodynamic_radius")
        radius_bounds = hydrodynamic_radius.normalized_uncertainty()
        radius = radius_bounds["upper"] if radius_bounds else hydrodynamic_radius.quantity.si_value
        # Inventory-scale dilution guard using the target size and potential pair conversion.
        # This volume indicator does not bound local concentration or nonideality.
        occupancy = pair_loading * AVOGADRO_MOL_INV * (4 * math.pi / 3) * radius**3
        if not math.isfinite(occupancy) or occupancy > MAX_DRAG_OCCUPANCY:
            raise ScientificRejection("MODEL_NOT_APPLICABLE", "Nominal redox inventory and upper drag radius exceed the dilute-tracer volume indicator")
        candidate = ParameterRecord.from_json(screened.to_json())
        candidate.applicability = Applicability.TARGET
        candidate.origin = "effective"
        candidate.applicability_reason = "Conditional applicability to this declared ideal homogeneous drag configuration"
        candidate.limitations = [
            "Exploratory configuration-specific Stokes–Einstein estimate under the declared ideal assumptions",
            "Interval propagates the stated joint input bounds. Model discrepancy is unknown",
            "Physical applicability declarations are not experimental validation",
        ]
        candidate.source.conditions = {
            "formulation": request.formulation, "phase": inputs.phase, "temperature_K": temperature,
            "input_request_sha256": sha256(inputs.to_json().encode()).hexdigest(),
        }
        species["diffusivity"] = candidate.to_dict()
        resolved[binding.species_id] = (inputs, screened, occupancy)
    return resolved


def _authorize_properties(typed, interpreted, request, estimated):
    """Qualify the effective estimates and check all remaining explicit records."""
    configuration = interpreted.normalized_request_json
    digest = interpreted.configuration_sha256
    estimates = []
    verified_records = {}
    for index, species in enumerate(typed.species):
        if species.species_id not in estimated:
            continue
        inputs, screened, occupancy = estimated[species.species_id]
        verified = qualify_stokes_einstein(
            configuration, species.species_id, inputs, expected_sha256=digest,
            formulation=request.formulation, assumed_consent=request.assumed_consent,
        )
        if verified.status != "CONDITIONAL_MATH_QUALIFIED":
            raise ScientificRejection("PROPERTY_UNRESOLVED", "Stokes–Einstein estimate prequalification failed. " + verified.reason)
        path = f"/species/{index}/diffusivity"
        verified_records[path] = species.diffusivity.to_json()
        estimates.append({
            "species_id": species.species_id, "parameter_path": path,
            "status": "CONDITIONAL_EXPLORATORY_AUTHORIZED", "qualification_policy": verified.policy,
            "configuration_sha256": digest, "dependency_sha256": dict(verified.dependency_hashes),
            "nominal_m2_s": verified.nominal, "input_interval_m2_s": list(verified.input_interval),
            "model_discrepancy": verified.model_discrepancy, "original_screening_record": screened.to_dict(),
            "inventory_volume_indicator": occupancy, "inventory_volume_indicator_limit": MAX_DRAG_OCCUPANCY,
        })
    explicit = _authorize_configuration(
        configuration, expected_sha256=digest, formulation=request.formulation,
        exploratory_consent=request.exploratory_consent, assumed_consent=request.assumed_consent,
        verified_estimates=verified_records,
    )
    if explicit.status != "EXPLORATORY_READY":
        reason = "; ".join(explicit.reasons)
        state = "EVIDENCE_CONFLICT" if "incompatible declared conditions" in reason else "PROPERTY_UNRESOLVED"
        raise ScientificRejection(state, "Generalized property or model authorization blocked. " + reason)
    return explicit.evidence, estimates


def _automatic(config, leg_s, thermal_v, scan_rate, temperature, formulation, estimated):
    """Suggest bounded uniform-grid settings using declared transport scales."""
    species = config["species"]
    if not isinstance(species, list) or len(species) != 2:
        raise ScientificRejection("PHYSICS_UNSUPPORTED", "Automatic setup requires exactly two declared homogeneous species")
    for entry in species:
        if "diffusivity" not in entry:
            raise ScientificRejection("PROPERTY_UNRESOLVED",
                                      f"Provide phase-matched diffusivity for {entry.get('species_id', 'species')}")
    diffusivities = [_parameter(s["diffusivity"], "m2/s", positive=True) for s in species]
    for s in species:
        record = ParameterRecord.from_dict(s["diffusivity"])
        if s["species_id"] not in estimated and (record.origin != "supplied" or record.evidence not in (
                Evidence.MEASURED, Evidence.LITERATURE, Evidence.ASSUMED)):
            raise ScientificRejection("PROPERTY_UNRESOLVED", "Automatic setup requires supplied diffusivities. Property screening is separate.")
    # sqrt factors separately resist underflow on otherwise representable scales.
    duration_scale = math.sqrt(leg_s) * math.sqrt(2)
    fast = math.sqrt(max(diffusivities)) * duration_scale
    slow = math.sqrt(min(diffusivities)) * duration_scale
    if not all(math.isfinite(scale) and scale > 0 for scale in (fast, slow)):
        raise ValueError("Unrepresentable diffusion scale")
    source = Source(
        source_id=POLICY, locator="uniform grid and full-cycle diffusion scales",
        method="deterministic starting-grid prescription", version="1",
        conditions={"formulation": formulation, "phase": species[0]["phase"],
                    "temperature_K": temperature},
    )
    generated = ["grid_points", "time_step"]
    replaced = [field for field in generated if field in config]
    if "grid_points" in config and type(config["grid_points"]) is not int:
        raise ValueError("Submitted grid points must be an integer")
    if "time_step" in config:
        _parameter(config["time_step"], "s", positive=True)
    if "length" in config:
        length = _parameter(config["length"], "m", positive=True)
    else:
        length = 6 * fast
        config["length"] = _generated_parameter("numerical_domain_length", length, "m", source)
        generated.append("length")
    grid = max(48, math.ceil(12 * (length / slow)))
    # Limit potential movement per step to 5% of thermal voltage.
    kinetic_rate = _parameter(config["reaction"]["rate_constant"], "m/s", positive=True)
    kinetic_time = (math.sqrt(min(diffusivities)) / kinetic_rate) ** 2
    if not math.isfinite(kinetic_time) or kinetic_time <= 0:
        raise ValueError("Unrepresentable kinetic diffusion timescale")
    half_steps = max(80, math.ceil(20 * ((leg_s * scan_rate) / thermal_v)), math.ceil(leg_s / kinetic_time))
    if grid > MAX_GRID or half_steps > MAX_HALF_STEPS:
        raise ScientificRejection("NUMERICAL_QUALIFICATION_REQUIRED", "Automatic starting grid exceeds the authorized resource envelope")
    dt = math.nextafter(leg_s / half_steps, math.inf)
    config["grid_points"] = grid
    config["time_step"] = _generated_parameter("numerical_time_step", dt, "s", source)
    return {"generated_fields": generated, "replaced_submitted_fields": replaced,
            "maximum_diffusion_scale_m": fast, "minimum_diffusion_scale_m": slow,
            "thermal_potential_V": thermal_v, "kinetic_diffusion_time_s": kinetic_time}


def authorize_request(request: GeneralizedRequest) -> AuthorizedRun:
    """Bind declarations, numerical choices and explicitly qualified drag estimates."""
    if type(request) is not GeneralizedRequest or request.exploratory_consent is not True:
        raise ValueError("Explicit exploratory execution consent is required")
    try:
        from ..microemulsion.policy import ROUTES as MICROEMULSION_ROUTES, authorize as authorize_microemulsion
        model = request.configuration.get("model_version")
        if isinstance(model, str) and model in MICROEMULSION_ROUTES:
            return authorize_microemulsion(request)
        raw = _submitted_json(request.configuration)
        submitted = sha256(raw.encode("utf-8")).hexdigest()
        if request.expected_sha256 is not None and request.expected_sha256 != submitted:
            raise ScientificRejection("EVIDENCE_CONFLICT", "Submitted scientific configuration digest mismatch")
        config = json.loads(raw)
        model_was_inferred = "model_version" not in config
        model = _route(config)
        context = _check_context(config, request.formulation_context)
        leg_s, thermal_v, rate, temperature = _input_scales(config)
        estimated = _bind_stokes_einstein(config, request, temperature, context)
        setup = {"mode": request.numerics, "generated_fields": [], "replaced_submitted_fields": [],
                 "model_version_inferred": model_was_inferred,
                 "formulation_context": context,
                 "boundary_conditions": {"electrode": "Stoichiometric Butler–Volmer flux",
                                         "outer": "Zero normal species flux"},
                 "initial_conditions": "Uniform declared concentrations per species",
                 "verification_requirements": ["Discrete physics audit", "Independent spatial, temporal and domain refinement"]}
        if request.numerics == "automatic":
            if request.assumed_consent is not True:
                raise ValueError("Automatic numerical setup requires assumed-input consent")
            setup.update(_automatic(config, leg_s, thermal_v, rate, temperature, request.formulation, estimated))
        interpreted = interpret(_submitted_json(config))
        if interpreted.proposal is None or interpreted.errors or interpreted.missing or interpreted.unresolved:
            problems = (*interpreted.errors, *interpreted.missing, *interpreted.unresolved)
            state = "INPUT_INCOMPLETE" if interpreted.missing or interpreted.unresolved else "MODEL_NOT_APPLICABLE"
            raise ScientificRejection(state, "Invalid scientific configuration. " + "; ".join(problems))
        typed = MODELS[model].from_json(interpreted.normalized_request_json)
        dx = value(typed.length, "m", positive=True) / typed.grid_points
        dt = value(typed.time_step, "s", positive=True)
        if not math.isfinite(dx) or dx <= 0:
            raise ValueError("Unrepresentable grid spacing")
        steps = max(2, math.ceil(leg_s / dt))
        profile_count = typed.grid_points * (2 * steps + 1)
        if typed.grid_points > MAX_GRID or steps > MAX_HALF_STEPS or profile_count > MAX_PROFILE_VALUES:
            raise ScientificRejection("NUMERICAL_QUALIFICATION_REQUIRED", "Starting discretization exceeds the authorized resource envelope")
        evidence, estimates = _authorize_properties(typed, interpreted, request, estimated)
        setup["estimated_properties"] = estimates
        setup.update(grid_points=typed.grid_points, grid_spacing_m=dx, requested_time_step_s=dt,
                     effective_time_step_s=leg_s / steps, domain_length_m=typed.length.quantity.si_value,
                     leg_steps=steps, sample_count=2 * steps + 1, grid_sample_product=profile_count)
        return AuthorizedRun(interpreted.normalized_request_json, interpreted.configuration_sha256, submitted,
                             model, request.formulation, setup, evidence)
    except (KeyError, TypeError, ArithmeticError, AttributeError, RecursionError) as exc:
        raise ScientificRejection("INPUT_INCOMPLETE",
                                  "Malformed, incomplete or unrepresentable scientific configuration") from exc
