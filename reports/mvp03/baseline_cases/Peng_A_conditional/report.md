# PHYSIMESH MVP 0.2 simulation report

Exploratory; no experimental validation.

Reference: SCE; cathodic current is negative; no reference conversion.

## Governing equations

r=k0*f_kin*(c_O,s*exp(-alpha*nF*eta/RT)-c_R,s*exp((1-alpha)*nF*eta/RT)); I_F=-nFAr

eta=E_interface-E0; E_interface=E_applied-Ru*(I_F+I_background+I_capacitive)

kappa_NE=F^2/(RT)*sum(z_i^2*D_i*c_i); kappa_eff=kappa_NE*H*epsilon/tau

Ru=g*spacing/(kappa_eff*A) when conductivity mode is selected; otherwise supplied Ru

Q_inventory=nF*C_total*V_total; simulated layer volume=A*L; mass-specific loading uses C_total=loading_mol_per_kg_mixture*density_kg_m3

I_background=-A*j_scale*softplus(clip((E_onset-E_interface)/slope,-80,80))

y_O,face=y_O,first-r*dx/(2D_O); y_R,face=y_R,first+r*dx/(2D_R); c_face=y_face/epsilon_contact

y_s,alpha=epsilon_alpha*c_s,alpha; dy_s/dt=D_s*d2y_s/dx2+G_s*y_s-delta_s,R*k_loss*y_R

w_s,alpha=epsilon_alpha*K_s,alpha; k_alpha_to_beta=lambda*w_beta/(w_alpha+w_beta); G_s*w_s=0

c_s,reference=C_s,total/sum(epsilon_alpha*K_s,alpha); initial Red fraction f_R, initial Ox fraction 1-f_R, both partition-equilibrated

K=(gamma_ref/gamma_target)*exp(-(DeltaG0+zF*DeltaPhi)/(RT)) when transfer-free-energy input selected

I_capacitive=A*Cdl*(E_interface_new-E_interface_old)/dt; EC product increment=dt*k_loss*A*dx*sum(y_R,new)

## Assumptions and limitations

Finite planar layer, zero flux at x=L; disk geometry uses area only, no edge or radial physics.

Half-cell Fick reconstruction supplies face concentrations; refine space and time independently.

No phase stability prediction, Poisson/Nernst-Planck field, migration, mechanistic HER or full battery model.

Background current is empirical and does not consume modeled redox material. Names of materials/species do not supply calibrated parameters.

All example parameters are illustrative; absence of an oxidation peak is not a uniquely established mechanism.

Conductivity and fixed phase potentials do not establish charge regulation or electroneutrality. Species charge is accounted through the effective electrode reaction only.

Homogenized, fixed volume fractions are independent of nominal feed composition; only one selected environment contacts electrode.

Diffusion/exchange/EC sink jointly backward Euler; species-specific exchange obeys detailed balance. Environment diffusion coefficients include any unresolved geometry effects.

E0 must be supplied for the contacting environment; no automatic formal-potential conversion between environments.

No spatial EC product field. Constant capacitance is a lumped optional circuit element, not an explicit double-layer model.

Legacy aggregate profiles use mol/total-volume; phase_profiles.csv uses mol/phase-volume. Initial faradaic flux is set to zero at t=0.

## Numerical diagnostics and provenance

```json
{
  "relative_mass_balance_error": 9.122988440216832e-14,
  "inventory": {
    "nominal_redox_M": 0.04,
    "redox_moles": 0.0004,
    "single_side_theoretical_C": 38.59413284800001,
    "single_side_theoretical_mAh": 10.72059245777778,
    "single_side_utilized_mAh": 10.72059245777778,
    "warning": "A full battery requires both half-cells, membrane, flow, SOC and polarization models."
  },
  "conductivity_S_m": 1.129190076301399,
  "uncompensated_resistance_ohm": 275.6858702663332,
  "conductivity_provenance": "approximate Figure 6 digitization",
  "relative_faradaic_material_balance_error": 8.987759337952324e-14,
  "capacitive_charge_max_error_C": 0.0,
  "electrical_closure_max_error_V": 1.6479873021779667e-16,
  "parameter_provenance": {
    "status": "CONDITIONAL reconstruction, not experimental validation",
    "measured": "mass recipe, loading, scan rate, T, area, reference, tabulated peak density and separation",
    "graph_read": "conductivity and EIS resistance approximately read from Figure 6",
    "calibrated_in_source": "apparent D from Figure 7 was derived from CV; reuse is circular for peak-current validation",
    "assumed": {
      "mixture_density_kg_m3": 1000.0,
      "E0_V_vs_SCE": 0.3,
      "k0_m_s": 0.0001,
      "D_oxidized_equals_D_reduced": true,
      "waveform_V": [
        -0.3,
        0.7,
        -0.3
      ],
      "double_layer_F_m2": 0.0,
      "loss_rate_s": 0.0,
      "domain_um": 500.0,
      "conductivity_slab_spacing_mm": 3.0
    },
    "not_inferred": "No environment fractions, phase partition coefficients or composition law have been inferred from weight fractions. Single effective bulk is an explicit model reduction.",
    "voltage_caveat": "Published CV is iR-corrected, but raw waveform, compensation fraction and raw CV files are absent; even an interface-coordinate comparison is conditional."
  },
  "solver_mode": "phase_resolved",
  "initial_reduced_fraction": 1.0,
  "electrode_boundary": "linear_face"
}
```

Raw data: cv.csv; aggregate profiles: profiles.csv; phase concentrations where enabled: phase_profiles.csv. Reproduce using config.json and dependency versions in manifest.json.
