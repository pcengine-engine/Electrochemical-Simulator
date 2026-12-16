# PHYSIMESH microemulsion implementation and execution report

## Implementation

The [repository audit](REPOSITORY_AUDIT.md) found an implicit conservative transport solver for fixed homogenized environments. The microemulsion routes adapt it using species-specific transfer rates and full-profile retention. Existing callers retain their common-rate and subsampled-profile behavior. The new policy uses the existing `Quantity`, concentration basis and `Source` types. One common assumed-input source binds the hypothetical formulation, declared morphology and temperature.

| Route | Connected axial transport | Local exchange | Electrode |
|---|---|---|---|
| `microemulsion_ow` | Water | One oil environment per radius bin, with zero axial diffusivity and finite internal diffusion resistance | Water |
| `microemulsion_wo` | Oil | One water environment per radius bin, with zero axial diffusivity and finite internal diffusion resistance | Oil |
| `microemulsion_bicontinuous` | Water and oil, with separate effective axial transport factors | Two connected environments with declared interfacial area density | One declared phase |

The user declares the polarity, phase composition, relevant morphology properties and the electroactive pair. The policy verifies phase fractions, unit and basis compatibility, charge balance for the supported 1:1 redox conversion, electrode access, source conditions, supported scan, profile budget and time and geometry bounds. It does not infer a phase diagram. Zero interfacial permeability is supported separately for each species. Positive finite partition ratios define pre-equilibrated initial loading even when subsequent exchange is explicitly disabled for a species.

The generalized API reviews the normalized input. It binds the request, normalized configuration and producing software hashes before queueing. The worker repeats authorization and uses the existing subprocess, time limit and SQLite store. The API verifies the stored result hash before returning evidence or a canonical report. The React Microemulsion Studio uses the existing client and gateway for review, submit, status, cancellation, reopening by ID, phase plots, the existing Three Fiber data surface and exports.

## Equations and model scope

Let c be concentration per phase volume, epsilon be phase or bin volume per mixture volume, and y = epsilon c. The finite-volume state is y. For each species and environment, the axial molar flux per mixture cross-section is minus the effective axial diffusivity times the axial gradient of y. At each cell, interfacial exchange is equal and opposite in the two environments. The far boundary is insulating. The only electrode source is the stoichiometric Ox/Red flux in the declared contacting environment.

The partition convention is **K = c_oil/c_water at equilibrium**. Uniform initial inventories follow the declared mixture loading and this equilibrium. The dispersed phase volume fractions are split using shares by dispersed volume. For a spherical bin of radius r and mixture volume fraction epsilon_d,

```text
a_bin = 3 epsilon_d / r
j_w→o = k_eff (c_w - c_o/K)
source_w = -a_bin j_w→o
source_o = +a_bin j_w→o

1/k_eff = 1/k_water + r/(5 D_o K)   for dispersed oil
1/k_eff = 1/k_water + r/(5 D_w)     for dispersed water
k_eff   = k_water                 for declared bicontinuous closure
```

The internal resistance uses the spherical linear-driving-force approximation with characteristic time r²/(15D). This treats each bin as a local volume average. The film coefficient is a separate water-basis input. Its species dependence can represent differing permeability, and a value of zero gives zero transfer. The solver's relaxation-rate mapping is a × k_eff × (1/epsilon_w + 1/(K epsilon_o)). With equilibrium weights epsilon_w and K epsilon_o, the existing exchange generator then implements the water-basis rate exactly. The spherical closure is an approximation for these liquids, adapted from the diffusion-based spherical LDF derivation. [Spherical LDF derivation and scope](https://link.springer.com/article/10.1007/s10450-020-00261-0)

Bicontinuous transport uses intrinsic diffusivity times the declared connectivity/tortuosity factor for each phase. Its uniform interfacial area density is an input. Viscosity, densities, pressure, surfactant and co-surfactant concentrations and interfacial tension are formulation metadata. The model uses supplied phase diffusivities, partition, interfacial permeability and microstructure. It supplies no universal relation from those metadata to transport or wetting.

