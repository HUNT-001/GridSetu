"""Publish GridSetu as a live demo on a free Hugging Face Space (Docker SDK).

    pip install huggingface_hub
    HF_TOKEN=hf_xxx python deploy/push_space.py <hf-username>/gridsetu [--secrets] [--private]

Creates the Space if needed, uploads only what the Docker image needs (no node_modules, caches,
docs or tests), and with --secrets copies the copilot API keys from your environment or .env into
the Space's secrets. Hugging Face then builds the Dockerfile (about 10 minutes the first time) and
serves the dashboard at https://<hf-username>-gridsetu.hf.space.
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

INCLUDE = ["Dockerfile", ".dockerignore", "pyproject.toml", "requirements.txt", "config", "data", "src",
           "deploy/requirements.lock", "web"]
SKIP = shutil.ignore_patterns("node_modules", "dist", "dist-demo", "snapshot.gen.json", "__pycache__",
                              ".pytest_cache", "*.tsbuildinfo", ".env")
# Keys the copilot reads (see .env.example). Only these are ever sent to the Space.
SECRET_KEYS = ["ANTHROPIC_API_KEY", "GROQ_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY", "OPENAI_API_KEY",
               "GRIDSETU_LLM_API_KEY"]
VARIABLE_KEYS = ["GRIDSETU_COPILOT", "GRIDSETU_LLM_BASE_URL", "GRIDSETU_LLM_MODEL", "GRIDSETU_MODEL", "GRIDSETU_ANTHROPIC_BASE_URL"]

SPACE_README = """---
title: GridSetu Control Room
emoji: ⚡
colorFrom: green
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
short_description: Smart-grid simulator with feeder batteries and AI copilot
---

# GridSetu control room (live demo)

A simulated Indian city grid, from power plants and the day-ahead market down to single homes, used to test
GridSetu: a battery and controller on each neighbourhood feeder that keeps clinics, schools and a basic supply
to every home running through load-shedding.

The dashboard here runs on the real simulator: change the battery or feeder settings in the **Scenario lab**
to start a new run, or ask the **copilot** a what-if question. To keep the free demo responsive, at most three
scenarios can queue at once and each visitor gets 30 copilot messages an hour.

Built for the Schneider Electric Yuva Yodha hackathon (Challenge 03).
"""


def stage(dst: Path) -> None:
    for item in INCLUDE:
        src = ROOT / item
        if not src.exists():
            continue
        out = dst / item
        out.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            shutil.copytree(src, out, ignore=SKIP)
        else:
            shutil.copy2(src, out)
    (dst / "README.md").write_text(SPACE_README, encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("space", help="<hf-username>/<space-name>, for example hunt-001/gridsetu")
    ap.add_argument("--secrets", action="store_true", help="copy copilot API keys from the environment or .env")
    ap.add_argument("--private", action="store_true", help="create the Space as private")
    ap.add_argument("--dry-run", action="store_true", help="stage the files and list them, upload nothing")
    args = ap.parse_args()

    from gridsetu.envfile import load_env
    load_env([ROOT / ".env"])

    with tempfile.TemporaryDirectory() as tmp:
        dst = Path(tmp)
        stage(dst)
        files = sorted(p.relative_to(dst).as_posix() for p in dst.rglob("*") if p.is_file())
        size = sum((dst / f).stat().st_size for f in files) / 1e6
        print(f"Staged {len(files)} files ({size:.1f} MB) for {args.space}")
        if args.dry_run:
            print("\n".join(files))
            return

        try:
            from huggingface_hub import HfApi
        except ImportError:
            raise SystemExit("Install the Hugging Face client first: pip install huggingface_hub") from None
        token = os.environ.get("HF_TOKEN")
        if not token:
            raise SystemExit("Set HF_TOKEN to a Hugging Face token with write access "
                             "(huggingface.co/settings/tokens).")
        api = HfApi(token=token)
        api.create_repo(args.space, repo_type="space", space_sdk="docker", private=args.private, exist_ok=True)
        api.upload_folder(repo_id=args.space, repo_type="space", folder_path=str(dst),
                          commit_message="Deploy GridSetu",
                          delete_patterns=["src/**", "config/**", "web/**", "data/**", "deploy/**"])

        if args.secrets:
            for k in SECRET_KEYS:
                if os.environ.get(k):
                    api.add_space_secret(args.space, k, os.environ[k])
                    print(f"  secret  {k}")
            for k in VARIABLE_KEYS:
                if os.environ.get(k):
                    api.add_space_variable(args.space, k, os.environ[k])
                    print(f"  variable {k}={os.environ[k]}")

    owner, name = args.space.split("/", 1)
    host = f"{owner}-{name}".lower().replace("_", "-").replace(".", "-")
    print(f"\nUploaded. Build log: https://huggingface.co/spaces/{args.space}?logs=build")
    print(f"Live demo (after the build): https://{host}.hf.space")


if __name__ == "__main__":
    main()
