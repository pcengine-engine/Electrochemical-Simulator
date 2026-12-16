# PHYSIMESH React workbench

Use Node.js 22+ for the frontend and the release-supported Linux x86-64 / Python 3.12 environment for the Beta API.

## Launch locally

From the repository root in Linux or WSL:

```bash
bash scripts/install_beta.sh
umask 077
mkdir -p .runtime/beta
export PHYSIMESH_JOB_DB="$PWD/.runtime/beta/jobs.sqlite"
export PHYSIMESH_API_PORT=8710
export PHYSIMESH_API_TOKEN="$(.venv/bin/python -c 'import secrets; print(secrets.token_hex(32))')"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
.venv/bin/python -m uvicorn electrochem.api.beta_app:factory --factory --host 127.0.0.1 --port "$PHYSIMESH_API_PORT" --workers 1
```

In another shell, set the same PHYSIMESH_API_TOKEN and port for the Node process. Use the uncommitted frontend/.env file based on .env.example or launch both processes from a parent shell that supplies the values. When using Windows Node with WSL, check that Windows can reach the Linux API through loopback. You can also use Linux Node in the same WSL distribution. To run alongside Streamlit, supply the shared variables to scripts/launch_beta.sh and use its API instead of launching a second Uvicorn process.

```bash
cd frontend
npm ci
npm run dev
```

Open http://127.0.0.1:5173. For the production bundle run npm run build followed by npm start. The Node gateway listens on loopback and forwards only allowlisted workbench routes. Keep it on the local machine.

## Reproduce a run

Open Experiment builder, load Formal potential, and review the supplied hypothetical evidence. Set the exploratory and assumptions consent flags if you accept them, then select Review with API and Start simulation. Open the CV, profiles, heatmap or 3D view when job execution succeeds. Reports and Evidence JSON use the same saved run digest. The browser remembers generalized IDs that were started through it. Enter an existing ID to open a run from another client.

## Source layout

- src/main.tsx supplies navigation, connection state, history, and lazy feature loading.
- src/Builder.tsx supplies experiment editing, authorization and property screening.
- src/Studio.tsx and src/charts supply monitoring, playback and visualization.
- src/Analysis.tsx supplies scientific reports, comparison and uncertainty.
- src/api.ts and src/run.ts centralize API calls and cancellable polling.
- server.mjs supplies the same-origin gateway and production server.
- tests/ contains gateway and real Beta API integration tests.

## Verification

Run npm test for gateway tests and npm run test:integration against a running workbench and Beta API. Set PHYSIMESH_TEST_URL if using a different workbench port. Integration tests enqueue a real generalized job and a seeded reference uncertainty study. Use a dedicated job database for verification and a Linux filesystem that supports SQLite WAL across processes.

For the browser workflow, set PHYSIMESH_BROWSER to the absolute path of an installed Chromium-based browser, then run node tests/browser.mjs. Set PHYSIMESH_SCREENSHOTS to a writable directory to capture the screens.

See [the API integration reference](../docs/frontend-api.md) for route and scientific limitations. A signed-in or remote deployment would need a separate access-control and deployment design.

## Guided experiment entry and 3D axes

Open Experiment builder and enter the compound, solution, starting concentrations, electrode, and scan. Enter concentration units on both fields, or explicitly select No reduced species initially. Confirm the concentrations, supply traceable physical properties, then select Prepare experiment. The builder lists unresolved fields together and shows normalized values. The Lawsone and Juglone suggestions cover an exploratory acetonitrile one-electron pair. They supply identity, while the user supplies the physical properties. Formal potential loads a guided hypothetical reference for trying the workflow. Advanced contains direct JSON import, structured fields, and the editor. The Calculated diffusivity example opens the existing source-bound Stokes–Einstein workflow.

In 3D explorer, X is electrode distance, Y is elapsed time, and Z is concentration. The concentration range is shared across species by default. Auto-fit uses the selected species' range. Display unit changes leave the result and CSV units intact. Export 3D image saves the current camera view with axes and the color legend.