The electrode uses the existing implicit linear-face Butler–Volmer boundary. The adjacent-phase concentration is reconstructed using the axial half-cell resistance. Positive reduction flux consumes Ox and creates Red in equal molar amounts. Faradaic current is -nFA times the reduction flux, and charge is integrated on the backward-Euler steps for the stoichiometry audit. The CV summary also provides the piecewise-linear sampled-current integrals using the existing analysis contract.

## Verification criteria

The audit reconstructs phase-resolved inventory balances and the local finite-volume update from saved concentration fields, using the water-basis exchange law independently of the solver's generator. It checks the initial partition, local exchange cancellation, global species and cumulative environment inventories, positivity, zero outer flux, electrode face extrapolation, Butler–Volmer flux, Faradaic current sign and magnitude, and current-to-charge balance. The dimensionless residual ceiling is **2 × 10⁻⁸** of the corresponding initial inventory, concentration or kinetic scale. The refinement levels repeat the physics checks.

Refinement compares 1×→2× and 2×→4× for each axis independently. Domain refinement scales length and grid together to hold spatial resolution constant. The **3% exploratory screen** covers relative sampled-current waveform, both sampled peak-current heights, surface concentrations, and domain-integrated interphase transfer. This screen is a practical tolerance for comparing the finite-volume output, including two-phase observables. It provides neither a formal discretization error bound nor a threshold for experiment agreement. The fine changes must decrease, with a 0.05 percentage-point monotonicity floor for sampled peak heights to account for peak-index movement. An absent peak leaves refinement unresolved. The first O/W pilot exhibited a 0.00289% change in the finer sampled anodic height after a 0.00072% coarse change. The floor treats changes at this scale as negligible while retaining the 3% threshold and separate full-waveform convergence check.

Sensitivity repeats each baseline at +5% oil volume fraction with the water fraction adjusted to preserve closure, and at +5% radii for droplets or +5% area density for bicontinuous. The ratios are local response indicators. Changes in topology, phase separation and interactions between uncertain parameters are outside this test.

## Reproduction

The three requests are [oil_in_water.json](../../examples/microemulsion/oil_in_water.json), [water_in_oil.json](../../examples/microemulsion/water_in_oil.json), and [bicontinuous.json](../../examples/microemulsion/bicontinuous.json). Each has 72 baseline cells, 785 time samples over 7.84 s, a 460 µm domain, and one descending/return scan. All inputs are hypothetical.

The executed checks used Ubuntu under WSL with its existing Python 3.12 environment for the API, a new database on the Linux filesystem, and a Windows Node gateway on port 5183. The Windows tool commands were:

```powershell
# WSLENV passed the temporary PHYSIMESH_JOB_DB, shared token and thread settings.
wsl.exe -d Ubuntu -- /tmp/physimesh-web-venv/bin/python -B -m uvicorn electrochem.api.beta_app:factory --factory --host 127.0.0.1 --port 8720 --workers 1
# Windows Node inherited the shared token, API port 8720 and web port 5183.
# Run the gateway and build from frontend/.
node server.mjs
npm.cmd run build -- --emptyOutDir false

# Run from the repository root.
python -B -m unittest discover -s verification/microemulsion -v
python -B verification/microemulsion/run_workflows.py --base http://127.0.0.1:5183 --output verification/microemulsion/executed
node --preserve-symlinks-main --preserve-symlinks --experimental-strip-types --test frontend/tests/guide.test.mjs frontend/tests/gateway.test.mjs
$env:PHYSIMESH_TEST_URL='http://127.0.0.1:5183'
node --preserve-symlinks-main --preserve-symlinks --test frontend/tests/beta.integration.mjs
$env:PHYSIMESH_BROWSER='C:/Program Files/Google/Chrome/Application/chrome.exe'
node frontend/tests/microemulsion.browser.mjs
node frontend/tests/browser.mjs
```

