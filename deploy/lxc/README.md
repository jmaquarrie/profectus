# Deploying Profectus on a Proxmox LXC (Debian, no Docker)

Profectus runs natively in one Debian 12/13 LXC:

```
Browser ─▶ Nginx Proxy Manager ─▶ LXC :8000  profectus-api (FastAPI + built web app)
                                     │
                                     ├─ Postgres 16 + pgvector (local)
                                     └─ Hermes gateway :8642 (127.0.0.1 only) ─▶ Claude
```

All AI goes through Hermes. The app never calls the Claude API itself.

## 1. Install the app

```bash
apt-get update && apt-get install -y git
git clone https://github.com/jmaquarrie/profectus.git /opt/profectus
/opt/profectus/deploy/lxc/install.sh
```

`install.sh` is idempotent: it installs Postgres 16 + pgvector (PGDG apt repo),
uv, Node 22 (only to build the web app), creates the `profectus` system user,
writes `/etc/profectus/profectus.env` with a random database password and
session secret, builds everything, runs migrations and starts
`profectus-api.service`.

Create your account:

```bash
sudo -u profectus bash -c 'set -a; . /etc/profectus/profectus.env; cd /opt/profectus/backend && .venv/bin/profectus create-user --email you@example.com --name "Your Name"'
```

To update later: `git -C /opt/profectus pull && /opt/profectus/deploy/lxc/install.sh`.

## 2. Route AI through Hermes

Every AI feature (kickoff chat, Tutor, Examiner marking, and later the nightly
agents) uses Hermes Agent connected to Claude. Live features call Hermes'
OpenAI-compatible API server **synchronously, the moment the learner needs
the answer**: nothing is queued or batched. Each request names the Claude
model for its tier (light/mid/strong, from `profectus.env`) and the Hermes
provider, so Hermes uses exactly that model.

Commands below follow the Hermes Agent docs at the time of writing
(github.com/NousResearch/hermes-agent, `website/docs/user-guide/features/api-server.md`).
Check them against your Hermes version.

**a. Install Hermes for a dedicated user** (same LXC, so it stays on loopback):

```bash
useradd --create-home --shell /bin/bash hermes
sudo -iu hermes
curl -fsSL https://hermes-agent.nousresearch.com/install.sh | bash
source ~/.bashrc
hermes setup          # choose Anthropic / Claude and enter your Anthropic credentials
hermes model          # confirm the provider slug for Claude (usually "anthropic")
```

**b. Enable the API server.** Add to `/home/hermes/.hermes/.env`:

```bash
API_SERVER_ENABLED=true
API_SERVER_KEY=<long random string, e.g. from: openssl rand -hex 32>
```

It listens on `127.0.0.1:8642` by default. Keep it there; nothing outside the
LXC needs it.

**c. Run Hermes as a service.** As root, adapt and install the template:

```bash
cp /opt/profectus/deploy/lxc/hermes-gateway.service.example /etc/systemd/system/hermes-gateway.service
# edit ExecStart if `sudo -iu hermes which hermes` shows a different path
systemctl daemon-reload && systemctl enable --now hermes-gateway
curl -s http://127.0.0.1:8642/health
```

**d. Point Profectus at Hermes.** In `/etc/profectus/profectus.env`:

```bash
PROFECTUS_HERMES_BASE_URL=http://127.0.0.1:8642/v1
PROFECTUS_HERMES_API_KEY=<the same API_SERVER_KEY>
PROFECTUS_HERMES_PROVIDER=anthropic      # the slug from `hermes model`
```

Then restart and run the end-to-end check, which sends one light-tier request
and validates the JSON reply:

```bash
systemctl restart profectus-api
sudo -u profectus bash -c 'set -a; . /etc/profectus/profectus.env; cd /opt/profectus/backend && .venv/bin/profectus llm-ping'
# OK: Hermes answered with valid JSON (model tier light = claude-haiku-5-5).
```

Every call (from the app or `llm-ping`) is logged to the `llm_calls` table
with tokens, latency, outcome and the agent that answered.

**e. Hermes agents per role.** Profectus has seven roles: Kickoff guide, Scout,
Architect, Author, Examiner, Tutor and Coach. Each sends its requests to its own
Hermes agent (Hermes used to call these profiles), so each role has its own
memory and tools. The Examiner never shares memory with the Author, and only
the Scout and the Author get web tools. As root:

```bash
/opt/profectus/deploy/lxc/hermes-agents.sh
```

`install.sh` runs this for you when Hermes is already installed. It:

- creates `profectus-guide`, `profectus-scout`, … `profectus-coach` with
  `hermes profile create`. Each one inherits your default agent's provider
  credentials and model, has no bundled skills, and has a `SOUL.md` describing
  its role;
- turns off the tools each role doesn't need (`agent.disabled_toolsets`),
  including memory, so every answer depends only on what Profectus sends;
- gives each agent its own `API_SERVER_KEY` and turns on the gateway's
  multi-agent routing (`gateway.multiplex_profiles`). One gateway on
  `127.0.0.1:8642` then serves the default agent at `/v1` and each named agent
  at `/p/<name>/v1`;
- writes every agent's key to `/etc/profectus/hermes-agents.json` (root:profectus
  0640). Your other Hermes agents are included if they already have an API key;
  add `--enable-existing` to give them one;
- restarts the gateway and runs `profectus llm-ping --all`, which sends one
  request to each role's agent.

It checks what your Hermes version supports rather than assuming one: agents
(`hermes profile`), the `--description` and `--no-skills` options, and whether the
gateway serves each agent at `/p/<name>/v1`. It reports anything missing. If your
Hermes can't serve named agents, update it (`sudo -iu hermes hermes update`) or
leave every role on the default agent: Profectus works either way.

