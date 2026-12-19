# PHYSIMESH MVP 0.1 — Mathematical dossier

PhysiCore Engine | Implementation dossier | 12 November 2026

Source reviewed: commit a1963165ef6c4801515690e50ab3ebdae76e3a6d.
Primary implementations: electrochem/model.py, electrochem/analysis.py and app.py.
Verification evidence: tests/test_model.py, tests/test_verification.py, tests/test_app.py and results/test-results.txt.

## 1. What the solver represents

PHYSIMESH MVP 0.1 computes cyclic voltammetry of one effective redox couple on a planar electrode in a finite, closed diffusion layer. It combines diffusion, Butler–Volmer charge transfer, optional local exchange with an inaccessible pool, optional first-order loss of reduced material, and a lumped electrical resistance. It can add an empirical cathodic background.

The redox and EC reactions are:

    O + n e− ⇌ R
    R → P                       optional EC reaction

O is oxidized material, R is reduced material, and P is an electrochemically inactive product counted cumulatively. P does not have a spatial PDE. A single effective n-electron reaction does not resolve sequential electron-transfer intermediates.

The same core equations run for conventional and microemulsion configurations. The microemulsion branch changes nominal loading and phenomenological pool parameters; it does not introduce a phase-equilibrium or droplet-scale solver.

Status: numerically verified for selected test cases; parameters and predicted experimental behavior are not experimentally validated.

## 2. Variables, units and conventions

| Symbol | Meaning | Unit |
|---|---|---|
| x, L | Distance from electrode; domain thickness | m |
| t | Time | s |
| a, b | Accessible oxidized and reduced concentration | mol/m³ |
| u, v | Inaccessible oxidized and reduced concentration | mol/m³ |
| D_O, D_R | Accessible-species diffusion coefficients | m²/s |
| r | Net electrode reduction flux | mol/(m² s) |
| A | Geometric working-electrode area | m² |
| k0 | Standard heterogeneous transfer coefficient | m/s |
| k_out, k_in, k_loss | Pool exchange and EC rate constants | 1/s |
| E_app, E_int, E0 | Applied, interfacial and formal potential | V |
| R_u | Uncompensated resistance | Ω |
| I_F, I_bg, I | Faradaic, background and total current | A |
| κ | Conductivity | S/m |

The electrode is at x=0; the impermeable outer boundary is at x=L. Positive r means reduction. Cathodic current is negative; anodic current is positive.

All potentials use the configured reference scale. The reference name is metadata: no conversion is performed. E0 must be supplied on the same scale as the waveform.

Constants used:

    F = 96485.33212 C/mol
    R_g = 8.314462618 J/(mol K)

All four concentration fields use a common total-volume basis. They are not separately normalized water-phase and oil-phase concentrations.

## 3. Governing transport and reaction equations

Define local exchange terms:

    J_O = k_out a − k_in u
    J_R = k_out b − k_in v

The continuum model corresponding to the implemented split updates is:

    ∂a/∂t = D_O ∂²a/∂x² − J_O
    ∂b/∂t = D_R ∂²b/∂x² − J_R − k_loss b
    ∂u/∂t = J_O
    ∂v/∂t = J_R − k_loss v

Only accessible species diffuse. Reservoir species are immobile, exchange locally, and do not react directly at the electrode. Both reduced pools undergo the same EC loss rate.

Setting k_loss=0 gives the E mechanism. Fast electron transfer can approach reversible behavior; finite k0 allows kinetic limitations. Setting k_loss>0 gives the implemented EC mechanism.

No migration, convection, electric-potential PDE, activity correction or supporting-ion transport is solved. Adequate supporting electrolyte and a diffusion-dominated experiment are assumptions, not conclusions produced by the calculation.

## 4. Initial and boundary conditions

For total nominal concentration C and initial accessible fraction f:

    a(x,0) = f C
    u(x,0) = (1−f) C
    b(x,0) = v(x,0) = 0

The entire redox inventory starts oxidized and uniform. f is an initial population fraction, not automatically an equilibrium partition fraction.

At the working electrode, with a positive x direction into solution:

    D_O (∂a/∂x)|0 = r
    D_R (∂b/∂x)|0 = −r

Thus reduction consumes O and injects R. At the outer boundary:

    (∂a/∂x)|L = (∂b/∂x)|L = 0

The outer boundary is insulating/impermeable, not a maintained bulk concentration. A thin domain can become depleted and exhibit finite-inventory behavior.

The first output sample is the prescribed initial condition with zero faradaic flux; it is not an equilibrated Butler–Volmer initial state. Subsequent samples solve the kinetic flux.

