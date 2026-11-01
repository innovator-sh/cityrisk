# Runbook

How to bring the demo up, check it, and recover when something fails. The demo itself is
[`DEMO_SCRIPT.md`](DEMO_SCRIPT.md). Deploy shape: one process serves the dashboard at `/` and the
API at `/api` on one port. Locally it runs as one container (defects.md D-801); the shared link is a
Hugging Face Gradio Space that hosts the same app (defects.md D-802).

| Path | Where | When |
|---|---|---|
| Primary | Local compose on the demo laptop, `http://localhost:8000` | Always. It needs no network once the image is built. |
| Shared link | Hugging Face Space, `https://dvd1906-cityrisk.hf.space` (Space page https://huggingface.co/spaces/DvD1906/cityrisk) | For judges and remote viewers, and if a laptop fails. |
| Last resort | `docs/demo.mp4` (the owner records it, phase_8_ship.md P8-8) | When nothing else works. |

## Commands

Run from the repository root.

```bash
# Build and start (the first build needs network for base images, pip and npm)
docker compose up --build -d
docker compose ps                      # wait for "(healthy)"
curl -s http://localhost:8000/api/health
docker compose logs -f cityrisk        # Ctrl+C stops following, not the container
docker compose down                    # stop

# Without compose
docker build -t cityrisk . && docker run --rm -p 8000:8000 cityrisk
```

The image runs `make precompute` during the build, so the uncertainty bands are inside it. A
container start is a load from that cache.

Checks:

```bash
make setup                             # once per machine: .venv and web/node_modules
make test                              # unit and API tests (Docker tests excluded)
make smoke                             # API smoke suite
make lint

# Offline: starts the image with --network none, checks /api/health, the dashboard at /,
# and that /api/city equals the in-process API exactly
docker compose build
.venv/bin/python -m pytest tests/test_offline_boot.py -m docker -q

# Browser end-to-end against the running stack (first time on a machine:
# cd web && npx playwright install chromium)
cd web && E2E_BASE_URL=http://localhost:8000 E2E_API=real npx playwright test

# The demo script's numbers still match the API
.venv/bin/python scripts/fill_demo_script.py --check
```

Development mode is not the demo path: `make run` (API on port 8000) and `make web` (dashboard on
`http://localhost:5173`). Do not run it next to compose; both use port 8000.

## The day before, on each demo laptop

1. `git fetch && git checkout <demo tag or branch>`.
2. `make setup`, then `docker compose build`. After this step the laptop needs no network.
3. Run the offline check, the browser end-to-end suite and `make smoke` (commands above).
4. Run `scripts/fill_demo_script.py --check`. Print `docs/DEMO_SCRIPT.md`.
5. Copy `docs/demo.mp4` to the laptop and to a phone.

## Timeline

Adapted from phase_8_ship.md P8-4 for one container (D-801).

| When | Do | Pass if |
|---|---|---|
| T-60 | `git checkout <demo tag>`; `docker compose up -d`; wait for `(healthy)`. Open `http://localhost:8000/#/`. Switch "Sources" on in the top bar. | City risk shows its GRAPH badge and equals the value in `DEMO_SCRIPT.md`. |
| T-45 | `make smoke`. Browser end-to-end against `http://localhost:8000`. Offline check (`test_offline_boot.py`). | All green. |
| T-30 | Open `https://dvd1906-cityrisk.hf.space`. `curl -s https://dvd1906-cityrisk.hf.space/api/health`. In the Space, open the Logs tab. | `/api/health` answers `"status": "ok"`. The log shows the startup line and one "plan warmed" line per extra scenario (see "Space logs"). |
| T-20 | Top bar: "Scenario: Vendor compromise". Click "Vendor Remote Access Gateway 1", then "Full details". Check the Overview brief and the Compliance tab. Switch back to "Scenario: Baseline". | The brief renders with "Written from the engine's results". The Compliance tab shows the reporting clock and the guidance list. |
| T-10 | Tab 2: `http://localhost:8000/#/live?source=hai&start=1`. Time the seconds from start to the first "Attack labelled in the data" detection. Write the number on the printed script. Stop the replay. | The replay streams. The threat level reaches Elevated during the attack. This also warms the parquet reads. |
| T-5 | Turn Wi-Fi off. Reload `http://localhost:8000`. Open a drawer, run a what-if, open Priorities, start and stop a replay. Then reset: Model page "Reset all to the defaults" if anything changed, "Scenario: Baseline", drawers closed, tab 2 on `#/live` not started. | Everything renders with no network. |
| T-0 | Follow `docs/DEMO_SCRIPT.md`. | |

The Space needs no warm-up loop: Spaces sleep only after 48 hours without traffic. After a restart
the Space clones the repository and runs `make precompute` before it serves, so open it well before
T-30 if it was asleep. Once it serves, the first request takes about 10 s and the background plan
warm-up about 16 s more.

## Fallbacks

1. **The Space is down or slow.** You are already on local compose. Nothing to do.
2. **The laptop dies.** Second laptop, same tag, image built the day before: `docker compose up -d`.
   Or open `https://dvd1906-cityrisk.hf.space` on any machine with a browser.
3. **Everything is down.** Play `docs/demo.mp4`.

## The Hugging Face Space

The Space is a Gradio Space used only as a host (defects.md D-802; Docker Spaces need a paid plan).
Its repository holds the four files in `deploy/gradio-space/`: `README.md` (Space settings),
`requirements.txt` (only `uv`), `runtime-requirements.txt` (the pinned stack) and `app.py`. The
Space image is Python 3.10; at start-up `app.py` first fetches Python 3.11 with `uv`, installs
`runtime-requirements.txt` and restarts itself on 3.11 (about a minute). Then `app.py`:

1. clones the private GitHub repository with the Space secret `GITHUB_TOKEN` (it is removed from
   the environment first, and `.git` is deleted). Use a fine-grained token (this repository only,
   Contents read-only) if you are a member of the D3C0Y-1-0 organisation. An outside collaborator
   cannot pick the organisation as the token's owner: use a classic token with the `repo` scope and
   a 7-day expiry instead, authorise it for the organisation's SSO if GitHub asks, and revoke it
   after the demo. A classic token can read and write every repository the account can reach;
   only Space owners can see secrets;
2. runs `make precompute`;
3. serves the same FastAPI app, the prebuilt dashboard from `deploy/dashboard-build/` at `/`, and a
   small Gradio page at `/gradio`, on port 7860.

The Space variable `REF` selects the branch or tag to run (default `main`). For a paid plan,
`deploy/hf-space/` holds a Docker Space that builds the root image instead.

### Rebuild after a change

1. If the change touches `web/`, run `make dashboard-bundle` and commit `deploy/dashboard-build/`.
   The Space has no Node, so it serves the committed bundle, not `web/`.
2. Push the change to the branch that `REF` names (normally merge it into `main` through a pull
   request).
3. In the Space: Settings, then "Factory rebuild". The new start clones the new commit.
4. Watch the container log (below).
5. `curl -s https://dvd1906-cityrisk.hf.space/api/health`: `"status": "ok"` and `models_loaded` lists `cve_xgb`, `hai_if`
   and `msu_rf`.
6. Open `https://dvd1906-cityrisk.hf.space` and check the city risk against `DEMO_SCRIPT.md`.

To change the Space's own files, upload the files in `deploy/gradio-space/` to the Space repository
(Files tab, or a git push to the Space repository); the Space rebuilds. To rotate the token:
Settings, "Variables and secrets", replace `GITHUB_TOKEN`, then "Factory rebuild".

### Space logs

Expected lines after a start, in this order:

- `bootstrap: Python 3.11 environment` and the package install (the Space image is Python 3.10).
- The precompute output (`make precompute` runs before the API starts).
- `ZeroGPU start-up report sent (no GPU function is ever called)`.
- `precomputed scenario=<name> ...` for each scenario (the API's stage timings).
- `startup profile=demo scenario=baseline scenarios=<n> startup_ms=<ms> (budget < 40000, D-304)`:
  the API is serving.
- `plan warmed scenario=<name> ms=<ms>` once for each scenario other than baseline
  (vendor_compromise, iot_botnet, insider_sldc). Until these appear, the first plan request on that
  scenario computes it.

`could not clone ...` means the token or `REF` is wrong. `no dashboard bundle at ...` means
`deploy/dashboard-build/` is missing on that branch (step 1 above). A `plan warm-up failed
scenario=<name>` line means that scenario's plan is computed on first request instead; the server
keeps running.

Seen on the first live start (2026-11-01): one `GET / status=500` in the first second after
`Uvicorn running`, then `200` on every request, and it did not recur on any kind of request. Within
a minute of going live a bot probed for `/.env`, `config.js`, `/file=secrets.toml` and similar
paths. Every probe got 404: the app serves only the dashboard bundle, `/api` and `/gradio`, and the
token is removed from the process after the clone. This happens to every public URL.

Use the direct `*.hf.space` address for the demo. Inside the huggingface.co page the dashboard runs
in an iframe, and browsers that block third-party cookies then drop settings changes.

## Reset between runs

- Reload the page. The activity log and the scenario choice live in the browser and reset.
- Model page: "Reset all to the defaults". Settings changes live in the session on the server and
  survive a reload.
- Stop any running replay.
- If in doubt: `docker compose restart`, then wait for `(healthy)`.

## Optional LLM explainer

Off for the demo. It is the only runtime network call (defects.md D-702), and the template briefs
are grounded by construction. The variables that turn it on are in the P7 block of
`docs/PHASE_STATUS.md`; the image does not include the extra packages it needs.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `docker compose up` fails: port 8000 in use | Stop `make run` or another stack: `docker compose down`, `lsof -i :8000`. |
| Container stays `(health: starting)` | `docker compose logs cityrisk`. Wait for the `startup ... startup_ms` line. |
| Dashboard says "The city could not be loaded" | The API is not up yet. Wait for `(healthy)`, then reload. |
| Numbers differ from `DEMO_SCRIPT.md` | Scenario, settings or an old image. Reset (above). After a code change: `docker compose up -d --build`, then `scripts/fill_demo_script.py --check`. |
| `/api/docs` is blank offline | Known: Swagger UI loads its files from a CDN in the browser (defects.md D-406). The dashboard is unaffected. |
