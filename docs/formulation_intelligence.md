# Chemical formulation presolver

The Stage 7F workbench reviews chemical identities, formulation compatibility and property evidence before solver review. It compares declared candidates and offers registry-backed solvent, cosolvent and supporting-salt identities for the researcher to investigate. Concentrations require a user declaration or source. The solver accepts the existing closed synthetic CV reference through its existing authorization gate.

The combined workbench also offers chemical identity lookup in Chemical formulation and Experiment builder. It checks the built-in registry, then the persistent SQLite cache, then PubChem PUG REST. It accepts names, CAS numbers, CIDs, molecular formulas and explicitly selected SMILES or InChIKeys. Candidate results include their PubChem source and retrieval date. Multiple candidates remain available for review. Initially unfamiliar compounds require internet access; previously saved queries and exact CIDs can be retrieved offline. The cache defaults to `chemical-identities.sqlite` beside `PHYSIMESH_JOB_DB` and can be overridden with `PHYSIMESH_CHEMICAL_DB`. Identity discovery does not establish a redox pair or supply condition-specific electrochemical parameters; the existing scientific review and authorization use their versioned evidence.

The Experiment builder reveals the property form after the researcher selects **Evaluate** for an identified compound. The generalized presolver resolves compounds, solvents and supporting electrolytes using PubChem, retrieves pure-solvent correlations from Thermo, estimates molecular size using PubChem conformer volumes or RDKit, and screens diffusivity with Stokes–Einstein and electrolyte conductivity with Nernst–Einstein. Where fitted data are available the Laliberte correlation estimates aqueous electrolyte viscosity. The SQLite `compound_properties` table stores molecular records, and `simulation_property_profiles` stores versioned proposals by chemical identity and experimental context.

