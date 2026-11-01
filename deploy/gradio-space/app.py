"""CityRisk on a Hugging Face Gradio Space (ZeroGPU, free tier; defects.md D-802).

The Space is only a host. At start-up this file:
0. if it runs on the Space's Python 3.10, uses uv to fetch Python 3.11, installs
   runtime-requirements.txt into a virtual environment and restarts itself there (CityRisk needs
   Python 3.11 and the exact pinned versions its tests pass with);
1. clones the private CityRisk repository with the Space secret GITHUB_TOKEN (the token is removed
   from the environment first and `.git` is deleted, so nothing downstream can read it);
2. precomputes the uncertainty bands (`make precompute`);
3. builds the CityRisk FastAPI app, mounts a small Gradio page at /gradio and serves the prebuilt
   dashboard (deploy/dashboard-build) at /;
4. serves everything with uvicorn on port 7860.

Space settings -> Variables and secrets:
    secret   GITHUB_TOKEN  fine-grained token, this one repository, Contents: read-only
    variable REF           branch or tag to run (optional, default main)

Local test without cloning:  CITYRISK_LOCAL_SRC=/path/to/checkout python app.py
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO = os.environ.get("CITYRISK_REPO", "github.com/D3C0Y-1-0/KernelSanders_D3C0Y_DhruvBhagchandani")
REF = os.environ.get("REF", "main")
DEST = Path(os.environ.get("CITYRISK_SRC_DIR", Path.home() / "cityrisk"))
PORT = int(os.environ.get("PORT", os.environ.get("GRADIO_SERVER_PORT", "7860")))
HERE = Path(__file__).resolve().parent
VENV = Path(os.environ.get("CITYRISK_VENV", Path.home() / ".cityrisk-py311"))
BOOTSTRAPPED = "CITYRISK_BOOTSTRAPPED"


def bootstrap() -> None:
    """Re-run this file on Python 3.11 with the pinned runtime requirements (D-802).

    The Space image is Python 3.10. uv downloads a standalone Python 3.11, creates VENV and
    installs runtime-requirements.txt into it (about a minute), then this process is replaced by
    the same script on that interpreter. Nothing here touches the token.
    """
    python = VENV / "bin" / "python"
    uv = [sys.executable, "-m", "uv"]
    print("bootstrap: Python 3.11 environment", flush=True)
    if not python.exists():
        subprocess.run([*uv, "venv", "--python", "3.11", str(VENV)], check=True)
    requirements = str(HERE / "runtime-requirements.txt")
    subprocess.run([*uv, "pip", "install", "--python", str(python), "-r", requirements], check=True)
    env = {**os.environ, BOOTSTRAPPED: "1"}
    os.execve(str(python), [str(python), str(Path(__file__).resolve())], env)


def fetch_source(token: str, repo: str = REPO, ref: str = REF, dest: Path = DEST) -> Path:
    """Shallow-clone `ref` into `dest`; the token never appears in an error message."""
    if dest.exists():
        shutil.rmtree(dest)
    url = f"https://x-access-token:{token}@{repo}.git"
    proc = subprocess.run(
        ["git", "clone", "--quiet", "--depth", "1", "--branch", ref, url, str(dest)],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).replace(token, "***")
        raise SystemExit(f"could not clone {repo}@{ref}: {detail.strip()}")
    shutil.rmtree(dest / ".git", ignore_errors=True)
    return dest


def source() -> Path:
    local = os.environ.get("CITYRISK_LOCAL_SRC")
    if local:
        return Path(local).resolve()
    token = os.environ.pop("GITHUB_TOKEN", "").strip()
    if not token:
        raise SystemExit(
            "Set the Space secret GITHUB_TOKEN (read-only access to the CityRisk repository)."
        )
    return fetch_source(token)


def gradio_page(api_base: str) -> Any:
    """A small Gradio view of the same API. Every number keeps its provenance badge."""
    import gradio as gr
    import httpx

    def top_risks() -> str:
        with httpx.Client(base_url=api_base, timeout=30) as c:
            city = c.get("/api/city").json()
            assets = c.get("/api/assets").json()
        risk = city["city_risk"]
        rows = sorted(assets, key=lambda a: a["G"]["value"], reverse=True)[:10]
        lines = [
            f"**City risk:** {risk['value']:,.0f} person-hours "
            f"`{risk['badge']['kind']}`",
            "",
            "| Asset | Sector | Risk removed if secured | Source |",
            "|---|---|---|---|",
        ]
        for a in rows:
            g = a["G"]
            lines.append(
                f"| {a['name']} ({a['asset_id']}) | {a['sector']} | {g['value']:,.0f} "
                f"| `{g['badge']['kind']}` |"
            )
        return "\n".join(lines)

    with gr.Blocks(title="CityRisk") as demo:
        gr.Markdown(
            "# CityRisk\nCyber-risk digital twin of a synthetic Mumbai. "
            "**[Open the full dashboard](/)** for the city map, attack simulation, priorities "
            "and live replay. This page shows the top assets from the same API."
        )
        out = gr.Markdown()
        gr.Button("Show the ten assets that remove the most risk").click(top_risks, None, out)
    return demo


def zerogpu_startup() -> bool:
    """Send ZeroGPU's start-up report; returns whether it was sent (D-802).

    ZeroGPU marks a Space "No @spaces.GPU function detected during startup" unless the app reports
    at least one GPU function. Gradio's launch() normally sends the report; this app starts uvicorn
    itself, so it sends it here, before the port opens. CityRisk runs on CPU: the one declared
    function is never called, so no GPU quota is used. Outside ZeroGPU this does nothing.
    """
    try:
        import spaces  # before gradio, as the spaces package expects
    except ImportError:
        return False

    @spaces.GPU
    def _never_called() -> None:  # pragma: no cover - CityRisk needs no GPU
        return None

    startup = getattr(getattr(spaces, "zero", None), "startup", None)
    if startup is None:  # not a ZeroGPU Space
        return False
    startup()
    return True


def build_app(src: Path) -> Any:
    """The CityRisk API with the Gradio page at /gradio and the dashboard at /."""
    if zerogpu_startup():
        print("ZeroGPU start-up report sent (no GPU function is ever called)", flush=True)
    os.chdir(src)
    sys.path.insert(0, str(src))
    os.environ.setdefault("CITYRISK_WARM_ALL", "1")
    os.environ.setdefault("CITYRISK_COOKIE_SECURE", "1")  # HTTPS, inside an iframe
    os.environ.setdefault("CITYRISK_COOKIE_SAMESITE", "none")
    os.environ.pop("CITYRISK_WEB_DIR", None)  # mounted below, after /gradio
    # Spaces set GRADIO_SSR_MODE=true. In SSR mode mount_gradio_app starts a Node server whose port
    # search begins at 7860, so it takes the port before uvicorn binds ("address already in use").
    # The small Gradio page needs no server-side rendering.
    os.environ["GRADIO_SSR_MODE"] = "false"

    import gradio as gr
    from fastapi.staticfiles import StaticFiles

    from api.main import create_app

    dashboard = src / "deploy" / "dashboard-build"
    if not (dashboard / "index.html").is_file():
        raise SystemExit(f"no dashboard bundle at {dashboard}: run make dashboard-bundle")
    app = create_app()
    app = gr.mount_gradio_app(
        app, gradio_page(f"http://127.0.0.1:{PORT}"), path="/gradio", ssr_mode=False
    )
    app.mount("/", StaticFiles(directory=dashboard, html=True), name="web")
    return app


def main() -> None:
    import uvicorn

    src = source()
    subprocess.run([sys.executable, "-m", "engine.precompute"], cwd=src, check=True)
    app = build_app(src)
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=PORT,
        proxy_headers=True,
        forwarded_allow_ips="*",
        access_log=False,
        timeout_graceful_shutdown=3,
    )


if __name__ == "__main__":
    if sys.version_info < (3, 11) or os.environ.get("CITYRISK_FORCE_BOOTSTRAP") == "1":
        if os.environ.get(BOOTSTRAPPED) == "1":
            raise SystemExit(f"bootstrap ran but Python is still {sys.version.split()[0]}")
        bootstrap()
    main()