It is safe to re-run: existing agents keep their settings and keys. Re-run it
after you create another agent in Hermes, so the new agent appears in Profectus.

Then open **Settings → AI agents** in Profectus to:

- see every registered agent and whether it answers;
- choose the agent for each role. A new choice applies to the next request;
  nothing needs restarting;
- choose each role's model: Profectus' tier model (light, mid or strong
  Claude, sent with every request) or the agent's own model.

Check what an agent can use with
`sudo -iu hermes hermes -p profectus-author tools --summary`.

Troubleshooting:
- `Connection refused`: the gateway isn't running or `API_SERVER_ENABLED` isn't set.
- `HTTP 401`: the two keys differ. For a named agent, re-run `hermes-agents.sh`:
  each agent has its own key, and Hermes rejects the default key on `/p/<name>/`.
- `No key for Hermes agent '…'`: that agent isn't in `hermes-agents.json`.
  Re-run `hermes-agents.sh`, or choose another agent in Settings.
- An agent shows "Not answering" in Settings: the gateway isn't serving it yet.
  Check `sudo -iu hermes hermes gateway status`, which lists the agents it serves.
- Wrong model used: Hermes honours a per-request model only when a provider is
  named. Profectus always sends one, so check `PROFECTUS_HERMES_PROVIDER`
  matches `hermes model`.
- `HTTP 429`: Hermes' `max_concurrent_runs` (default 10) was hit.

**Security.** The Hermes API server runs a full agent, with whatever tools that
Hermes profile has enabled (possibly including a terminal). Learner text is
sent to it. Keep it on `127.0.0.1` with a strong key, and use `hermes tools`
to disable tools the Profectus profile doesn't need (live features need none).

### Daily jobs (systemd timers)

`install.sh` installs and enables two timers, which run the `profectus` CLI as
the `profectus` user. They use the LXC's local time, so set its time zone
first (`timedatectl set-timezone Europe/London`).

| Timer | When | What |
| --- | --- | --- |
| `profectus-prepare-classes.timer` | 02:30 | Keeps the next 5 classes of each active course ready: the Author writes each class through Hermes, the Examiner sets its check, code validates both, the app promotes them. Stops at the first Hermes error and tries again the next night. |
| `profectus-morning-email.timer` | 06:45 | The morning email (see below). Sent at most once a day. |

A class that isn't ready yet can also be prepared from its page ("Prepare this
class now"). Run either job by hand to check it:

```bash
sudo -u profectus bash -c 'set -a; . /etc/profectus/profectus.env; cd /opt/profectus/backend && .venv/bin/profectus prepare-classes --window 1'
sudo -u profectus bash -c 'set -a; . /etc/profectus/profectus.env; cd /opt/profectus/backend && .venv/bin/profectus send-morning-email --dry-run'
systemctl list-timers 'profectus-*'
journalctl -u profectus-prepare-classes -n 50
```

**Morning email.** Add your SMTP details to `/etc/profectus/profectus.env`
(see the `PROFECTUS_SMTP_*` lines in `profectus.env.example`; for Gmail, use an
app password with `smtp.gmail.com`, port 587). It goes to the address of your
Profectus account. Without `PROFECTUS_SMTP_HOST` nothing is sent and
`--dry-run` shows what would be. The figures in it are computed by Profectus;
the Coach (light tier, via Hermes) adds a short note, and the email still goes
if Hermes is down.

### Scheduled agent pipelines (Phase 5)

The nightly agents (Scout, Author, Auditor, Coach, ...) are Hermes scheduled
tasks. They talk to Profectus only through the agent API, one token per agent:

```bash
sudo -u profectus bash -c 'set -a; . /etc/profectus/profectus.env; cd /opt/profectus/backend && .venv/bin/profectus create-agent-token --agent scout'
```

Give each agent its token (for example in the Hermes user's `.env`), and have it
call `http://127.0.0.1:8000/agent/...` with `Authorization: Bearer <token>`.
`GET /agent/whoami` confirms a token and lists its scopes. List or revoke tokens
with `profectus list-agent-tokens` and `profectus revoke-agent-token <id>`.

## 3. Nginx Proxy Manager

NPM runs outside this LXC. Add a Proxy Host:

- Forward to `http://<lxc-ip>:8000`; enable Websockets support (needed later for the live tutor).
- SSL tab: request a Let's Encrypt certificate, force SSL.
- Advanced tab: keep the agent API off the internet (agents run on the LXC itself):

  ```nginx
  location /agent/ { deny all; }
  proxy_read_timeout 1800s;
  proxy_send_timeout 1800s;
  ```

  The timeouts matter: curriculum discovery, milestone planning and preparing a
  class wait for Hermes to research and write, which can take several minutes
  (preparing a class makes two to four Hermes calls). NPM's default of 60
  seconds would cut the request off while the app is still working.

Then in `/etc/profectus/profectus.env` set `FORWARDED_ALLOW_IPS=<npm-ip>` and
keep `PROFECTUS_SESSION_HTTPS_ONLY=true`, and restart `profectus-api`.

## Files

| File | Purpose |
| --- | --- |
| `install.sh` | Install/update on Debian (idempotent) |
| `hermes-agents.sh` | Create one Hermes agent per role and register agent keys (idempotent) |
| `profectus.env.example` | All settings, copied to `/etc/profectus/profectus.env` |
| `profectus-api.service` | API + web app (runs migrations on start) |
| `profectus-prepare-classes.{service,timer}` | Nightly class preparation |
| `profectus-morning-email.{service,timer}` | Daily morning email |
| `profectus-worker.service.example` | Background worker (not used yet) |
| `hermes-gateway.service.example` | Hermes gateway as a service |
