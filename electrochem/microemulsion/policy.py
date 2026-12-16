"""Configuration and physical closure for fixed, homogenized microemulsions."""
from dataclasses import dataclass, fields
from hashlib import sha256
import math

from ..domain.schemas import Basis, Quantity, Record, Source
from ..general_cv import source_ok
from ..model import F, R, waveform
from ..multiphase import validate_phases

OW = "microemulsion_ow"
WO = "microemulsion_wo"
BI = "microemulsion_bicontinuous"
ROUTES = {OW, WO, BI}
SPECIES = ("oxidized", "reduced")
PHASES = ("water", "oil")
ASSUMPTIONS = {
    "fixed_homogenized_morphology", "dilute_constant_properties", "closed_planar_domain",
    "single_wetted_electrode_phase", "initial_partition_equilibrium",
    "supporting_electrolyte_no_migration", "no_convection_or_droplet_motion",
    "zero_resistance_capacitance_and_side_reactions",
}


def si(quantity, unit, basis=Basis.NONE, *, positive=False):
    if quantity.si_units != unit or quantity.basis != basis:
        raise ValueError(f"Expected {unit} with {basis.value} basis")
    value = quantity.si_value
    if positive and value <= 0:
        raise ValueError(f"Expected positive {unit}")
    return value


@dataclass(kw_only=True)
class Phase(Record):
    identity: str
    fraction: Quantity
    viscosity: Quantity | None = None
    density: Quantity | None = None


@dataclass(kw_only=True)
class DropletBin(Record):
    radius: Quantity
    share_of_disperse_volume: Quantity


@dataclass(kw_only=True)
class Solute(Record):
    identity: str
    charge: int
    initial_mixture_concentration: Quantity
    water_diffusivity: Quantity
    oil_diffusivity: Quantity
    oil_over_water_partition: Quantity
    water_basis_transfer: Quantity


@dataclass(kw_only=True)
class Configuration(Record):
    model_version: str
    source: Source
    assumptions: list[str]
    water: Phase
    oil: Phase
    surfactant_identity: str
    surfactant_concentration: Quantity
    cosurfactant_identity: str | None = None
    cosurfactant_concentration: Quantity | None = None
    pressure: Quantity | None = None
    interfacial_tension: Quantity | None = None
    droplet_bins: list[DropletBin] | None = None
    bicontinuous_area_density: Quantity | None = None
    connected_transport_factors: dict[str, Quantity] | None = None
    electrode_phase: str
    oxidized: Solute
    reduced: Solute
    electrons: int
    formal_potential: Quantity
    reference_electrode: str
    temperature: Quantity
    electrode_area: Quantity
    rate_constant: Quantity
    transfer_coefficient: Quantity
    start: Quantity
    vertex: Quantity
    scan_rate: Quantity
    length: Quantity
    time_step: Quantity
    grid_points: int


