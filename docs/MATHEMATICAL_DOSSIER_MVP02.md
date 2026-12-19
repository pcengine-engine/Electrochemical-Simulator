# PHYSIMESH MVP 0.2 — coupled solver mathematics

PhysiCore Engine | 16 November 2026 | Exploratory implementation, not experimental validation.

This dossier describes the implemented MVP 0.2 phase-resolved solver. The legacy MVP 0.1 solver remains available; its separate dossier is retained. Source: electrochem/multiphase.py, constitutive.py, model.py, inference.py, report.py and app.py.

## 1. Domain, unknowns and units

The planar layer occupies 0 ≤ x ≤ L. A is geometric working-electrode area; cell centers are x_j=(j+1/2)dx, dx=L/N. Disk and rectangle options supply area only; no edge, radial or pore geometry is resolved.

Each fixed, homogenized environment alpha has volume fraction epsilon_alpha>0, with sum epsilon=1. These fractions are independent of the nominal formulation feed fractions. They represent supplied model assumptions, not a predicted morphology.

For species s in {O,R}, define:

    y_s,alpha = epsilon_alpha c_s,alpha

c is mol per cubic metre of environment; y is mol per cubic metre of total mixture. Constant epsilon makes diffusion of y equivalent to phase-volume-weighted diffusion of c. D_s,alpha is an externally supplied effective diffusivity (m²/s), incorporating unresolved environment geometry as appropriate.

Reaction: O + n e− ⇌ R. An optional EC reaction removes R into a cumulative inactive-product inventory P. The n-electron reaction is an effective single step.

## 2. Partition equilibrium and electrochemical transfer

Separate coefficients K_O,alpha and K_R,alpha are supplied relative to a chosen reference environment. Both reference coefficients must equal one.

    c_s,alpha = K_s,alpha c_s,ref
    c_s,ref = C_s,total / sum_alpha(epsilon_alpha K_s,alpha)

Thus sum epsilon_alpha c_s,alpha = C_s,total. The distribution helper supports more than two environments.

A coefficient may be supplied directly or calculated as:

    K = (gamma_ref/gamma_target)
        exp[−(DeltaG_standard + z F DeltaPhi)/(R_g T)]

DeltaG is J/mol, DeltaPhi is target minus reference phase potential in volts, z is signed species charge, gamma are positive activity coefficients with compatible standard-state conventions. Separate O and R charge/free-energy inputs are preserved. If declared, z_O−z_R must equal n and free-energy partition charges must match the declared species.

DeltaPhi is fixed input, not a solved electrostatic field. Activity coefficients and transfer energies are not derived from water/toluene/SLS composition. The reference-electrode name does not convert potentials. Formal potential E0 must apply to the selected electrode-contacting environment on the chosen potential reference scale; changing environments does not automatically convert E0.

## 3. Detailed-balance-consistent exchange

For species s define equilibrium amount weights:

    w_s,alpha = epsilon_alpha K_s,alpha

For each undirected environment-pair edge (alpha,beta), the supplied lambda_alpha,beta (1/s) is a pair relaxation rate. Directed rates are derived separately for O and R:

    k_alpha→beta = lambda w_beta/(w_alpha+w_beta)
    k_beta→alpha = lambda w_alpha/(w_alpha+w_beta)

Their sum is lambda. Detailed balance follows:

    k_alpha→beta w_alpha = k_beta→alpha w_beta

The exchange generator G_s has off-diagonal G_beta,alpha=k_alpha→beta and negative diagonal entries equal to minus the outgoing-rate sum. Consequently:

    sum_alpha G_alpha,beta = 0
    G_s w_s = 0

The first identity conserves species amount; the second makes the specified partition distribution stationary. Exchange edges cannot be duplicated or self-connected. A disconnected graph preserves inventory in each disconnected component; it does not equilibrate components that have no exchange path.

This replaces independent empirical forward/reverse rates in the new solver. The old two-pool rates are used only in legacy mode.

## 4. Coupled diffusion–exchange–reaction equations

For every environment:

    ∂y_O,alpha/∂t = D_O,alpha ∂²y_O,alpha/∂x²
                    + sum_beta G_O,alpha,beta y_O,beta

    ∂y_R,alpha/∂t = D_R,alpha ∂²y_R,alpha/∂x²
                    + sum_beta G_R,alpha,beta y_R,beta
                    − k_loss y_R,alpha

All environments may diffuse, including those not directly contacting the electrode. Zero D is allowed for an immobile environment. EC loss acts equally on all reduced environments. No spatial product PDE is solved.

There is no ionic migration, convection, electroneutral potential equation, Poisson equation, explicit micelle motion, phase minimization or concentration-dependent phase fraction.

## 5. Initial and boundary conditions

Initial oxidized material is uniform in x and partition-equilibrated:

    y_O,alpha(x,0) = C_total w_O,alpha / sum_beta w_O,beta
    y_R,alpha(x,0) = 0
    N_P(0) = 0

All outer faces at x=L are impermeable. At x=0, only the selected environment a contacts the electrode. Positive r means reduction:

    D_O,a ∂y_O,a/∂x = r
    D_R,a ∂y_R,a/∂x = −r

