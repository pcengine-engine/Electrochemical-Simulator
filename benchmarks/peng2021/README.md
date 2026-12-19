# Peng A/C/E conditional benchmark audit

Source candidate: Peng et al. (2021), **Decoupling Conductivity and Solubility in Electrolytes Using Microemulsions**, DOI 10.1149/1945-7111/ac180b. Public accepted manuscript: https://www.osti.gov/servlets/purl/1860729 . This is not the separate 2021 Electrochimica Acta article. Confirm identity against the paper the user intends to upload.

The current workspace did not contain the Peng runner or experimental CSV referred to in the request. Existing MVP 0.2 files were inspected and identified as numerical/synthetic, not relabeled as Peng data. The new conditional JSONs are source-transcribed reconstructions, not replays of a missing original benchmark file.

`reference.json` distinguishes tabulated observations, approximate graph readings, CV-calibrated apparent D, explicit common assumptions and missing data. `case_A/C/E.json` preserve weight recipes and contain frozen physical inputs. Do not optimize them against the same peak values for this audit. Reported Fc loading in mol/kg-mixture requires density to become mol/m³. Common density 1000 kg/m³ is an assumption, not a source measurement.

No phase fractions or partition coefficients were invented. A single effective-bulk environment with source apparent D is used as an explicit reduction. Source D is already CV-derived; apparent current agreement is not independent validation. Public-source graphs imply approximate conductivity/EIS resistance readings, not raw instrument measurements. Published CV is labeled iR-corrected, while raw voltage and compensation settings are missing.

From project root:

```bash
.venv/bin/python -m pytest -q
.venv/bin/python scripts/audit_equations.py > results/peng_audit/execution.log
.venv/bin/python scripts/audit_inputs.py > results/peng_audit/input-audit.log
.venv/bin/python scripts/summarize_equation_audit.py > results/peng_audit/summary-derivation.log
.venv/bin/python scripts/extend_grid_audit.py > results/peng_audit/extended-grid.log
.venv/bin/python scripts/refine_case_A.py > results/peng_audit/extended-A-960.log
.venv/bin/python scripts/write_equation_audit_report.py
```

The first runner executes both boundary methods, three cases, dt=0.5/0.25/0.1/0.05 s and N=60/120/240. It asserts unchanged physical-config hashes. Extension scripts investigate remaining peak-resolution differences at N=480, then A at N=960. The original 240-cell comparison remains saved; later grids do not replace it to hide disagreement.

The source preparation script needs the original DOCX downloaded to `results/peng_audit/sources/peng_2021_decoupling.docx`. The source is a DOCX despite search-engine PDF labeling. It is not bundled. Case JSONs and limited numerical records allow replay without redistributing the full paper. PDF rendering is optional, requires `docs/requirements.txt`, and uses the existing Linux document-builder fonts.

See `docs/PENG_EQUATION_AUDIT.md`, its PDF, `results/peng_audit/equation_traceability.csv`, and the `execution_status.json` plus test logs. No experimental validation pass is claimed; no merge/deployment is authorized or performed.
