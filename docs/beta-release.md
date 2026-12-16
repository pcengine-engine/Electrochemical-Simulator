# PHYSIMESH Electrochemical Beta 0.1

This is the internal Linux x86-64 workbench for the exact closed synthetic
reference. The deadline is 13 December 2026 at 23:59 IST
(18:29 UTC). The release verdict and executed evidence are recorded in
[evidence/beta/README.md](../evidence/beta/README.md) in the source repository.

## Install and launch

Use Python 3.12, Bash and util-linux on Linux x86-64. From the unpacked
package or source checkout, run:

```bash
scripts/install_beta.sh
scripts/launch_beta.sh
```

Open `http://127.0.0.1:8711` on the same machine. The local API listens
on port 8710. The launcher passes a generated token to the server
processes. The browser does not receive that token. Keep both services
on loopback. The launcher supports `PHYSIMESH_PYTHON`,
`PHYSIMESH_API_PORT`, `PHYSIMESH_UI_PORT` and `PHYSIMESH_BETA_STATE`.
If installing to an alternative virtual environment, give the launcher
its Python executable through `PHYSIMESH_PYTHON`.

The launcher's default private state directory is `.runtime/beta`.
It contains the project database, scientific job checkpoints and
`api.log`. Reuse the same state directory to reopen projects and jobs
after restart. On a startup error inspect that log and check port
availability, the Python environment, free space and the installation
of `prlimit`. Restart a stopped launcher with the same command.
A saved project restores the request and selected job. Review the
request again before authorizing another execution.

## Scientific use

Load and review the synthetic reference, inspect the property evidence,
and grant the required consents. The server authorizes the exact reference.
The guided editor and text interpreter surface missing information and
do not authorize unsupported chemistry. Use the history panel to observe
milestones, cancel jobs and open stored results. Baseline and selected
refinement are separate result identities.

Use the uncertainty panel for bounded hypothetical independent, correlated,
Sobol or conditional studies. Scope, progress and scientific qualification
are recorded separately. If a server interruption leaves a resumable
uncertainty checkpoint, reopen its job ID. The simulation and uncertainty
exports carry their scientific hashes.

For experimental comparison provide an ordered CSV with `potential,current`
headers, dataset provenance, units, reference electrode, relationship to
model inputs, and scan rate or area when known. Optional pointwise
uncertainties use `current_uncertainty` and `potential_uncertainty` headers.
Results are aligned only over supported scan-direction overlap. The closed
synthetic reference has a hypothetical reference electrode, so measured
literature data with a physical electrode label are rejected by that route.
The retained literature demonstration is separately scoped and
source-derived.

Reports read retained, hash-verified results. Download JSON for the
structured scientific record and PDF for the reading view. Preserve the
raw CSV or binary scientific export alongside the report when downstream
analysis needs every stored sample.

## Scope and fixed statuses

The original Stage 8C-V scope remains `QUALIFICATION_OPEN`. Complete
parameter rankings, numerical applicability, sampled-peak sensitivity
convergence and tight continuum extrema bounds remain unresolved.
Experimental validity remains `NOT_VALIDATED` and
`predictive_authorized=False`. The scientific model, qualification
thresholds and historical evidence identities are preserved.