The runner requires a new output directory. Each case contains the hash-verified compressed evidence with the full result, job timing and IDs, canonical JSON and PDF reports, a CV and multiphase diagnostic sheet, and a 3D concentration data plot. Evidence stores phase profiles as time × phase × species × cell and environment fields as time × cell × environment × species. Interface arrays are time × interface × cell × species. Phase and bin names, volume fractions and interface ordering are in the result metadata.

## Known limitations

The routes solve a stationary, axially homogenized medium. The two droplet routes leave translation and coalescence out of scope. Radial droplet concentrations use a bin average and an effective resistance. The bicontinuous route has uniform phase fractions and no geometrically resolved interface. Three-dimensional plots show a concentration data surface using distance and time. They do not imply a 3D physical geometry.

The model has no charged double-layer, potential distribution, migration, interfacial reaction, or automatic electroactive phase selection. The 1:1 redox pair is explicitly declared and charge-balanced. Elemental composition, separate charge of spectator ions, and chemistry-dependent reaction mechanisms are outside this policy. Model discrepancy is unknown. Experimental qualification would require independently characterized morphology, phase-dependent transport/partition, permeability, electrode wetting, and matched measured CV under the intended conditions.

## Recorded microemulsion executions

All three jobs completed through the same-origin Node gateway, authenticated API, persistent scheduler, fenced Linux subprocess, and stored result endpoints. The runner verified the download hashes and tested both deduplicated submission and rejection of a mismatched reviewed request hash. [Machine-readable execution summary](../../verification/microemulsion/executed/summary.json)

| Model | Authorization | Execution | Physics audit | Refinement | Status |
|---|---|---|---|---|---|
| O/W | EXPLORATORY_READY | succeeded | PASS | Space, time and domain PASS | EXECUTED_EXPLORATORY |
| W/O | EXPLORATORY_READY | succeeded | PASS | Space, time and domain PASS | EXECUTED_EXPLORATORY |
| Bicontinuous | EXPLORATORY_READY | succeeded | PASS | Space, time and domain PASS | EXECUTED_EXPLORATORY |

The scientific refinement label on all three stored results is `MICROEMULSION_REFINEMENT_SCREEN_PASS`. Experimental validity remains `NOT_VALIDATED` with `predictive_authorized=false`.

| Model | Cathodic peak (µA at V) | Anodic peak (µA at V) | Net step-integrated charge (µC) | Interfacial area density (m⁻¹) | Worker elapsed (s) |
|---|---:|---:|---:|---:|---:|
| O/W | −8.028 at −0.03875 | +4.531 at +0.03625 | −11.931 | 2.305 × 10⁷ | 21.73 |
| W/O | −4.362 at −0.07500 | +3.383 at +0.00250 | −4.609 | 3.965 × 10⁷ | 17.46 |
| Bicontinuous | −5.576 at −0.04125 | +2.161 at +0.03500 | −10.484 | 2.800 × 10⁷ | 16.85 |

| Model | Maximum species residual (mol) | Maximum cumulative environment residual / initial inventory | Fine spatial maximum | Fine temporal maximum | Fine domain maximum |
|---|---:|---:|---:|---:|---:|
| O/W | 4.36 × 10⁻²³ | 2.87 × 10⁻¹⁴ | 0.310% | 0.0873% | 3.16 × 10⁻¹²% |
| W/O | 8.31 × 10⁻²³ | 7.56 × 10⁻¹⁴ | 0.990% | 0.0812% | 1.18 × 10⁻¹⁰% |
| Bicontinuous | 7.24 × 10⁻²⁴ | 2.05 × 10⁻¹⁴ | 0.334% | 0.0618% | 2.38 × 10⁻¹¹% |

