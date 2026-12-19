# PHYSIMESH Electrochemical MVP 0.2 — scientific specification

## Status
This package is a **working incremental v0.2 development baseline** on the supplied v0.1 project, not a fully validated or finished MVP 0.2. The v0.1 Streamlit interface is retained; its new conductivity mode is configured via YAML/CLI until the UI is extended.

## Implemented and executable
- Original planar finite-volume CV with Butler–Volmer kinetics, first-order EC loss, two-pool exchange and optional phenomenological cathodic background.
- Explicit Nernst–Einstein effective-conductivity helper with ionic concentrations in mol/m3, diffusivities in m2/s, conducting fraction, tortuosity and empirical correlation factor.
- Measured or estimated conductivity coupled to CV interfacial potential via R = L/(kappa A), with a clearly marked uniform-path geometry approximation.
- Multi-environment equilibrium partition/mass-balance helper; neutral and charged transfer free-energy relationship (with compatible standard-state assumptions).
- Tests for mass conservation in equilibrium partitioning, units, conductivity and iR coupling.

## Governing relations
1. `kappa_NE = F^2/(RT) * sum(z_i^2 D_i c_i)`; `kappa_eff = kappa_NE * H * epsilon/tau`.
2. `R_u = g L/(kappa_eff A)`; `E_interface = E_applied - I_total R_u` (approximate v0.1 coupling).
3. `K_target/ref = (gamma_ref/gamma_target) exp[-(DeltaG0 + z F DeltaPhi)/(RT)]`.
4. `c_ref = C_total/sum(epsilon_alpha K_alpha)`; `c_alpha=K_alpha c_ref`.
5. Original v0.1 planar diffusion + electrode flux + EC sink + exchange equations remain in `electrochem/model.py`.

## Scientific limitations / non-claims
- NO automatic Gibbs-energy minimization, phase diagram prediction, or proof that 80/5/15 is a stable microemulsion.
- NO identification of microemulsion environment fractions from nominal feed fractions.
- NO physically resolved micelle counterion binding, concentrated-solution transport, full Poisson/Nernst–Planck coupling, mechanistic HER, or measured NMPI partition coefficients.
- NO complete battery cycling, membrane crossover, full-cell model, or validated nonplanar mesh.
- The two-pool exchange rates are not derived from the equilibrium partition helper automatically; this coupling is a **required next implementation task**.
- Current model's nonlinear `iR` correction is approximate and must be improved with a jointly solved total-current boundary condition.
- Numerical convergence and validation against independent CV/conductivity data are outstanding. Do not call output publication-validated.

## Codex implementation order and acceptance criteria
1. Audit the v0.1 code and newly added modules; run all tests and preserve regression behavior.
2. Expose measured/NE conductivity and partition inputs in the Streamlit wizard; show units, assumptions and source provenance.
3. Replace two-pool phenomenology with conservative phase-resolved mass balances and detailed-balance-consistent interphase exchange. Preserve separate neutral and charged partition coefficients.
4. Solve current/overpotential/ohmic correction consistently, add explicit double-layer and background contributions only where justified.
5. Add mesh and time-step convergence studies, robust conservation diagnostics and electrochemical reversible-CV benchmark tests.
6. Add experimental CV import and joint fitting across scan rates, blank subtraction, uncertainty and identifiability diagnostics.
7. Add conductivity calibration against measured compositions and temperatures; avoid inferring phase stability from conductivity alone.
8. Build automated scientific report with equations, input manifest, parameter provenance, validation status and figure data.
9. Do not start full battery charge/discharge or unsupported 2D/3D geometries until numerical foundations are verified.

## Definition of done for full MVP 0.2
- User can select conventional/microemulsion, enter composition basis, electrolyte quantity, supported electrode geometry, CV waveform and measured/derived conductivity through the UI.
- All supported settings affect the solver; unsupported choices are explicitly disabled.
- Coupled transport, chemical loss and interphase exchange conserve species (accounting for reaction products) and charge within stated tolerances.
- Benchmark, convergence and regression tests pass; each model's assumptions and limitations are exported.
- NMPI mechanism comparison produces *hypotheses*, not unsupported claims of a uniquely proven mechanism.
