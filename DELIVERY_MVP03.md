# PHYSIMESH MVP 0.3 Alpha — implementation and verification report

PhysiCore Engine. Numerical verification release; experimental validation is not established. Complete source, tests, installer launchers, configuration, raw evidence and plots accompany this report.

## Implemented mathematics

Phase concentrations use finite-volume backward Euler diffusion, linear phase exchange and optional first-order reduced-species loss. Units are SI internally: concentration mol/m³, diffusion m²/s, lengths m, time s, current A. The outer boundary is no-flux. The electrode uses the half-cell diffusion resistance; geometries are planar approximations with configurable area, not resolved disk edges.

The positive reduction flux r has Butler–Volmer form r = ka cO,s - kb cR,s, with ka = k0 exp(-alpha nF eta/RT)/epsilon and kb = k0 exp((1-alpha)nF eta/RT)/epsilon. The assembled transport solution gives cO,s = A - hO r and cR,s = B + hR r. Exact elimination gives r = (ka A - kb B)/(1 + ka hO + kb hR). Positive algebraic reconstructions and log-scaled rates avoid cancellation and exponent overflow without clipping overpotential. See electrochem/numerical.py and electrochem/multiphase.py.

Faradaic current is IF = -nFA r, summed over electroactive phases. The scalar electrical solve enforces Eint = Eapplied - Ru Itotal, including enabled empirical background and constant-capacitance current. Root failures are explicit. Concentration, face, BV, linear-system, mass, charge and iR residuals are exported. Only declared roundoff-scale concentration corrections are permitted and their inventory is recorded.

Composition-dependent conductivity and partitioning pathways from MVP 0.2 are preserved; assumed densities, mobilities, phase fractions and coefficients remain assumptions. Mass compositions must be converted explicitly using densities, never silently interpreted as volume fractions. Microemulsion stability and activity models are not established by these calculations.

The equation-by-equation implementation/input/output/test registry is reports/mvp03/equation_registry.yaml. Acceptance observations link actual numerical errors and criteria to tests. Named initial states replace benchmark monkey-patching. Peak extraction uses branch-aware quadratic interpolation with sample brackets; endpoints and flat intervals are unresolved rather than given invented precision.

## Executed verification evidence

Baseline: 51 tests passed. Final complete suite: 73 passed, one skipped in 33.70 s. The acceptance subset executed 19 passed, one conditional graded-mesh skip in 1.65 s. JUnit, console logs, numeric observations and source-linked certificates are saved. A skipped test is not a scientific pass.

The illustrative planar reference is examples/mvp03_alpha.yaml: 298.15 K, 1 mM redox, D=1e-9 m²/s, k0=0.01 m/s, 0.1 V/s, initially oxidized, no loss, Ru=0, 600 µm truncation domain. These are illustrative inputs, not measured NMPI/Peng parameters. Independent spatial refinement uses 120/240/480/960 cells at dt=0.000625 s. Independent temporal refinement uses 0.005/0.0025/0.00125/0.000625 s. Domain lengths 600/900/1200 µm retain the same cell width. The first coarser temporal policy returned INCONCLUSIVE; those results remain saved. Only numerical resolution changed for the successful follow-up.

Observed-order and Richardson/GCI reporting requires monotone systematic refinement, plausible stable orders and nondegenerate differences; oscillatory or unresolved studies return INCONCLUSIVE. Full-curve assessment also checks alignment of successive error shapes. Voltage budgets use absolute volts to avoid dependence on reference offset. GCI is a conditional engineering estimate, not a rigorous statistical confidence interval.

Final reference status: VERIFIED within the saved policy. Full-curve spatial GCI 0.00631%; temporal GCI 0.020997%. Peak-separation spatial absolute GCI 0.01220 mV and temporal 0.03872 mV. Analytic fixtures verify diffusion, face flux, equilibrium/limits, reversible CV, diffusion/scan-rate scaling, mass and charge balance, iR sign and magnitude, peak handling and failure reporting. The main Ru=0 case has no nonlinear electrical root; a separate Ru=500 ohm case with background and capacitance actually passed a root-tolerance study. It is not independently grid-verified for that altered physics.

## Mesh optimisation and predictive scope

All nine declared uniform candidates were actually solved with independent spatial, temporal and domain controls against the verified reference. N=120 and dt=0.01 s was selected using the declared deterministic work proxy, unknowns times steps. Reversing candidate order selected the identical configuration; reused identical-run cache entries are explicitly labelled. A separate failing/unsupported candidate set produced no selection. Source, policy and physics mismatches prevent certification reuse.

Selected/reference work ratio is 0.0078125 (128-fold fewer proxy units). One measured selected solve took about 0.0616 s versus 1.820 s for the reference; this is an observed run, not a portable performance guarantee. Process RSS is cumulative high-water memory, not isolated allocation. The selection is the least proxy cost among tested passing candidates, not a universal/global optimum.

The interface exposes the Alpha preset and initial states. Arbitrary UI and CLI forward simulations remain UNVERIFIED until independent assessment. Limited finite-difference sensitivity and scan-rate screening were executed after core gates; their changed-physics outputs remain UNVERIFIED. They are not probabilistic uncertainty or validated laboratory design.

## Limitations and next steps

Experimental accuracy remains unvalidated. No physical parameters were changed to improve experimental agreement. Existing Peng A/C/E audit results remain historical MVP 0.2 evidence; the new acceptance reference does not certify those experimental cases. The NMPI water/toluene/SLS recipe is exploratory, with no assertion of stable microemulsion formation. Obtain measured phase behavior, diffusion, conductivity, partitioning and matched CV metadata before calibration and independent validation.

Uniform planar meshes only; graded mesh A15 is conditional and skipped, and requested graded runs are rejected. No migration/potential field, concentrated-solution activity, resolved disk edges, porous geometry or thermodynamic phase prediction. Empirical background and constant capacitance do not constitute mechanistic hydrogen evolution or a dynamic double-layer model. Legacy solver remains exploratory; Alpha certification requires the saved phase-resolved face formulation. No native iPad app, signed desktop installer, remote deployment or merge was performed.

Next work: experimentally anchored property provenance; independent verification for each target formulation/scan regime; graded meshes with conservative flux and acceptance tests; expanded physical validation; measured runtime/memory scaling. No MVP 0.4 work started.

## Provenance and reproduction

Branch codex/mvp03-numerical-verification-alpha preserves the baseline history. No Git remote or matching connected GitHub repository was available. Numerical evidence records the actual run commit and dirty-tree state plus exact source hashes; file hashes, not a later documentation commit, determine certificate compatibility. requirements.txt and the existing lock file are included. README_MVP03.md contains installation and reproduction commands. Raw runs contain CV CSV, configuration/diagnostic JSON and compressed concentration profiles. Machine reports retain unsuccessful studies and refusal evidence.

Portable-source check: tests were executed from an independently extracted release ZIP using the existing Python environment: 73 passed, one conditional skip in 33.34 s. This checks package completeness, not fresh dependency installation or other operating systems. Archive integrity and per-file SHA256 are also recorded.