def prepare(q):
    """Return the legacy solver configuration and auditable morphology coefficients."""
    if q.model_version not in ROUTES or set(q.assumptions) != ASSUMPTIONS:
        raise ValueError("Declare all supported model assumptions and a recognized morphology")
    if not all(label.strip() for label in (q.water.identity, q.oil.identity, q.surfactant_identity,
                                            q.oxidized.identity, q.reduced.identity, q.reference_electrode)):
        raise ValueError("Missing component, species or potential-reference identity")
    if q.water.identity == q.oil.identity or q.oxidized.identity == q.reduced.identity:
        raise ValueError("Water and oil, and oxidized and reduced species must have distinct identities")
    if not 1 <= q.electrons <= 4 or q.oxidized.charge - q.reduced.charge != q.electrons:
        raise ValueError("Charge balance requires charge(Ox) - charge(Red) = electron count")
    si(q.surfactant_concentration, "mol/m3", Basis.MIXTURE, positive=True)
    if q.cosurfactant_identity is not None or q.cosurfactant_concentration is not None:
        if not q.cosurfactant_identity or not q.cosurfactant_identity.strip() or q.cosurfactant_concentration is None:
            raise ValueError("Co-surfactant identity and concentration must be specified together")
        si(q.cosurfactant_concentration, "mol/m3", Basis.MIXTURE, positive=True)
    for phase in (q.water, q.oil):
        if phase.viscosity is not None:
            si(phase.viscosity, "Pa s", positive=True)
        if phase.density is not None:
            si(phase.density, "kg/m3", positive=True)
    if q.pressure is not None:
        si(q.pressure, "Pa", positive=True)
    if q.interfacial_tension is not None and si(q.interfacial_tension, "N/m") < 0:
        raise ValueError("Interfacial tension must be nonnegative")

    fractions = {p: si(getattr(q, p).fraction, "1", Basis.VOLUME, positive=True) for p in PHASES}
    if abs(sum(fractions.values()) - 1) > 1e-10 or min(fractions.values()) < .02:
        raise ValueError("Phase volume fractions must sum to one, each at least 0.02 within this model")
    bicontinuous = q.model_version == BI
    factors = dict.fromkeys(PHASES, 1.)
    if bicontinuous:
        if q.droplet_bins is not None or q.bicontinuous_area_density is None or (
                set(q.connected_transport_factors or {}) != set(PHASES)):
            raise ValueError("Bicontinuous morphology requires area density and two connected transport factors")
        factors = {p: si(q.connected_transport_factors[p], "1", positive=True) for p in PHASES}
        if max(factors.values()) > 1 or q.electrode_phase not in PHASES:
            raise ValueError("Factors must be in (0, 1], with one declared electrode-contact phase")
        environments = [(p, p, fractions[p], None) for p in PHASES]
        area_density = si(q.bicontinuous_area_density, "1/m", positive=True)
        interfaces = [("water", "oil", area_density, None)]
    else:
        continuous, disperse = PHASES if q.model_version == OW else PHASES[::-1]
        if q.electrode_phase != continuous:
            raise ValueError(f"{q.model_version} requires the continuous {continuous} phase at the electrode")
        if q.bicontinuous_area_density is not None or q.connected_transport_factors is not None:
            raise ValueError("Connected-path inputs apply only to bicontinuous morphology")
        if not q.droplet_bins or not 1 <= len(q.droplet_bins) <= 4 or fractions[disperse] > .35:
            raise ValueError("Fixed spherical dispersion requires 1–4 bins and dispersed fraction at most 0.35")
        shares = [si(b.share_of_disperse_volume, "1", Basis.VOLUME, positive=True) for b in q.droplet_bins]
        if abs(sum(shares) - 1) > 1e-10:
            raise ValueError("Droplet bin shares must sum to one on a dispersed-volume basis")
        environments = [(continuous, continuous, fractions[continuous], None)]
        interfaces = []
        radii = set()
        for i, (bin_, share) in enumerate(zip(q.droplet_bins, shares, strict=True), 1):
            radius = si(bin_.radius, "m", positive=True)
            if not 1e-9 <= radius <= 1e-6 or radius in radii:
                raise ValueError("Supply distinct droplet radii within the 1 nm–1 µm model envelope")
            radii.add(radius)
            name = f"{disperse}_{i}"
            fraction = fractions[disperse] * share
            environments.append((name, disperse, fraction, radius))
            w, o = (continuous, name) if disperse == "oil" else (name, continuous)
            interfaces.append((w, o, 3 * fraction / radius, radius))

    temperature = si(q.temperature, "K", positive=True)
    length = si(q.length, "m", positive=True)
    step = si(q.time_step, "s", positive=True)
    area = si(q.electrode_area, "m2", positive=True)
    alpha = si(q.transfer_coefficient, "1")
    rate = si(q.scan_rate, "V/s", positive=True)
    start, vertex, e0 = (si(item, "V") for item in (q.start, q.vertex, q.formal_potential))
    k0 = si(q.rate_constant, "m/s", positive=True)
    if not (250 <= temperature <= 400 and 0 < alpha < 1 and 12 <= q.grid_points <= 192
            and 1e-6 <= length <= .1 and 0 < (start - vertex) * q.electrons * F / (R * temperature) <= 45
            and max(abs(start - e0), abs(vertex - e0)) * q.electrons * F / (R * temperature) <= 45
            and 1e-12 <= k0 <= .01 and 1e-12 <= area <= .1):
        raise ValueError("Temperature, area, grid, rate constant or descending/return scan outside bounded scope")
    half = (start - vertex) / rate
    if not math.isfinite(half / step) or not 12 <= math.ceil(half / step) <= 800:
        raise ValueError("Use 12–800 samples per half scan")
    if len(environments) * q.grid_points * (2 * math.ceil(half / step) + 1) > 180_000:
        raise ValueError("Baseline exceeds the profile storage budget")
    if not bicontinuous and max(radii) * 10 > length / (4 * q.grid_points):
        raise ValueError("Largest droplet radius must be at most one tenth of a fine-grid cell")

    solutes = {s: getattr(q, s) for s in SPECIES}
    partition = {s: si(x.oil_over_water_partition, "1", positive=True) for s, x in solutes.items()}
    diff = {s: {p: si(getattr(x, p + "_diffusivity"), "m2/s", positive=True)
                for p in PHASES} for s, x in solutes.items()}
    film = {s: si(x.water_basis_transfer, "m/s") for s, x in solutes.items()}
    initial = {s: si(x.initial_mixture_concentration, "mol/m3", Basis.MIXTURE) for s, x in solutes.items()}
    total = sum(initial.values())
    if (not 1e-9 <= total <= 50 or any(not 1e-4 <= k <= 1e4 for k in partition.values())
            or any(not 1e-14 <= d <= 1e-7 for phase in diff.values() for d in phase.values())
            or any(not 0 <= k <= .01 for k in film.values())):
        raise ValueError("Concentration, partition, diffusivity or transfer coefficient outside bounded scope")
    phase_by_name = {name: phase for name, phase, _, _ in environments}
    epsilon = {name: fraction for name, _, fraction, _ in environments}
    axial = {s: {name: diff[s][phase] * factors[phase] if radius is None else 0.
                 for name, phase, _, radius in environments} for s in SPECIES}

    edges, transfer = [], []
    for w, o, density, radius in interfaces:
        row = {"water": w, "oil": o, "area_density_m2_m3": density, "radius_m": radius,
               "effective_transfer_m_s": {}, "internal_diffusion_time_s": {}}
        rates = {}
        for s in SPECIES:
            k = partition[s]
            resistance = 0.
            if radius is not None:
                dispersed_phase = phase_by_name[o] if q.model_version == OW else phase_by_name[w]
                d = diff[s][dispersed_phase]
                resistance = radius / (5 * d * (k if q.model_version == OW else 1))
                row["internal_diffusion_time_s"][s] = radius**2 / (15 * d)
            effective = film[s] / (1 + film[s] * resistance)
            row["effective_transfer_m_s"][s] = effective
            rates[s] = density * effective * (1 / epsilon[w] + 1 / (k * epsilon[o]))
            if not math.isfinite(rates[s]) or rates[s] > 1e7:
                raise ValueError("Interfacial relaxation exceeds bounded stiffness scope")
        edges.append({"from": w, "to": o, "species_rates_s": rates})
        transfer.append(row)
    solver = {
        "electrolyte": {"temperature_K": temperature, "type": "conventional",
                        "redox_concentration_M": total / 1000, "chemical_loss_rate_s": 0.},
        "electrode": {"geometry": "planar_rectangle", "width_mm": math.sqrt(area) * 1000,
                      "height_mm": math.sqrt(area) * 1000, "electron_transfer_k0_m_s": k0,
                      "transfer_coefficient": alpha, "double_layer_capacitance_F_m2": 0.},
        "cell": {"diffusion_domain_um": length * 1e6, "uncompensated_resistance_ohm": 0.},
        "redox": {"electrons": q.electrons, "formal_potential_V": e0,
                  "initial_reduced_fraction": initial["reduced"] / total,
                  **{f"{s}_charge": solutes[s].charge for s in SPECIES}},
        "cv": {"start_V": start, "vertex_V": vertex, "end_V": start, "cycles": 1,
               "scan_rate_V_s": rate, "reference_electrode": q.reference_electrode},
        "numerics": {"grid_points": q.grid_points, "time_step_s": step, "electrode_boundary": "linear_face"},
        "transport": {"mode": "phase_resolved", "reference_environment": next(
            name for name, phase, _, _ in environments if phase == "water"),
            "electrode_environment": q.electrode_phase, "exchange": edges, "environments": [
                {"name": name, "fraction": fraction, **{f"partition_{s}": 1. if phase == "water" else partition[s]
                 for s in SPECIES}, **{f"diffusion_{s}_m2_s": axial[s][name] for s in SPECIES}}
                for name, phase, fraction, _ in environments]},
    }
    validate_phases(solver)
    return solver, {"phase_by_environment": phase_by_name, "environment_fractions": epsilon,
                    "partition_oil_over_water": partition, "effective_axial_diffusivity_m2_s": axial,
                    "total_area_density_m2_m3": sum(row["area_density_m2_m3"] for row in transfer),
                    "interfaces": transfer}


