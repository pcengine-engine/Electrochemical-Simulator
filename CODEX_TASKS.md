# Codex Implementation Roadmap — ordered, acceptance-tested

## Priority 0: Scientific correctness and API hardening
- Convert configuration to typed validated schema with units (pint or explicit SI), record recipe mass/volume basis and densities.
- Make every output distinguish exploratory/fitted/validated. Ensure no unsupported geometry or physics is silently accepted.
- Add verification cases: planar reversible CV peak separation/scan-rate scaling, first-order EC kinetics, mass/charge balances, finite domain limits, iR correction, independent time/space refinement.
- Extend test coverage for cathodic background and waveform handling. Add CI.

## Priority 1: Guided user interface
- Implement a wizard: electrolyte type → composition → electrode material/geometry → electrolyte quantity and cell dimensions → experiment → physics preview → run → postprocessing.
- Conventional: solvent/salt/redox concentration and properties. Microemulsion: oil/water/surfactant/cosurfactant identities, fractions, densities, aggregate characterization, salt, redox species.
- Electrode: working/counter/reference material, radius/width/height, porosity (only when solver supports it), electrode spacing and area.
- Input validation: unit conversion, nonnegative amounts, mixture normalization, realistic potentials, warnings for missing reference and blank CV.

## Priority 2: Composition-driven physics
- Add Gibbs energy and activity models with parameter provenance; electroneutrality and ionic strength; electrochemical potential equilibrium for charged species.
- Distinguish thermodynamic environments from macroscopic phases; model equilibrium partition and finite interenvironment transfer consistently.
- Fit conductivity using ion concentrations, mobility, correlated motion and morphology; provide experimental calibration and uncertainty.
- Add competing HER and protonation reaction networks with parameter estimation and blank CV controls.

## Priority 3: Geometry and full-cell battery
- True axisymmetric disk, radial cylinder/sphere, porous-electrode and flow-cell PDEs; do not label them supported before benchmark verification.
- Add electrolyte potential, solid-phase current, membrane transport, reservoir circulation, SOC, energy efficiency and cycling.
- Integrate mesh refinement, stiff implicit solver and conservation diagnostics.

## Priority 4: Scientific publication
- Model registry with equations, assumptions, citations and parameter provenance.
- Automated experiment ingestion, baseline subtraction, fit diagnostics, confidence intervals, held-out predictions.
- Convergence studies, benchmark comparison, publication-ready SVG/PDF, methods and reproducibility appendix.

## Safety rules for Codex
- Do not claim mechanisms are established by one CV.
- Never fabricate experimental values, references or validation status.
- Preserve existing tests and add new ones before physics extensions.
- Do not implement unsupported geometries as area-only substitutions.