## 5. Butler–Volmer electrode kinetics

Define:

    β = nF/(R_g T)
    η = E_int − E0
    k_eff = k0 f_kin

Here f_kin is the configured kinetic activity fraction. It multiplies k0; it does not replace A with a smaller electrode area.

The reduction flux is:

    r = k_eff [a_s exp(−αβη) − b_s exp((1−α)βη)]
    I_F = −n F A r

α is constrained to 0<α<1. The concentrations a_s and b_s are approximated by first-cell concentrations during the diffusion/kinetics stage. No separate extrapolation from the first cell center to x=0 is implemented. This limits boundary accuracy when kinetics are fast or the mesh is coarse.

With zero net flux and positive concentrations, the expression gives the concentration-form Nernst relation:

    E_int = E0 + (R_g T/nF) ln(a_s/b_s)

This relation describes the equilibrium limit of the kinetic law. It is not separately imposed as a boundary condition. Activities are approximated by concentrations.

For numerical overflow protection, the exponential arguments are clipped to [−80,80]. At extreme overpotentials this is a numerical regularization, not a calibrated physical law.

## 6. Resistance and empirical background

The electrical closure is:

    I = I_F + I_bg
    E_int = E_app − I R_u

This is a lumped correction. It does not resolve the electrolyte potential distribution or counter-electrode polarization.

Optional background current density:

    z = clip((E_onset − E_int)/s, −80, 80)
    j_bg = −j_scale ln(1 + exp(z))
    I_bg = A j_bg

The implementation evaluates the logarithm using a stable softplus function and floors the numerical slope s at 10⁻⁶ V. With j_scale=0 the background vanishes.

The background is empirical. It does not establish hydrogen evolution, solvent breakdown, proton transfer or any specific mechanism. It contributes to measured current and iR, but does not consume any modeled species or enter the redox mass balance.

For each trial r, an inner Brent root solves:

    E_int − E_app + [I_F(r) + I_bg(E_int)] R_u = 0

The outer root then enforces Butler–Volmer consistency. This makes background and resistance mutually consistent rather than applying a one-pass correction.

## 7. Applied cyclic-voltammetry waveform

Each cycle has two linear legs, start → vertex and vertex → end, at scan-rate magnitude ν:

    duration_leg = |E_b − E_a|/ν
    N_leg = max(2, ceil(duration_leg/Δt_target))
    E(t) = E_a + (E_b − E_a)(t−t_a)/duration_leg

The actual time increment is duration_leg/N_leg. Turning potentials are represented exactly, and duplicate endpoint samples are removed.

Multiple cycles require end=start to avoid a discontinuous jump between cycles. Each leg must have nonzero duration, and the scan must reverse direction at the vertex. The start potential need not equal E0.

## 8. Finite-volume diffusion discretization

The layer is divided into N equal cell volumes:

    Δx = L/N
    x_j = (j+1/2)Δx,    j=0,...,N−1
    q_i = D_i Δt/(Δx)²

Backward Euler produces a tridiagonal matrix M_i with:

    interior diagonal: 1 + 2q_i
    first/last diagonal: 1 + q_i
    neighboring entries: −q_i

The modified endpoint diagonals implement zero-flux boundaries before the electrode source is added. Sparse LU factorization solves the systems.

Let e_0 be a vector with first entry 1 and other entries 0. For each time increment:

    a_base = M_O⁻¹ a_old
    b_base = M_R⁻¹ b_old
    h_O = M_O⁻¹ [(Δt/Δx)e_0]
    h_R = M_R⁻¹ [(Δt/Δx)e_0]

For trial flux r:

    a_new = a_base − h_O r
    b_new = b_base + h_R r

The nonlinear boundary law is reduced to one scalar root. Its search interval is:

    −b_base,0/h_R,0 ≤ r ≤ a_base,0/h_O,0

This bounds the flux by first-cell nonnegativity. If the interval collapses, r=0. Brent's method uses absolute flux tolerance 10⁻¹⁶ mol/(m² s). That absolute tolerance is not a relative accuracy guarantee at arbitrarily small signals. Small negative concentrations from roundoff are clipped to zero; their conservation impact must be checked.

Backward Euler diffusion is unconditionally linearly stable. Stability does not mean adequate accuracy. Diffusion discretization is nominally second order in the interior in space and first order in time; the first-cell kinetic boundary approximation can limit overall spatial accuracy.

## 9. Exact local pool exchange and EC decay