All other electrode-side faces have zero flux. r is per geometric electrode area. This is a homogenized contact assumption, not a calculated phase-contact fraction.

The first time sample records the initial concentrations and sets faradaic flux to zero. It is not a pre-equilibrated electrode initial state. A zero-analyte calculation provides a blank background/capacitance case.

## 6. Butler–Volmer and electrical closure

Let beta=nF/(R_g T), eta=E_int−E0, and k_eff=k0 f_kin. f_kin scales k0, not geometric area.

    r = k_eff [c_O,a,s exp(−alpha beta eta)
               − c_R,a,s exp((1−alpha) beta eta)]
    I_F = −n F A r

The surface concentration is approximated by the first cell's phase concentration, c_s,a,s=y_s,a,0/epsilon_a. No half-cell boundary extrapolation is applied. Exponential arguments are clipped to [−80,80] to avoid overflow; extreme-overpotential predictions are therefore regularized.

Cathodic current is negative. Total current and resistance satisfy:

    I_total = I_F + I_bg + I_C
    E_int = E_app − R_u I_total

Optional constant double-layer capacitance gives:

    I_C,new = A C_dl (E_int,new−E_int,old)/dt

C_dl is F/m². This is a lumped circuit element, not a resolved double-layer model. It is zero unless enabled and available only in the new solver.

Empirical background is:

    I_bg = −A j_scale softplus(clip((E_onset−E_int)/slope,−80,80))

softplus(z)=ln(1+exp(z)) is evaluated stably. Background does not consume modeled redox inventory. It is not mechanistic HER. For each candidate r, an inner Brent root solves the electrical equation including background and capacitance. The outer root solves Butler–Volmer consistency. For nonnegative Ru, Cdl and background scale the electrical residual is monotone in E_int, enabling bracket expansion.

No full-cell ionic charge-distribution calculation is performed. Charge diagnostics concern electron/redox-equivalent accounting and the lumped capacitive current. They are not evidence of local electroneutrality or a resolved counter-electrode charge balance.

## 7. Joint implicit numerical update

The diffusion generator for each environment has interior diagonal −2D/dx², endpoint diagonal −D/dx², and neighbor entries D/dx². Its column sums vanish. The coupled spatial generator is:

    L_s = blockdiag(L_diff,s,alpha) + G_s ⊗ I_N

For R subtract k_loss I. Backward Euler forms M_s=I−dt L_s. Unlike the legacy solver, diffusion, exchange and EC loss are advanced together; there is no exchange/EC splitting in the new solver.

With e_a,0 selecting the contacting environment's first cell:

    a_base = M_O⁻¹ y_O,old
    b_base = M_R⁻¹ y_R,old
    h_O = M_O⁻¹ [(dt/dx)e_a,0]
    h_R = M_R⁻¹ [(dt/dx)e_a,0]

For trial r:

    y_O,new = a_base − h_O r
    y_R,new = b_base + h_R r

The admissible bracket is:

    −b_base,a0/h_R,a0 ≤ r ≤ a_base,a0/h_O,a0

It bounds consumption by available first-cell material. A collapsed bracket gives r=0. Sparse LU solves the coupled linear systems; factors are cached for time increments rounded to 12 decimal places to reuse nominally identical waveform steps. The outer Brent flux tolerance is 1e−16 mol/(m² s). Electrical-root tolerance is 1e−13 V.

Backward Euler is first order in time. Interior diffusion is nominally second order in space, but the first-cell kinetic boundary approximation can limit overall spatial accuracy. Linear stability is not an accuracy certificate. Negative concentrations below a concentration-scaled threshold raise an error; smaller roundoff negatives are clipped, with mass balance checked afterward.

Numerical limits: 10–2000 cells, at most eight environments, at most 8000 environment/cell unknowns per species, and a nominal duration/time-step limit of 200000. The phase solver rejects relative inventory discrepancy above 1e−7; acceptance tests require considerably smaller discrepancies on the tested fixtures.

## 8. Conservation diagnostics

Simulated-layer inventory:

    N_redox = A dx sum_j,alpha (y_O,alpha,j+y_R,alpha,j)
    N_initial = A L C_total

Backward-Euler EC loss is recorded consistently with the implicit sink:

    DeltaN_P = dt k_loss A dx sum_j,alpha y_R,alpha,j,new

Therefore:

    N_redox(t)+N_P(t) = N_initial
    N_R(t)+N_P(t) = sum_steps [−I_F,new dt/(nF)]

All material starts oxidized, so N_R(0)=0. These are discrete right-endpoint current integrals, not trapezoidal integrals. The second identity is redox-equivalent electron accounting; no specific charged EC product or proton-transfer network has been established.

For constant capacitance:

    sum I_C,new dt = A C_dl [E_int(t)−E_int(0)]

Reports also record maximum |E_int−E_app+Ru I_total|. Total-current integration must not be substituted for faradaic current in the redox-material balance.

## 9. Conductivity and quantity coupling

