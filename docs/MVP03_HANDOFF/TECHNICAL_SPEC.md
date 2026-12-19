# Technical and mathematical specification

## Current baseline (inspect and verify in code)
The MVP 0.2 model is a 1D planar cell-centred finite-volume CV solver, implicit diffusion with electrode Butler–Volmer flux, optional phenomenological two-pool exchange and first-order chemical loss. Convention: x=0 electrode, x=L no-flux boundary; r>0 is Ox + e -> Red, i_F=-nFA r (negative cathodic). The code's first-cell centre concentration is currently used as if it were electrode-face concentration. The original initializes Ox; ferrocene benchmark required a reduced-initial-state patch. Background current and uncompensated resistance require a consistency audit. Composition-dependent properties are not established for A/C/E.

## Governing equations
For species i in electrolyte: ∂c_i/∂t = ∂x(D_i ∂x c_i) + S_i; with explicit convention J_i = -D_i ∂x c_i. At electrode x=0 and positive reduction r: J_Ox(0)=-r (transport toward electrode), J_Red(0)=+r (transport away from electrode). The first-cell reconstruction for a constant D and linear half-cell profile is c_face = c_center + J_face Δx/(2D), using this definition of J and x. Thus c_Ox,face = c_Ox,1 - r Δx/(2D_Ox), c_Red,face = c_Red,1 + r Δx/(2D_Red). Check all signs by independent mass balance and limiting cases. In an implicit scheme the correct face coupling may need a modified operator/Schur complement; derive it, do not blindly substitute this formula into the current source-based matrix.

Butler–Volmer: r = k0 [c_Ox,s exp(-α nFη/RT) - c_Red,s exp((1-α)nFη/RT)] with η=E_interface-E0, subject to the convention above. i_F=-n F A r. For total current i_total=i_F+i_bg(E_interface), enforce E_interface=E_applied-Ru i_total simultaneously (signed current convention), not a single provisional correction. Separate mechanistic Faradaic current from phenomenological background.

No-flux outer boundary: J_i(L)=0. For chemical sink of Red: S_Red=-k_loss c_Red, record integrated sink. For two-pool exchange, record both pool inventories and equal/opposite transfer terms. The exact discrete conservation equation must account for area, cell volume, face flux, reaction loss, and optional reservoir exchange. Define whether the simulated bulk electrolyte volume is represented by the 1D diffusion domain or a separate physical volume; do not double-count.

## Verification metrics
Spatial study: hold L, waveform, physics, and sufficiently small Δt fixed; vary N with refinement ratio r, preferably 2. Temporal study: hold spatial mesh and L fixed; vary Δt, ensure turning potentials and peak interpolation are consistent. Domain study: hold near-electrode Δx approximately fixed as L changes; do not change L and N independently without controlling Δx. Nonlinear tolerance study: tighten root/linear tolerances.

For 3 asymptotic monotonic solutions Q1 fine, Q2 medium, Q3 coarse, uniform refinement ratio r: p = ln(|(Q3-Q2)/(Q2-Q1)|)/ln(r); Q_ext = Q1 + (Q1-Q2)/(r^p-1); GCI12 = 1.25 |Q1-Q2|/(|Q1|(r^p-1)). Reject nonfinite/zero denominators, near-zero Q, non-asymptotic or oscillatory trends; do not invent an uncertainty percentage. Include full CV curve norm on common potential/time interpolation and peak potential sampling resolution.

Acceptance targets are configurable *initial engineering defaults*, not universal scientific standards: peak-current spatial GCI <=1%; temporal contribution <=0.5%; domain effect <=0.5%; peak potential shift <=1 mV; peak separation shift <=2 mV; scaled conservation residual <=1e-6. Require all relevant outputs; peak-current convergence alone is insufficient. Quantify order and observed asymptotic behavior. A numerical pass never implies experimental accuracy.

## Interfaces (suggested; adapt to repository)
`run_simulation(config, mesh, dt, diagnostics=True) -> SimulationResult`
`verify(config, qois, policy) -> VerificationReport`
`optimise(config, policy, candidates) -> OptimisationReport`

`VerificationReport`: status (`VERIFIED`, `CONDITIONAL`, `INCONCLUSIVE`, `FAILED`), source commit, config hash, model IDs, units, mesh/time/domain series, per-QOI values, observed order, extrapolated values, GCI where valid, residuals, conservation, warnings, reasons and reproducibility metadata. Optimiser must select only among actually tested passing candidates, and report runtime/memory, not an unverified global optimum.

## Predictions vs experiments
Predictions must work with physical inputs alone; missing D/k0/partition data should be explicitly requested or represented as documented uncertain inputs. A/C/E experimental measurements may be used in a separate *validation* report only. Do not fit parameters to the experimental peaks in the numerical-verification workflow. Probability-based uncertainty bands and experimental design ranking are stretch features, requiring parameter distributions and measurement constraints.