After diffusion and the electrode solve, each species exchanges locally. Let c be its accessible concentration, w its reservoir concentration, and q=k_out+k_in. If q>0:

    H = (1 − exp(−qΔt))/q
    transfer = (k_out c − k_in w) H
    c_new = c − transfer
    w_new = w + transfer

This is the exact two-state exchange solution over that interval. It preserves c+w. Its equilibrium accessible fraction is k_in/(k_out+k_in), which can differ from the initialized f. Therefore non-equilibrium initial pool choices can relax even without electrode conversion.

Next, the reduced fields decay:

    b_new = b exp(−k_loss Δt)
    v_new = v exp(−k_loss Δt)

The removed amount is accumulated as P inventory:

    ΔN_P = AΔx Σ_j (b_j + v_j)[1 − exp(−k_loss Δt)]

The ordering is diffusion/kinetics → exchange → EC decay. Each local exchange/decay substep is exact, but the full coupled algorithm uses first-order operator splitting. Time refinement is necessary for coupled fast processes.

A reporting detail matters: exported surface concentrations are recorded after exchange and decay, while the current uses the concentrations in the preceding electrode solve. They need not satisfy the same-step Butler–Volmer expression exactly when those split reactions are active.

## 10. Conservation equations and audit quantities

The active-layer inventory is:

    N_redox(t) = AΔx Σ_j (a_j+b_j+u_j+v_j)
    N_initial = A L C

The intended mass balance is:

    N_redox(t) + N_P(t) = N_initial

The reported relative mass-balance error is the maximum absolute discrepancy over the trace divided by max(N_initial,10⁻³⁰ mol).

Since all material starts oxidized and the outer boundary is closed, net reduced production also obeys:

    N_R(t) + N_P(t) = Σ_steps [−I_F Δt/(nF)]
    N_R(t) = AΔx Σ_j (b_j+v_j)

This uses the right-endpoint current, consistent with the discrete update. Oxidation contributes negative net reduced production. Total current must not replace I_F when the empirical background is active.

The conserved inventory is the simulated layer, not necessarily the whole cell. The model has no replenishment boundary connecting that layer to an external well-mixed bulk volume.

## 11. Geometry, conductivity and cell inventory

Supported geometric area calculations:

    disk: A = π(radius_mm × 10⁻³)²
    rectangle: A = width_mm × height_mm × 10⁻⁶
    active volume = A L

Both use planar 1D transport. Disk edges, radial diffusion, curved surfaces and porous internal area are absent.

The conductivity helper computes an independent-carrier estimate:

    κ_NE = F²/(R_g T) Σ_i z_i² D_i c_i
    κ_eff = κ_NE × correlation_factor × conducting_fraction/tortuosity

The UI estimate uses a symmetric monovalent salt with equal cation/anion diffusivities. These factors do not predict micellar structure or thermodynamic phase stability. The PDE does not evolve supporting ions.

If selected in the UI, a uniform slab estimate connects conductivity and spacing ℓ to resistance:

    R_u = ℓ/(κ_eff A)

Otherwise R_u is entered independently and conductivity is reported separately. Conductivity does not otherwise modify the diffusion coefficients, kinetics or redox equations. Temperature enters the kinetic exponent and conductivity calculation, but does not automatically apply Arrhenius laws to D or k0.

Full-cell electrolyte volume V controls the separate inventory upper bound:

    N_cell = C V
    Q_theoretical = n F N_cell
    capacity_mAh = Q_theoretical/3.6
    Q_utilized = utilization × Q_theoretical

This is a single-side charge inventory, not a full-battery capacity or energy prediction. The CV need not access all of it.

## 12. NMPI 80/5/15 example

The nominal recipe is water 80%, toluene 5%, SLS 15%, with NMPI at 0.01 mol/L in toluene. The percent basis is not established by this statement.

For the explicitly chosen provisional volume-fraction interpretation, assuming the preparation loading basis allows this volume accounting:

    C_total = 0.01 M × 0.05 = 0.0005 M
            = 0.5 mol/m³

At 20 mL and n=1:

    N_cell = 1.0 × 10⁻⁵ mol
    Q_theoretical = 0.9648533212 C
    capacity = 0.2680148114 mAh

With initial accessible fraction f=0.5, accessible concentration starts at 0.25 mol/m³. This does not mean half the experimental NMPI is demonstrably electroactive.

For a mass-fraction recipe, the solver requires total prepared redox molarity. It refuses to infer the total concentration from nominal oil mass fraction alone. No density, nonideal volume change, solubilization limit or partition coefficient is inferred.