The Nernst–Einstein helper uses all supplied ions:

    kappa_NE = F²/(R_g T) sum_i z_i² D_i c_i
    kappa_effective = kappa_NE H epsilon_conducting/tau

Ionic concentrations are mol/m³, diffusivities m²/s, and conductivity S/m. H is an empirical correlation factor; tau≥1. The uncorrected local value is reported separately from the corrected effective value. The uploaded package had included H in its local value; the reconciled implementation separates these quantities explicitly.

Measured/supplied conductivity is an alternative. If conductivity-based resistance is selected:

    Ru = geometry_factor × electrode_spacing/(kappa_effective A)

Otherwise Ru is independent input. The estimate assumes a uniform current path; it is not the cell's solved electric field. Conductivity does not automatically determine diffusion, K, k0 or morphology. T enters beta and conductivity but does not automatically provide Arrhenius functions for supplied D and k0.

Total cell volume V enters the separate inventory bound Q=nF C_total V. It does not set L or replenish the simulated finite layer. Capacity in mAh is Q/3.6, for one redox side only.

## 10. NMPI exploratory formulation

Feed: water 80%, toluene 5%, SLS 15%, NMPI 0.01 M in toluene. Percent basis must be established experimentally. Under the explicitly provisional volume-fraction interpretation:

    C_total = 0.01 M × 0.05 = 0.0005 M = 0.5 mol/m³

At 20 mL and n=1, total redox inventory is 1e−5 mol or 0.2680148114 mAh. A mass-fraction configuration instead requires prepared total molarity.

The new example independently assumes water/oil/interface environment fractions 0.7/0.1/0.2. Its K_O values are 1/20/5 and K_R values 1/0.2/3. These values and all kinetics, mobilities and conductivity are illustrative. Environment fractions are not the 80/5/15 feed fractions; SLS feed percentage is not interpreted as a micellar interfacial volume fraction.

No measured NMPI partition coefficients, transfer charges, formal potential, microemulsion stability, phase diagram or mechanism assignment is claimed.

## 11. Joint fitting and conductivity calibration

Experimental CV ingestion requires finite increasing time and numeric time_s,potential_V,current_A columns. Measurement potentials must match the configured waveform within 0.1 mV; no reference conversion or extrapolation is applied. Matched blank correction subtracts interpolated blank current on matching potential/time support.

Joint inference requires distinct scan rates and matches supplied temperature, reference, electrode material, formal potential and transport assumptions. It fits shared positive k0 and k_loss in log space using bounded least squares. Other parameters are held fixed.

    residual_dataset = (I_predicted−I_observed_corrected)/sigma_dataset

If sigma is omitted, current standard deviation (floored at 1e−10 A) scales that dataset. After blank correction, empirical background and Cdl are disabled for the faradaic-only hypothesis. Blank-subtracted fitting rejects cases where maximum original |I|Ru exceeds 0.1 mV; subtraction cannot undo nonlinear iR acting on the original total current.

Local uncertainty uses:

    covariance_log_parameters ≈ s² (JᵀJ)^+
    s² = sum(residual²)/(number_residuals−2)

Normal 95% intervals are exponentiated log-parameter intervals. Jacobian singular values, numerical rank, condition number and parameter-bound activity are reported. These are conditional diagnostics, not global identifiability, Bayesian uncertainty, model selection or held-out experimental validation.

Conductivity calibration fits one positive H globally across supplied composition/temperature records, holding per-record ion mobility and morphology inputs fixed:

    H_hat = sum(kappa_base kappa_measured)/sum(kappa_base²)

Residuals and conditional normal uncertainty are exported. No phase stability or temperature-law extrapolation follows. Delivered example measurements are explicitly synthetic.

## 12. Verification evidence and limitations

Selected phase-solver tests verify detailed balance, equilibrium preservation, nonnegative profiles, mass and faradaic/capacitive charge accounting, implicit EC behavior, finite-domain sensitivity, phase-dependent response, one-environment legacy equivalence, conductivity coupling, input rejection and exported units.

Recorded refinement results for the new NMPI example:

- Space refinement 80→160 cells at 0.1 s: 4.446% relative L2 current difference.
- Time refinement 0.1→0.05 s at 160 cells: 0.1840% relative L2 current difference.
- Relative mass discrepancies for these cases: approximately 2.49e−14 to 4.96e−14.

This satisfies the stated exploratory test thresholds (<8% spatial, <3% temporal), but does not establish 0.1% mesh independence. Further spatial refinement is needed for precision work.

The coupled solver's one-environment fast-transfer benchmark gives 56.5 mV peak separation, peak magnitude 1.00847 times the Randles–Sevcik value, and scan-rate-doubling ratio 1.41922 versus sqrt(2)=1.41421. The benchmark is a reversible planar, approximately semi-infinite limit; the general finite-domain/EC model is not expected to follow that limit.

Numerical verification and synthetic inverse recovery do not establish experimental validity. Remaining work includes independent conductivity/CV data, reliable NMPI thermochemistry and morphology, parameter uncertainty beyond local fitting, and substantially broader boundary/convergence benchmarks. No MVP 0.3 battery or nonplanar solver is included.
