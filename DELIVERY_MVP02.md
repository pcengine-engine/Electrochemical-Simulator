# PHYSIMESH Electrochemical MVP 0.2 delivery report

PhysiCore Engine | 16 November 2026 | Development branch: dev/mvp02-coupled-transport.

## Reconciliation with the supplied package

The original workspace's completed MVP 0.1 was preserved, including its guided UI, persistent results, JSON reload, exports, scientific dossier and 21 passing tests. The incoming ZIP was extracted separately into /workspace/mvp02_incoming and was not copied over the working tree. The incoming package's own 11 tests passed before integration. File-by-file hashes/comparisons are recorded in results/mvp02/package-comparison.json.

The package's constitutive relations, five new tests, scientific specification and example were integrated selectively. Its old app.py, run.py, requirements.txt and older model.py did not replace the newer working files. The package conductivity example is retained as examples/nmpi_mvp02_package.yaml; the completed coupled case is examples/nmpi_mvp02.yaml. The conductivity helper now distinguishes uncorrected local Nernst–Einstein conductivity from H-corrected effective conductivity. The already improved nested iR solve was retained and extended for optional capacitance in the new solver.

## Implemented equations

The new phase solver uses amounts per mixture volume y_s,alpha=epsilon_alpha c_s,alpha:

    dy_s,alpha/dt = D_s,alpha d²y_s,alpha/dx²
                   + sum_beta G_s,alpha,beta y_s,beta
                   − delta_s,R k_loss y_R,alpha

Separate Ox and Red partition weights are w_s,alpha=epsilon_alpha K_s,alpha. For each pair with relaxation rate lambda:

    k_alpha→beta = lambda w_beta/(w_alpha+w_beta)
    k_beta→alpha = lambda w_alpha/(w_alpha+w_beta)

Thus each species conserves mass under exchange and satisfies detailed balance at the specified equilibrium. Free-energy inputs use K=(gamma_ref/gamma_target) exp[−(DeltaG0+zF DeltaPhi)/(RT)]. Fixed fractions, activity coefficients and phase potentials are inputs, not inferred thermodynamics.

Diffusion, interphase exchange and first-order EC sink are jointly backward Euler on a conservative planar finite-volume grid. A bounded scalar Butler–Volmer flux root is coupled to an electrical root:

    I_total = −nFAr + I_background + A Cdl DeltaE_int/dt
    E_int = E_app − Ru I_total
    Ru = g spacing/(kappa_effective A), or independent supplied Ru
    kappa_effective = F²/(RT) sum(z_i² D_i c_i) H epsilon_conducting/tau

Only one selected environment contacts the electrode; all environments can diffuse. E0 must be supplied for that environment on the selected reference scale. The original split, immobile-reservoir solver remains available in legacy mode.

## Acceptance criteria and evidence

| Criterion | Delivered behavior and evidence |
|---|---|
| Preserve MVP 0.1 | Original 21 tests passed before changes; retained in the final suite. Old configurations, UI branches, CLI modes and dossier remain available. |
| Conductivity and partition UI | Supplied/NE conductivity, ion table, morphology/correlation factors, provenance, optional slab Ru; phase fractions, diffusivities, separate Ox/Red K or transfer-free-energy inputs and exchange graph. |
| Conservative coupled transport | Detailed-balance generator, equilibrium-preservation, nonnegative-concentration, implicit EC, mass/faradaic-material/capacitive-charge and electrical-closure tests. |
| Benchmarks and refinement | Reversible CV, scan-rate scaling, one-environment legacy equivalence, analytic diffusion and uniform EC limit, finite-domain sensitivity and independent coupled mesh/time refinement. |
| Experimental CV and fitting | CSV import and waveform checks, matched blank correction, shared k0/EC-loss fitting across distinct rates, local conditional uncertainty, rank/condition/bound diagnostics, UI and CLI exports. Synthetic recovery tested. |
| Conductivity calibration | Single global H fit across supplied composition/temperature records; residuals and local uncertainty. Synthetic known-H recovery tested. |
| Reproducible scientific reports | Raw CSV, phase/aggregate profiles, PNG/SVG, equations/assumptions, parameter provenance, config/source hashes, versions and conservation diagnostics. |
| NMPI hypotheses | Seven comparison scenarios including EC loss, slow exchange/kinetics, activity changes, background and zero-analyte blank; no unique-mechanism assertion. |
| Installer | Python-assisted Windows/macOS/Linux launchers; Python 3.12 prerequisite. Linux install and launch tested; Windows/macOS not executed on those operating systems. See installers/INSTALL_README.md. |

The final suite passed **44 tests** in the development environment and **44 tests** in the fresh installer environment. Full test evidence is in results/mvp02/test-results.txt and results/mvp02/fresh-install-tests.txt. Real Chromium successfully ran the coupled example, downloaded its report, reloaded its configuration and rendered desktop/iPad-sized views with no page errors. Browser evidence is recorded separately in results/mvp02/browser/check.json; this distinguishes native iPadOS testing from an iPad-sized Chromium viewport. A clean Python 3.12 virtual environment was created by the installer; all pinned dependencies installed and pip check reported no broken requirements. Evidence is in results/mvp02/fresh-install-linux.txt.

