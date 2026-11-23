# Deploying the live demo

The live demo is one Docker container: the simulator API plus the built dashboard. It needs a Docker
host with at least 1 GB of RAM. **Hugging Face Docker Spaces now require a PRO plan** ($9/month); Azure for
Students (free credit with a university email, no card) or Google Cloud Run (free tier, card on file) run the
same image, see *Other Docker hosts* below.
Vercel and Netlify can host only the website (they cannot run the simulator), so they are optional and
point at the Space.

```mermaid
flowchart LR
    U[Visitor] -->|https://user-gridsetu.hf.space| S
    U -.->|optional: your-site.vercel.app / netlify.app| V[Vercel or Netlify<br/>dashboard only]
    V -.->|VITE_API_BASE| S
    subgraph S[Hugging Face Space - Docker]
      D[Dashboard<br/>web/dist] --- A[FastAPI + simulator<br/>reference runs precomputed]
    end
    A -->|optional| L[Groq / Gemini / Claude API]
```

## A. Hugging Face Space (needs Hugging Face PRO)

1. Create a free account at huggingface.co, then a token with **write** access at
   huggingface.co/settings/tokens.
2. From the project folder:
   ```bash
   pip install huggingface_hub
   export HF_TOKEN=hf_xxxxxxxx                      # Windows PowerShell: $env:HF_TOKEN="hf_xxxxxxxx"
   python deploy/push_space.py <hf-username>/gridsetu --secrets
   ```
   This creates the Space, uploads only what the image needs (under 1 MB), and with `--secrets` copies
   any copilot keys from your `.env` (`GROQ_API_KEY`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, ...) into the
   Space's secrets. Without a key the copilot runs in its offline mode.
3. Hugging Face builds the Dockerfile. The first build takes about 10 minutes, because it precomputes
   the reference simulation so the demo opens instantly. Follow it at
   `https://huggingface.co/spaces/<hf-username>/gridsetu?logs=build`.
4. Open **`https://<hf-username>-gridsetu.hf.space`**. Share that link (full screen, no Hugging Face frame).

To update, run the same command again. Only changed files are uploaded, and the slow precompute step
is rebuilt only when `src/`, `config/` or `data/` change.

**Before a judging session:** free Spaces sleep after 48 hours without visitors. Open the link a couple
of minutes early; a sleeping Space wakes on the first visit.

## B. Dashboard on Vercel or Netlify (optional)

Use this if you want a `vercel.app` / `netlify.app` address. The simulator still runs on the Space from step A.

**Vercel:** *Add New Project* → import the GitHub repo → **Root Directory: `web`** → add the environment
variable `VITE_API_BASE = https://<hf-username>-gridsetu.hf.space` → *Deploy*. `web/vercel.json` sets the
build and page routing.

**Netlify:** *Add new site* → import the repo (`netlify.toml` sets the folder, build and routing) → *Site
configuration → Environment variables*: `VITE_API_BASE = https://<hf-username>-gridsetu.hf.space` →
*Deploy*.

`VITE_API_BASE` is read at build time, so redeploy after changing it. No trailing slash needed.

## C. Automatic deploys from GitHub (optional)

`.github/workflows/deploy-space.yml` runs the tests and the web build on every push to `main`, then
publishes to the Space. In the GitHub repo: *Settings → Secrets and variables → Actions*:

| Kind | Name | Value |
|---|---|---|
| Secret | `HF_TOKEN` | Hugging Face write token |
| Variable | `HF_SPACE` | `<hf-username>/gridsetu` |
| Secret (optional) | `GROQ_API_KEY`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `OPENROUTER_API_KEY` | copilot keys |

Vercel and Netlify redeploy on push by themselves once the repo is connected.

## Settings

The Dockerfile sets public-demo limits. Override them in the Space's *Settings → Variables*:

| Variable | Docker default | Meaning |
|---|---|---|
| `GRIDSETU_MAX_QUEUE` | `3` | Scenario-lab and copilot runs that may wait or run at once; more get "busy, try again" (HTTP 429). `0` = no limit |
| `GRIDSETU_CHAT_PER_HOUR` | `30` | Copilot messages per visitor per hour. `0` = no limit |
| `GRIDSETU_TRUST_PROXY` | `1` | Identify visitors by `X-Forwarded-For` (correct behind the Hugging Face proxy) |
| `GRIDSETU_SEEDS` | `3` | Seeds for the reference run (changing it recomputes at startup) |
| `GRIDSETU_COPILOT` | `auto` | `claude`, `openai`, `ollama`, `offline` or `auto` (first one with a key) |
| `PORT` | `7860` | Listening port; Render, Railway and Fly set it themselves |

A local install has no limits; these only apply where the variables are set.

## Other Docker hosts

The same image runs anywhere Docker does:

```bash
docker build -t gridsetu .
docker run -p 7860:7860 --env-file .env gridsetu     # http://localhost:7860
```

On Render, Railway or Fly.io choose a plan with at least 1 GB of RAM: the server peaks at about 450 MB
while running a scenario, too close to the 512 MB free tiers.

## Static snapshot (no server)

For a link that never sleeps, but without the scenario lab or copilot, build the dashboard with the
reference data baked in: start `gridsetu serve`, then in `web/` run `npm run build:demo`, and drag
`web/dist-demo/` onto [app.netlify.com/drop](https://app.netlify.com/drop) or run `vercel deploy web/dist-demo`.
