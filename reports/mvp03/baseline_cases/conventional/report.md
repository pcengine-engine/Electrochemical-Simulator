# PHYSIMESH MVP 0.2 simulation report

Exploratory; no experimental validation.

Reference: Ag_AgCl; cathodic current is negative; no reference conversion.

## Governing equations

r=k0*f_kin*(c_O,s*exp(-alpha*nF*eta/RT)-c_R,s*exp((1-alpha)*nF*eta/RT)); I_F=-nFAr

eta=E_interface-E0; E_interface=E_applied-Ru*(I_F+I_background+I_capacitive)

kappa_NE=F^2/(RT)*sum(z_i^2*D_i*c_i); kappa_eff=kappa_NE*H*epsilon/tau

Ru=g*spacing/(kappa_eff*A) when conductivity mode is selected; otherwise supplied Ru

Q_inventory=nF*C_total*V_total; simulated layer volume=A*L; mass-specific loading uses C_total=loading_mol_per_kg_mixture*density_kg_m3

I_background=-A*j_scale*softplus(clip((E_onset-E_interface)/slope,-80,80))

dc_O/dt=D_O*d2c_O/dx2-k_out*c_O+k_in*c_res,O; dc_R/dt=D_R*d2c_R/dx2-k_loss*c_R-k_out*c_R+k_in*c_res,R

## Assumptions and limitations

Finite planar layer, zero flux at x=L; disk geometry uses area only, no edge or radial physics.

First-cell concentrations approximate the electrode surface; refine space and time independently.

No phase stability prediction, Poisson/Nernst-Planck field, migration, mechanistic HER or full battery model.

Background current is empirical and does not consume modeled redox material. Names of materials/species do not supply calibrated parameters.

All example parameters are illustrative; absence of an oxidation peak is not a uniquely established mechanism.

Conductivity and fixed phase potentials do not establish charge regulation or electroneutrality. Species charge is accounted through the effective electrode reaction only.

Legacy immobile reservoir model retained with phenomenological two-pool rates and split exact local decay; no double-layer current.

## Numerical diagnostics and provenance

```json
{
  "relative_mass_balance_error": 1.964801369691059e-13,
  "inventory": {
    "nominal_redox_M": 0.001,
    "redox_moles": 2e-05,
    "single_side_theoretical_C": 1.9297066424000002,
    "single_side_theoretical_mAh": 0.5360296228888889,
    "single_side_utilized_mAh": 0.5360296228888889,
    "warning": "A full battery requires both half-cells, membrane, flow, SOC and polarization models."
  },
  "conductivity_S_m": 1.0,
  "uncompensated_resistance_ohm": 0.0,
  "conductivity_provenance": "illustrative input",
  "electrical_closure_max_error_V": 0.0,
  "parameter_provenance": {
    "status": "illustrative until documented"
  },
  "solver_mode": "legacy",
  "initial_reduced_fraction": 0.0,
  "electrode_boundary": "cell_center"
}
```

Raw data: cv.csv; aggregate profiles: profiles.csv; phase concentrations where enabled: phase_profiles.csv. Reproduce using config.json and dependency versions in manifest.json.