Water/toluene/SLS percentages do not automatically determine D, k0, k_loss, pool exchange, conductivity or morphology. These must be supplied as measured or explicitly illustrative parameters. The formulation is not asserted to be a stable microemulsion, and no NMPI redox mechanism or formal potential has been established by the example.

## 13. Peak analysis and interpretation

Diagnostics locate first-cycle branch extrema, including:

    I_pc = minimum current on the reducing branch
    I_pa = maximum current on the oxidizing branch
    peak ratio = I_pa/|I_pc|, when detected
    ΔE_p = E_pa − E_pc, when both signs are detected

The default anodic detection threshold is 10⁻⁸ A. It is a software threshold, not a measured instrument detection limit. Extrema can be branch endpoints rather than resolved peaks; peak separation is not meaningful in every configuration.

A small return oxidation current can arise from EC loss, slow transfer, inaccessible inventory, a limited potential window, finite-domain effects or background overlap. A missing peak alone does not select a unique mechanism.

For a classical reversible, semi-infinite, planar experiment:

    |I_p| = 0.4463 n F A C sqrt[n F D ν/(R_g T)]
    |I_p| ∝ sqrt(ν)
    ΔE_p ≈ 2.218 R_g T/(nF)

At 298.15 K this separation is approximately 0.0570/n V. These formulas are benchmark limits, not exact expectations for the finite-domain, EC, background or resistance cases.

## 14. Verification evidence and its limits

The recorded full suite passed 21 tests in 20.41 seconds. Tests cover both app branches and selected mathematical properties. Specific acceptance bounds include:

- Analytic cosine-mode diffusion decay with insulating boundaries: maximum concentration error below 10⁻⁶ in the test's units; inventory preservation at relative tolerance 10⁻¹⁴.
- Coupled exchange/EC cases: relative mass discrepancy below 10⁻¹⁰; charge-to-reduced-material balance at relative tolerance 10⁻⁸; no concentration below −10⁻¹² mol/m³.
- Fast-transfer reversible case: peak separation within 55–85 mV; cathodic magnitude within 8% of the Randles–Sevcik benchmark.
- Refinement case: peak magnitude changes within 4% for 400→800 cells and within 2% for 0.01→0.005 s at 800 cells.
- Scan-rate doubling: cathodic magnitude ratio within 4% of sqrt(2).
- Lumped iR/background equation: numerical consistency at absolute tolerance 10⁻¹⁰ V, with the test also using NumPy's default relative tolerance.
- Zero-analyte blank, input units/loading checks, waveform continuity, JSON round trip and exported CSV consistency.

These are acceptance tolerances for particular fixtures, not universal error bars or an independently established convergence order. The NMPI example's reported relative mass error was approximately 2.93×10⁻¹⁵; this demonstrates bookkeeping consistency, not physical validity.

A real Chromium test additionally executed a simulation, rendered results and downloaded the ZIP. UI success is separate from mathematical verification.

## 15. Appropriate use and remaining mathematical limits

Use MVP 0.1 for exploratory planar CV and controlled comparisons of hypotheses under documented parameters. Before quantitative interpretation, refine mesh and time independently, enlarge L to examine finite-boundary influence, compare blank electrolyte and multiple scan rates, and establish the potential reference and parameter provenance.

Useful scale checks are diffusion distance sqrt(D t), diffusion time L²/D, chemical time 1/k_loss and exchange time 1/(k_out+k_in). If sqrt(D t) approaches L, semi-infinite assumptions deserve explicit testing. Resolution must also capture the potential width R_g T/(nF) on the time scale [R_g T/(nF)]/ν.

The implementation does not solve Poisson–Nernst–Planck transport, concentrated-solution theory, electroneutral potential fields, phase equilibrium, true microemulsion morphology, adsorption, double-layer capacitance, explicit HER, heat transfer, full-cell cycling, uncertainty propagation or spatial product transport.

The numerical method and checks establish a useful exploratory implementation. They do not establish experimentally correct NMPI parameters, a validated formulation, or publication-ready mechanistic inference.

## 16. Source map

- electrochem/model.py: validate, concentration_molm3, waveform, diffusion_matrix, background_density, simulate, diagnostics, save_outputs.
- electrochem/analysis.py: conductivity_nernst_einstein and battery_inventory.
- electrochem/report.py: conservation summary and reproducibility exports.
- app.py: UI parameter mapping, conductivity options and optional slab resistance.
- tests/test_verification.py: numerical benchmarks and invariants.
- DELIVERY.md: delivered scope and remaining tasks.

No solver equations or numerical behavior were changed to prepare this dossier.
