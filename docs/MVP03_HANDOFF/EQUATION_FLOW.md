# Equation and data flow; error transmission

Input composition/temperature/electrode/waveform + property provenance -> concentration basis/geometry/area -> D, k0, E0, Ru, exchange rates (explicit sources/uncertainties) -> domain/mesh/time schedule -> implicit diffusion operator -> electrode-face concentrations -> BV flux and self-consistent iR/background current -> diffusion update -> optional exchange and chemical reaction -> conservation and equation residuals -> CV current/time/potential -> peak extraction/charge/curve norm -> independent convergence studies -> optimiser selects passing mesh -> predicted results and numerical quality report.

**Error ledger at each step:** units and input conversion; parameter provenance; matrix residual; face reconstruction/flux; nonlinear kinetics and iR residual; species positivity; operator splitting; mass inventory; peak interpolation and waveform sampling; spatial, temporal and domain truncation. Log local residuals and their propagated impact through sensitivities where possible; do not call residual magnitude a bound on output error without mathematical justification.

For a nonlinear implicit residual R(y[n+1],y[n],theta)=0, linearised perturbations satisfy δy[n+1] ≈ - (∂R/∂y[n+1])^-1 [(∂R/∂y[n])δy[n] + (∂R/∂theta)δtheta + δR]. This is a diagnostic relationship, not automatically a rigorous bound.