For electrochemical inputs, the presolver proposes an editable electron-only redox reaction and matches individual literature observations by compound and conditions. The prior TEMPO measurements are retained as source records from [Table I and experimental methods](https://doi.org/10.1149/1945-7111/ad30d2). The Marcus outer-sphere screening proxy uses the calculated solvent dielectric, optical and transport inputs with an assumed prefactor. When its rate exceeds the intended CV starting time-step scale, the presolver retains the raw screening value and supplies a separate, editable exploratory kinetic scenario. A reference-specific reaction free energy supplied by the researcher can determine formal potential. When neither an applicable source nor a free energy exists, the formal potential is a labeled hypothetical starting value. These proposals are exploratory and do not establish the activity or stability of arbitrary compounds.

Editing the solvent, salt, temperature, viscosity, radius, redox direction, diffusivity or formal potential re-evaluates dependent suggestions. Manual entries are retained and unqualified estimates enter the simulator only as explicitly accepted assumptions. Conductivity is a screening result because the current generalized planar CV route assumes zero solution resistance. **Confirm properties** confirms the displayed reaction, concentrations and property values before the normal scientific readiness review and exploratory/assumption consent.

## Workbench and replay

Launch the workbench using the [Stage 7F instructions](../STAGE7F_README.md). Open **Chemical formulation presolver** and choose **Historical NMPI**, **New formulation**, **Upload request or evidence bundle**, or **Synthetic reference**. Enter roles and amounts with explicit bases, and record the bulk phase observation, redox pair, electrode and waveform when available. Use **Candidates to compare** to compare drafts and the displayed candidate context digest to attach property evidence or optional model screens. Upload a typed request for other supported declarations such as an explicit bulk ion inventory. The panel displays source locators, original units, uncertainty, compatibility, unresolved properties and score. Select a candidate to inspect its trace. To open the synthetic solver review, confirm the formulation, accept the hypothetical inputs and freeze the selection. The existing scientific review and its job consent controls still apply.

The zero-network CLI uses the same service as the workbench.

```bash
python -m electrochem.presolver.formulation_intelligence.handoff historical
python -m electrochem.presolver.formulation_intelligence.handoff synthetic --confirm closed-synthetic --assumed-consent
python -m electrochem.presolver.formulation_intelligence.handoff examples/formulation_intelligence/synthetic.json
```

[Historical NMPI](../examples/formulation_intelligence/historical.json) reproduces the incomplete 80/5/15 account with 0.01 M loading referenced to toluene. It stays `UNRESOLVED`. The reported peak remains an observation. A useful next experiment would document the feed basis and preparation, observe phase structure and electrode contact at the test temperature, and collect blank and analyte CVs on a named reference scale. Measured solubility and phase-specific mobility would help determine which transport model is applicable.

[Synthetic CV](../examples/formulation_intelligence/synthetic.json) includes the ranking, frozen selection, and exact authorized request digest. [Synthetic refusal](../examples/formulation_intelligence/synthetic-refused.json) demonstrates that candidate consent alone is insufficient. Replay recomputes the decisions and compares both snapshots and the bundle digest. SHA-256 binds the content for reproducibility. A researcher must supply all three job consents explicitly through the existing authenticated submission workflow, including the separate numerical qualification consent.

## Contracts and evidence

`FormulationRequest`, `FormulationCandidate`, `Ingredient`, `BulkIon`, `EvidenceRecord` and `PropertyScreen` reuse the strict Stage 2 `Record` JSON format. The manifest version is `formulation-intelligence.v1` and nested records retain `schema_version: "1.1"`. A bundle includes the typed request at `report.request`. Use it as the input template. `from_legacy_intake` imports `INTAKE_ONLY` drafts as unconfirmed constituent inputs and preserves quantities, experiment and reaction declarations. Phase and evidence for the new review must be attached explicitly.

An `EvidenceRecord` wraps a Stage 2 `ParameterRecord` plus `context_sha256`, `quality` and `license`. Populate `property.source` with the source ID, locator, method, version, date when available and scientific conditions. The candidate context hashes the formulation, experiment and reaction. The evidence content hash also captures the cited conditions, declared applicability, basis and uncertainty. The resolver checks `temperature_K`, `electrode_material`, `reference_electrode`, `phase`, `domain`, and sorted `ingredient_ids`, `solvent_ids`, and `salt_ids` when present in source conditions. Evidence fit still depends on the accuracy of the declaration. A context mismatch, unsupported dependency, conflicting applicable declarations or unknown basis leaves the affected value unresolved. The resolver accepts measured or literature declarations matched to the target context, restricted by the request's evidence policy. The exact bundled synthetic fixture can use its labeled hypothetical inputs.

The v1 registry contains traceable identity facts and possible roles. The registry's identity confirmation and the researcher's identity/role confirmation are recorded separately. Each registry record carries its individual locator. The data consists of independently transcribed identity facts and software-authored fixtures. Provider-specific source terms apply to external records. The versioned registry itself remains offline; the separate discovery cache stores PubChem identity records. [PubChem NMPI](https://pubchem.ncbi.nlm.nih.gov/compound/11074), [PubChem SDS](https://pubchem.ncbi.nlm.nih.gov/compound/3423265), [PubChem ferricyanide](https://pubchem.ncbi.nlm.nih.gov/compound/439210), [PubChem ferrocyanide](https://pubchem.ncbi.nlm.nih.gov/compound/9552077), [NIST 1-propanol](https://webbook.nist.gov/cgi/cbook.cgi?ID=C71238), [NIST 2-propanol](https://webbook.nist.gov/cgi/cbook.cgi?ID=C67630).

## Decisions and numerical domains

| Decision | Meaning |
| --- | --- |
| `REJECTED` | A hard constraint failed or the transport regime is unsupported. |
| `UNRESOLVED` | A required declaration is missing, outside its scope or in conflict. |
| `SCREENING_ONLY` | An applicable closure supplies a proxy for a required property. |
| `READY_FOR_REVIEW` | Required evidence and checks are present. An independent solver gate still applies. |

The v1 ranking assigns equal weight to conductivity and viscosity using fixed scales of 1 S/m and 0.01 Pa·s. Declared bounds use the less favorable end of each interval. Candidate ID breaks ties. The matched stability window must contain the complete sweep on its declared electrode and reference scale. The phase review requires observed or documented bulk continuity and electrode contact. Supporting salts require explicit adequacy evidence and a declared electroneutral ion inventory. A composition does not determine phase fractions. The review requires an explicit balanced reaction with sourced species identities and conventions.

| Screen | Closure and applicability |
| --- | --- |
| `stokes_einstein` | `D = kBT/(6πμr)` for a dilute spherical tracer in a homogeneous continuum liquid. Uses the existing typed Stokes–Einstein request and only propagates documented joint input bounds. |
| `conductivity` | `κ = F²Σ(z²DC)/(RT)` for dilute, independent mobile ions with environment-volume concentration and an electroneutral inventory. |
| `resistance` | `Ru = gL/(κA)` for the declared uniform current path. |
| `partition` | `K = (γref/γtarget) exp[−(ΔG°tr + zFΔφ)/(RT)]` under compatible standard states. Charged species require the phase potential. |
| `distribution` | `Cα = Kα Ctotal/Σ(εβ Kβ)` using supported environment fractions and equilibrium. Converts a total-mixture loading to environment-volume concentrations. |
| `effective_diffusion` | `Deff = Σ(εKD)/Σ(εK)` for fixed fractions and fast exchange. Applies only as a reduced transport screen. |
| `equilibrium_potential` | `Eeq = E°′ − (RT/nF)ln Q` using a confirmed reaction and reference, a sourced formal potential, and a compatible quotient convention. |

Screening results carry their inputs, applicability and uncertainty in the evidence report. The screens do not promote estimated values into accepted solver inputs. Kinetics and transfer coefficient use typed supplied evidence. Exchange, loss, capacitance, activity factors and density can be carried as typed evidence; the closed reference route remains fixed. Hansen, thermodynamic mixing models, remote property retrieval and novel reaction hypotheses require separately sourced models and evidence.

## Qualification and release record

Baseline repository `main` at `f17ca24b75c4fa62010c3d3548791ecf339e3063`. The generalized Beta source shown in the handoff was unavailable in this checkout. Integration uses the local Stage 7F workbench. The baseline passed 988 tests with one skip in 247.71 seconds on Linux ARM64 and Python 3.12. The regression command was `python -m pytest -n 4 --dist loadfile -q -p no:cacheprovider` in a four-CPU Linux container with networking disabled.

The frozen implementation at `af85ade` passed 1,019 tests with one skip in 395.76 seconds using the same command. The suite includes 31 formulation intelligence cases, 43 Stage 5D-V cases and nine held-out CV cases. The inherited skip is the conditional Alpha graded-mesh test. The final workbench download change was exercised by the browser run below.

The optional browser acceptance runner uses the local Python dependencies, Playwright and a current Chrome installation. From the repository root, run `PYTHONPATH=. python scripts/check_formulation_workbench.py /tmp/physimesh-formulation-browser`. It starts temporary loopback services and writes screenshots and the server log to the selected directory. The browser checks leave job submission pending in the existing consent form.

The browser acceptance passed in 63.13 seconds on local Chrome. It covered historical review, explicit identity selection for an ambiguous formula, phase and reaction inputs, the 10 Ω resistance fixture, export and replay, refusal without assumption consent, and handoff to authenticated solver review. The mobile check exercised a 390-pixel viewport.

A local macOS CPU timing averaged 0.15 seconds for a historical review and 0.54 seconds for a synthetic review over five runs per input. Compiling and replaying one frozen accepted bundle took 4.07 seconds.

Each example was replayed through the CLI and compared byte for byte with its checked-in JSON. The approved and refused synthetic bundles exercise both outcomes of the assumption-consent gate. The historical bundle preserves unsuccessful readiness checks and follow-up measurements.

Release status is local implementation for owner review. Experimental validity remains `NOT_VALIDATED`, predictive authorization is false, and the presolver does not execute a simulation. No experimental holdout data was supplied for this feature. Existing synthetic held-out CV and 1% convergence tests remain in the regression suite.