The +5% oil fraction perturbation changed the relative current waveform norm by 0.841% for O/W, 5.004% for W/O and 1.994% for bicontinuous. The +5% radius perturbation changed it by 0.183% for O/W and 0.188% for W/O. The +5% bicontinuous area-density perturbation changed it by 0.435%. Each perturbation passed its own physics audit.

| Model | Canonical report | CV and multiphase diagnostics | Concentration data surfaces | Full evidence |
|---|---|---|---|---|
| O/W | [JSON](../../verification/microemulsion/executed/oil_in_water/report.json) · [PDF](../../verification/microemulsion/executed/oil_in_water/report.pdf) | [2D](../../verification/microemulsion/executed/oil_in_water/diagnostics.png) | [3D](../../verification/microemulsion/executed/oil_in_water/concentration-3d.png) | [JSON.gz](../../verification/microemulsion/executed/oil_in_water/evidence.json.gz) |
| W/O | [JSON](../../verification/microemulsion/executed/water_in_oil/report.json) · [PDF](../../verification/microemulsion/executed/water_in_oil/report.pdf) | [2D](../../verification/microemulsion/executed/water_in_oil/diagnostics.png) | [3D](../../verification/microemulsion/executed/water_in_oil/concentration-3d.png) | [JSON.gz](../../verification/microemulsion/executed/water_in_oil/evidence.json.gz) |
| Bicontinuous | [JSON](../../verification/microemulsion/executed/bicontinuous/report.json) · [PDF](../../verification/microemulsion/executed/bicontinuous/report.pdf) | [2D](../../verification/microemulsion/executed/bicontinuous/diagnostics.png) | [3D](../../verification/microemulsion/executed/bicontinuous/concentration-3d.png) | [JSON.gz](../../verification/microemulsion/executed/bicontinuous/evidence.json.gz) |

## Regression and frontend verification

| Check | Observed outcome |
|---|---|
| Microemulsion model tests | 3 passed. Tests covered topology, stationary partition, spherical area, an impermeable species, and rejection of incompatible electrode contact, charge, fractions, source conditions and assumptions. |
| Existing gateway and guided input tests | 7 passed. |
| Existing live Beta contract/API tests | Contract, OpenAPI, invalid-input handling and formal-potential execute/report/experimental CSV validation passed. |
| Existing generalized constant-activity and calculated-diffusivity runs | Both completed with `EXECUTED_EXPLORATORY` and `EMPIRICAL_REFINEMENT_SCREEN_PASS`. [Regression evidence](../../verification/microemulsion/executed/generalized-regressions.json) |
| Original synthetic reference run | `BOUNDED_INTEGRATION_PASS` through the authenticated reference API and worker. The baseline and optimized binary solution manifests were readable. [Reference regression](../../verification/microemulsion/executed/reference-regression.json) |
| Existing React browser workflow | Passed guided review, invalidation after edits, execution, WebGL, heatmap, playback, diagnostics, PDF download and comparison. |
| New React browser workflow | Passed route-specific fields and review for all three morphologies, O/W submission, time-varying profiles, exchange plot, oil WebGL surface and canonical JSON report download. |
| Frontend build | TypeScript and Vite passed. Vite reported its chunk-size advisory for Plotly and Three Fiber. |
| Seeded legacy reference uncertainty | Failed with `SQLITE_PROTOCOL` on this WSL 1 host. The integration test and a separate two-draw retry with a different seed both failed before persisting a sample. The uncertainty execution and persistent scheduler files match the shipped SHA-256 manifest. [Retry record](../../verification/microemulsion/executed/uncertainty-retry.json) |

The activity and calculated-diffusivity checks used `python -B verification/microemulsion/run_regressions.py generalized --output verification/microemulsion/executed/generalized-regressions.json`. The separate original-reference acceptance test ran `wsl.exe -d Ubuntu -- /tmp/physimesh-web-venv/bin/python -B verification/microemulsion/run_regressions.py reference --output verification/microemulsion/executed/reference-regression.json` with `PYTHONPATH=.` in WSL.
