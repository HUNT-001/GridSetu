"""Generate the three bench keys: writes them to the git-ignored .env and prints the lines for the
firmware's secrets.h. Run once per bench; never commit either file.

    python -m gridsetu.bench.keys
"""
from __future__ import annotations

import secrets

from ..envfile import ROOT
from .config import ENV_KEYS


def main() -> None:
    env = ROOT / ".env"
    existing = env.read_text() if env.exists() else ""
    vals = {k: secrets.token_hex(32) for k in ENV_KEYS}
    lines = [f"{ENV_KEYS[k]}={v}" for k, v in vals.items() if ENV_KEYS[k] not in existing]
    if lines:
        with env.open("a") as f:
            f.write("\n# GridSetu bench keys (do not commit)\n" + "\n".join(lines) + "\n")
        print(f"added {len(lines)} keys to {env}")
    else:
        print(".env already has the bench keys; delete them there to make new ones")
        return
    print("\nPaste into hardware/firmware/gridsetu_edge/secrets.h:")
    print(f'#define KEY_EDGE_CTL_HEX "{vals["ctl"]}"')
    print(f'#define KEY_HARNESS_HEX  "{vals["harness"]}"')


if __name__ == "__main__":
    main()
