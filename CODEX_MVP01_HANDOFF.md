# Codex assignment: finish MVP 0.1 ONLY

## Objective
Turn the existing Streamlit/Python research prototype into a usable, tested MVP 0.1 with an end-to-end guided workflow. Do not begin MVP 0.2/0.3 or claim experimental validation.

## First action
Read README.md, CODEX_TASKS.md, app.py, run.py, electrochem/model.py, and tests. Run baseline tests and sample simulations; record results. Audit scientific claims, dimensional consistency, and unsupported geometries. Create a short issue checklist.

## Required guided interface
1. Electrolyte: conventional or microemulsion.
2. Composition: chemical identities, units and basis (mass vs volume), solvent, surfactant, cosurfactant, salt, redox analyte; validate nonnegative values and normalized mixture. Include preset water 80/toluene 5/SLS 15, NMPI 0.01 M in toluene, marked illustrative and with ambiguous percent basis requiring confirmation.
3. Electrodes: working/counter/reference materials, working-electrode shape and dimensions. Only enable geometries actually solved; others marked 'not yet supported'. Do not equate disk with 1D planar transport without explaining approximation.
4. Quantity/cell: total volume, active volume, cell shape, spacing and area; calculate inventory with unit conversions. Do not assume electrolyte volume alone sets diffusion geometry.
5. Experiment: CV with start, vertex, end, scan rate, cycles, temperature and optional measured CSV.
6. Physics preview: show equations, assumptions, solver capabilities and parameter provenance.
7. Run: progress/error reporting, reproducible manifest, numerical outputs.
8. Results: CV forward/reverse curves, peak diagnostics, concentrations where available, CSV/JSON and SVG/PNG export; explain exploratory status.

## Scientific correctness requirements
- Keep the existing physically implemented planar 1D CV model as the MVP 0.1 solver; do not claim 2D/porous/flow geometries or complete microemulsion thermodynamics.
- Distinguish measured conductivity from Nernst-Einstein estimates and morphology corrections. Expose assumptions.
- Show no oxidation peak as a hypothesis-testing result, not a definitive mechanism; allow blank-background and EC reaction comparison.
- Ensure potential reference and current sign conventions are explicit. Do not invent reference electrode conversion.
- Reject invalid parameters and unsupported choices with actionable messages.

## Acceptance tests
- Fresh installation works from requirements.txt; Streamlit launches.
- Both electrolyte branches can be configured and saved/reloaded.
- Validated 80/5/15 preset can run under explicitly selected composition basis.
- Planar CV runs end-to-end and produces forward/reverse data and downloadable outputs.
- Unit and composition validation; waveform, mass conservation, finite-domain and solver regression tests.
- Numerical refinement check and clear exploratory vs verified vs validated labels.
- README includes exact installation, demo steps, limitations and reproducibility instructions.

## Workflow and permissions
Work in a feature branch. Commit in small reviewable steps. Run tests and report exact results. Do not merge or deploy without approval. Stop once MVP 0.1 acceptance criteria pass; document future MVP 0.2 work separately.
