# React workbench API integration

The beta factory attaches the reasoning application and its authenticated persistent-job, binary-result, diagnostic and interpretation routes, plus reference reporting and experimental comparison, bounded uncertainty, and generalized execution/reporting. The existing Streamlit workbench has separate reference and generalized workflows and talks to the same API. The named master specification PDF and existing test sources were absent from this package. The API implementations, shipped examples and release docs define this integration.

All upstream requests require exactly one Authorization: Bearer header. Requests with Origin are rejected. Generalized and uncertainty routes also require a loopback peer. The frontend uses a same-origin loopback server with fixed upstream address, a method and route allowlist, browser host/origin checks, and server-only token injection. OpenAPI is served upstream at /openapi.json and requires authentication.

| Method | Path | Input and result |
| --- | --- | --- |
| GET | /v1/status, /v1/beta/contract, /openapi.json | Health, reference scientific scope, request schemas |
| GET | /v1/generalized/policy | Current source hash, resource policy and qualification flags |
| POST | /v1/formulation/review | Review a bundled example or a typed formulation, optionally freeze a selected candidate, and return a replayable evidence bundle. This route does not submit jobs. |
| POST | /v1/generalized/authorize | GeneralizedRequest from policy.py. Returns status, normalized configuration JSON and digest, scientific-request and source digests, evidence and numerical setup |
| POST | /v1/generalized/property-screening | PropertyScreeningRequest. Returns conditional diffusivity or resistance evidence for the supplied inputs |
| POST | /v1/generalized/jobs | GeneralizedRequest plus expected_configuration_sha256, expected_source_sha256, and expected_request_sha256. Returns 202 and job id/state. Identical bound inputs may return an existing job |
| GET | /v1/generalized/jobs/{id} | State, timestamps, attempts, failure, digests and milestones |
| POST | /v1/generalized/jobs/{id}/cancel | Cancellation and latest job state |
| GET | /v1/generalized/jobs/{id}/result, /evidence | Verified result envelope and X-Result-SHA256. Evidence includes the saved job and request |
| GET / POST | /v1/generalized/jobs/{id}/report/{json or pdf} | Canonical report. POST supplies ExperimentalSubmission and returns the report with experimental comparison |
| GET | /v1/history | Legacy jobs only. Optional state, offset and count (1–16) |
| GET | /v1/jobs/{id}/result, /comparison | Legacy summary and backend baseline/optimized comparison |
| GET | /v1/jobs/{id}/solutions/{role}, /solutions/{role}/arrays/{name} | baseline or optimized manifest with units, shape, float64 and checksums. Arrays served as binary chunks |
| GET | /v1/jobs/{id}/diagnostics/{role}, /interpretation/{role}, /reasoning/{role}, /metrics/{role} | Legacy verification and derived evidence |
| POST | /v1/jobs/{id}/experimental-comparison/{role} | ExperimentalSubmission from beta/comparison.py. Returns backend-validated potential-domain comparison |
| GET / POST | /v1/jobs/{id}/report/{role}/{format} | Reference canonical reports and figure exports. Formats and guards in beta/report.py |
| GET | /v1/uncertainty/execution-policy | Bounded reference execution policy and current qualification status |
| POST | /v1/uncertainty/jobs | Study from uncertainty_execution.py. Exact reference JSON text and reviewed hashes, study type, draws, seed and three consent flags |
| GET | /v1/uncertainty/jobs/{id}, /result, /evidence | Progress, saved results and verification bundle |
| POST | /v1/uncertainty/jobs/{id}/cancel, /resume | State-dependent cancellation and restart. Generalized jobs have no manual resume API |

Job states are queued, running, cancelling, cancelled, succeeded, failed and interrupted. A succeeded job can carry a VERIFICATION_FAILED result. Generalized authorization emits EXPLORATORY_READY or HTTP 422 with a status and reason. Neither the contract nor authorization confers predictive eligibility. API errors use detail strings, structured status/reason, or validation issue arrays. Authentication failures use 401, origin/peer rejection 403, missing records 404, unavailable results 409, invalid data 400/415/422, and integrity or resource failures 503. The client renders other HTTP and connection failures as returned.

## Generalized result data

Arrays include time_s, potential_V, current_A (Faradaic for this model), reaction_flux_mol_m2_s, surface_mol_m3 [time][species], profiles_mol_m3 [time][species][cell], inventory_mol, balance_residual_mol, roundoff_added_mol, x_m and species_ids. Activity results include surface_activities and equilibrium_potential_V. Thermodynamics also provides equilibrium and overpotential with nulls for undefined values. Metrics are backend sampled metrics, verification contains baseline checks and paired spatial, temporal and domain refinement studies, and transport contains per-species summaries.

The generalized route is planar and homogeneous. It does not return independent capacitive current, multiphase geometry, interphase flux, or arbitrary-run comparison and uncertainty. A multiphase viewer would need an authorized route and a versioned result with environments, per-environment inventories and fields, spatial axes with bases, and time-aligned exchange fluxes. Arbitrary-run comparison would need a comparison route that validates model, basis, waveform and reference-electrode compatibility before returning aligned outputs. The frontend uses the canonical reports and retains measured-data comparison as its own workflow.

## Frontend architecture

React pages share a typed API client and run context. Vite forwards local development requests to the same server module used for the production bundle. Plotly renders 2D views and React Three Fiber renders a spatial-coordinate × time × concentration surface. Display decimation uses index selection, and evidence exports preserve original arrays. Local history stores only run IDs. The Node server never returns its credentials.