def authorize(request):
    """Use the generalized envelope with an explicit morphology and common assumed source."""
    if (not request.assumed_consent or request.numerics != "explicit" or request.formulation_context is not None
            or request.stokes_einstein or request.estimated_consent):
        raise ValueError("Microemulsion requires assumption consent and explicit grid, with no homogeneous property overrides")
    from ..generalized.policy import AuthorizedRun, _submitted_json
    raw = _submitted_json(request.configuration)
    submitted = sha256(raw.encode()).hexdigest()
    if request.expected_sha256 not in (None, submitted):
        raise ValueError("Submitted scientific configuration digest mismatch")
    q = Configuration.from_json(raw)
    if not source_ok(q.source) or q.source.conditions != {
        "formulation": request.formulation, "morphology": q.model_version,
        "temperature_K": si(q.temperature, "K"), "evidence": "assumed"
    }:
        raise ValueError("Provide a common assumed-input source matching formulation, morphology and temperature")
    solver, morphology = prepare(q)
    trace = waveform(solver)
    normalized = q.to_json()

    def evidence(node, path=""):
        if isinstance(node, Quantity):
            yield (path, "assumed", "unknown")
        elif isinstance(node, Record) and not isinstance(node, Source):
            for field in fields(node):
                yield from evidence(getattr(node, field.name), path + "/" + field.name)
        elif isinstance(node, dict):
            for key, item in sorted(node.items()):
                yield from evidence(item, path + "/" + key)
        elif isinstance(node, list):
            for i, item in enumerate(node):
                yield from evidence(item, path + f"/{i}")

    return AuthorizedRun(normalized, sha256(normalized.encode()).hexdigest(), submitted, q.model_version,
                         request.formulation, {"mode": "explicit", "grid_points": q.grid_points,
                         "sample_count": len(trace), "grid_spacing_m": si(q.length, "m") / q.grid_points,
                         "effective_time_step_s": float(trace[1, 0]), "morphology": morphology,
                         "electrode_phase": q.electrode_phase}, tuple(evidence(q)),
                         authorization_policy="microemulsion.homogenized.1")
