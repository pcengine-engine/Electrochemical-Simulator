# Known limitations

Numerical verification is configuration-, policy-, cycle- and source-specific. Arbitrary UI forward solves remain UNVERIFIED. Asymptotic-order failure yields INCONCLUSIVE even when fine-level differences look small. GCI is an engineering estimate; no probabilistic uncertainty claim.

Only uniform planar meshes are implemented. Disk/rectangle dimensions set area; disk edges and true geometry-specific diffusion are unsupported. Graded mesh is rejected; A15 is a conditional skip. No convection, resolved droplets, porous transport, migration, activity field or concentration-dependent transport laws. Constant-capacitance and empirical background models are limited approximations. The t=0 sample is an initial snapshot rather than an independently equilibrated electrode solution.

Literature D and k0 are apparent parameters calibrated by the source authors from the same CV data. Effective homogeneous replay is not a validated coupled morphology model. Equal Ox/Red D, alpha, E0, residual resistance, capacitance and concentration interpretation are exposed assumptions. Mass recipes are preserved and do not identify environment volume fractions. Conductivity measurements are recorded but do not constrain actual residual Ru without a measured current path and compensation details.

Figure-derived curves support conditional comparisons only. Raw experimental timing, formal potential, residual 85% iR compensation behavior, blanks, repeated measurements and uncertainty are unavailable. Do not claim absolute-potential validation or independent property prediction. NMPI 80/5/15 is exploratory; no stable microemulsion assertion.

Material names, redox identity, counter electrode and reference labels are metadata until calibrated properties are supplied. No automatic reference conversion. Total electrolyte volume is an inventory input. Remaining gaps require measured data, not changing inputs to improve target agreement.

No native iPad installer, signed native binary, fresh multi-platform installer qualification, merge, deployment or GitHub publication. Desktop Python installer launchers are preserved. Access from iPad requires a separately hosted instance.

Next steps: acquire independent raw CV and property measurements with metadata; lock independent E0/compensation/blank parameters; test extrapolation on held-out rates and compositions; verify graded meshes before enabling; extend geometry/migration physics only with new equations and acceptance tests.
