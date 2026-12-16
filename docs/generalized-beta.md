# PHYSIMESH generalized exploratory Beta

The generalized workbench adds a separately authorized planar single-pair
workflow. The original reference workspace and its release verdict are
retained. Select **Generalized electrolyte** from the workbench after launch.
The browser edits structured JSON. Natural-language intake on the original
workspace remains a limited deterministic parser.

## Linux setup

Install on Linux x86-64 with Python 3.12, Bash and util-linux. From the
unpacked package run `scripts/install_beta.sh`, then
`scripts/launch_beta.sh`. Open the local workbench at
`http://127.0.0.1:8711`. The launcher keeps the authenticated API and
private project and job databases on loopback. Its token remains in the
server processes.

## Scientific workflow

Load one of the editable hypothetical examples or supply your own
structured request. The existing domain records define species, reaction,
quantity units and bases, source records and experimental conditions.
Optional formulation context binds composition fractions, temperature,
phase assessment, electrode and waveform metadata. Automatic selection
matches the declared formal or constant-activity thermodynamic and kinetic
conventions. It cannot infer identity, properties or reaction mechanisms.
When changing a property, update its evidence and applicability conditions
before requesting new authorization.

Review the configuration-specific quantities, solver route, conditions and
automatic grid. The starting grid uses declared diffusion, thermal-potential
and kinetic-diffusion scales. The solver applies uniform initial
concentrations, stoichiometric electrode reaction flux and a zero-flux
outer boundary. The worker repeats authorization for the exact request and
source immediately before running. Closed-system numerical assumptions
require explicit consent. Persistence and cancellation use the existing
local worker and database. Restart can rerun a whole interrupted job under
the same source binding. Individual finite-volume steps have no checkpoint.

Physical audits reconstruct the existing discrete laws. The exploratory
screen compares two independent refinements of each numerical axis with a
1% relative screen, applied as a diagnostic to this implemented method.
Missing sampled peaks leave the refinement screen unresolved. This
screen supplies no experimental or general applicability certificate.
Reports and plots read verified stored results without dispatching the solver.

## Calculated diffusivity

Load the hypothetical calculated diffusivity example, then edit the
Stokes–Einstein inputs in the scientific request. Provide temperature, dynamic
viscosity, hydrodynamic radius and their joint bounds and provenance. Bind the
dependency sources to the declared composition and phase and match the radius
identity to its redox species. Review whether the actual formulation supports
the dilute tracer, homogeneous Newtonian liquid, continuum hydrodynamics,
no-slip spherical effective-radius and thermal-equilibrium assumptions. The
inventory-scale dilution guard screens gross violations. It supplies no
local concentration or interaction bound.

Select exploratory estimate consent and review the configuration before running.
The workbench displays the evaluated estimate, dependency evidence, propagated
input interval and unknown model discrepancy. The worker checks the scientific
request, normalized configuration, source and estimate before execution. The
registry property-screening action continues to return screening evidence only.

## Capability boundaries

| Capability | Scope |
| --- | --- |
| Formal or constant-activity homogeneous CV | Two species, a single balanced 1:1 redox pair, planar diffusion, one complete triangular cycle, negligible migration and convection, zero resistance and capacitance |
| Supplied properties | Evidence-bearing measured, literature or explicitly assumed inputs with matching declarations. Declarations require user provenance and do not authenticate a source. |
| Configuration-authorized diffusivity | Conditional Stokes–Einstein estimate for a homogeneous dilute-tracer declaration with exact provenance and explicit consent. The solver record retains the estimated classification. |
| Calculated screening | Conductivity, resistance, partition, equilibrium distribution and effective transport remain screening-only for the supported CV routes. |
| Core results | Current and charge, resolved sampled peaks, concentration profiles and contours, flux, inventory, residuals, and supported equilibrium diagnostics |
| Reports and comparisons | Stored JSON and PDF, with a compatible user-supplied CSV and metadata if available. Independent measured validation remains open. |
| Unsupported execution | Shared species or multiple reactions, coupled transport, migration, convection, structured or multiphase morphology, unsupported geometries, kinetic inference, and generalized uncertainty |
| Original reference | Its separate, authenticated reference policy and uncertainty workflow are preserved. |

The original release stays `BETA_RELEASE_BLOCKED`. Experimental validity
remains `NOT_VALIDATED`, `predictive_authorized=False`, and the original
qualification and research limitations remain open.