## Quantitative numerical evidence

The standalone script scripts/verify_mvp02.py produced results/mvp02/verification.json:

- Reversible one-environment phase solver: peak separation 56.5 mV; |I_pc|/Randles–Sevcik = 1.00847.
- Scan-rate doubling: peak ratio 1.41922, compared with sqrt(2)=1.41421.
- Coupled NMPI spatial refinement, 80→160 cells at 0.1 s: relative L2 current change 4.44595% (test threshold <8%).
- Coupled NMPI temporal refinement, 0.1→0.05 s at 160 cells: relative L2 current change 0.184011% (test threshold <3%).
- Relative mass discrepancies in those refinement runs: 2.49e−14 to 4.96e−14.
- Default 120-cell NMPI example: relative inventory discrepancy approximately 3.41e−13; faradaic/material discrepancy approximately 6.14e−16 of initial inventory; electrical residual approximately 3.22e−16 V.

These are numerical consistency and selected benchmark results, not experimental error bars. The spatial refinement result does not support a claim of 0.1% mesh independence. Time and space must be refined further for precision applications.

## Synthetic inference demonstrations

The generated two-rate, matched-blank phase-solver data include deterministic noise and are explicitly labeled SYNTHETIC. True k0=2.0e−5 m/s and k_loss=0.08 s⁻¹ were recovered near 1.99988e−5 m/s and 0.0799983 s⁻¹ with other model inputs fixed. This verifies the inference implementation on its own generative model, not the uniqueness or correctness of NMPI chemistry.

Synthetic conductivity records across composition/temperature inputs recover H=0.6. Real calibration still requires measured ionic mobility/conductivity and a justified morphology approximation. Local conditional normal intervals do not represent thermodynamic or model-form uncertainty.

## Scientific limits that remain

- The 80/5/15 water–toluene–SLS formulation is not established as a stable microemulsion. Percent basis and preparation details require experimental confirmation. Volume-basis NMPI loading is provisional; mass basis requires prepared total molarity.
- Feed fractions do not determine environment fractions, K, D, activity coefficients, exchange, conductivity or k0. The new water/oil/interface example fractions 0.7/0.1/0.2 are explicitly independent illustrative assumptions.
- No measured NMPI partition coefficients, species-charge assignment, formal potential or mechanism are claimed. Separate neutral/charged transfer inputs allow hypotheses; they do not establish the identity of a reduction intermediate.
- Homogenized 1D planar environments do not resolve droplets, micellar surfaces, true geometry, local ionic charge, electric fields, migration, ion binding or thermodynamic phase stability.
- Charge verification is redox-equivalent/faradaic and lumped capacitive accounting. No claim of a solved local electroneutral or full-cell counter-electrode charge balance is made.
- Only one environment directly contacts the electrode. First-cell phase concentrations approximate surface concentrations. E0/reference conversions between environments are not automatic. Constant capacitance and empirical cathodic background are optional approximations.
- The EC product is a cumulative equivalent inventory, with no spatial transport or specified proton/ionic product chemistry. The finite outer boundary is insulating; there is no external bulk reservoir replenishment.
- Joint fitting estimates only shared k0 and EC loss. Diffusion, partition and background assumptions are fixed; no global identifiability proof, bootstrap/model-selection inference, held-out experimental validation or arbitrary reaction-network fitting is provided.
- Matched blank correction requires negligible iR (<0.1 mV using original current); significant-iR blank subtraction is rejected rather than treated as physically exact.
- Conductivity calibration fits one global H, not a temperature/phase law. No phase stability follows from a good conductivity fit.
- The installer requires desktop Python 3.12 and internet for packages. It is not native/signed, is not an offline bundle and does not run on iPadOS. A separately hosted instance can be used from Safari; no deployment was performed.

## Next steps within scientific validation

1. Establish formulation basis, densities, reproducible preparation, phase stability and actual accessible environments.
2. Measure blank/analyte CV at several rates and known references, conductivity versus composition/temperature, and independent partition/transfer parameters.
3. Calibrate only identifiable parameters, check held-out conditions and residual structure, and quantify model-form uncertainty.
4. Extend independent benchmark and finer-boundary/convergence studies before quantitative publication use.

No MVP 0.3 implementation, merge, deployment or GitHub push was performed. The MVP 0.2 software acceptance checks and remaining experimental limitations are deliberately reported separately.

## Downloadable delivery

PHYSIMESH_MVP02_Installer.zip contains complete source, the Python-assisted desktop installer and OS launchers, pinned dependencies, example configurations, synthetic inference inputs, plots, numerical exports, test logs and both PDF reports. BUILD_MANIFEST.json in the archive records the development commit and SHA-256 of each included file. A separate .sha256 file verifies the ZIP. Virtual environments, browser binaries and caches are excluded.

Final verification: 44/44 automated tests passed in each of the development and isolated fresh-install environments; a subsequent four-test UI regression pass covered the final equation layout. Chromium's coupled simulation, phase-data download, configuration reload and desktop/iPad-sized viewport checks passed with no page errors. Native iPadOS, Windows and macOS execution were not tested.
