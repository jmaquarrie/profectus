#!/usr/bin/env bash
# Install or update Profectus on a Debian 12/13 Proxmox LXC. No Docker.
#
#   git clone <repo> /opt/profectus && sudo /opt/profectus/deploy/lxc/install.sh
#
# Re-run after `git pull` to update (dependencies, web build, migrations, restart).
set -euo pipefail

APP_DIR=/opt/profectus
ENV_FILE=/etc/profectus/profectus.env
REPO_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
[[ $EUID -eq 0 ]] || { echo "Run as root." >&2; exit 1; }
[[ "$REPO_DIR" == "$APP_DIR" ]] || { echo "Clone the repo to $APP_DIR first." >&2; exit 1; }

echo "==> System packages"
apt-get update
apt-get install -y curl ca-certificates gnupg git sudo lsb-release

echo "==> Node.js 22 (needed only to build the web app)"
if ! command -v node >/dev/null || [[ "$(node -p 'process.versions.node.split(".")[0]')" -lt 20 ]]; then
  curl -fsSL https://deb.nodesource.com/setup_22.x | bash -
  apt-get install -y nodejs
fi

echo "==> uv (Python 3.12 toolchain)"
if ! command -v uv >/dev/null; then
  curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=/usr/local/bin sh
fi

echo "==> Service user and directories"
id profectus >/dev/null 2>&1 || useradd --system --home-dir /var/lib/profectus --shell /usr/sbin/nologin profectus
install -d -o profectus -g profectus /var/lib/profectus
install -d -m 0750 -o root -g profectus /etc/profectus

echo "==> Environment file"
if [[ ! -f "$ENV_FILE" ]]; then
  DB_PASS="$(head -c 32 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 32)"
  SESSION_SECRET="$(head -c 64 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 64)"
  sed -e "s#profectus:CHANGE_ME@#profectus:${DB_PASS}@#" \
      -e "s#^PROFECTUS_SESSION_SECRET=.*#PROFECTUS_SESSION_SECRET=${SESSION_SECRET}#" \
      "$APP_DIR/deploy/lxc/profectus.env.example" > "$ENV_FILE"
  chown root:profectus "$ENV_FILE"; chmod 0640 "$ENV_FILE"
  echo "    Wrote $ENV_FILE. Set PROFECTUS_HERMES_API_KEY and FORWARDED_ALLOW_IPS in it."
  FIRST_INSTALL=1
else
  DB_PASS="$(sed -n 's#^PROFECTUS_DATABASE_URL=.*://profectus:\([^@]*\)@.*#\1#p' "$ENV_FILE")"
fi

echo "==> Postgres 16 + pgvector"
PROFECTUS_DB_PASSWORD="$DB_PASS" PROFECTUS_DATABASES="profectus" "$APP_DIR/scripts/setup-postgres.sh"

git config --system --add safe.directory "$APP_DIR"  # repo is owned by the service user

echo "==> Backend dependencies"
chown -R profectus:profectus "$APP_DIR"
sudo -u profectus -H bash -c "cd $APP_DIR/backend && UV_PYTHON_INSTALL_DIR=/var/lib/profectus/python uv sync --frozen --no-dev"

echo "==> Web build"
sudo -u profectus -H bash -c "cd $APP_DIR/web && npm ci --no-audit --no-fund && npm run build"

echo "==> Database migrations"
sudo -u profectus -H bash -c "set -a; . $ENV_FILE; set +a; cd $APP_DIR/backend && .venv/bin/alembic upgrade head"

echo "==> systemd"
install -m 0644 "$APP_DIR/deploy/lxc/profectus-api.service" /etc/systemd/system/profectus-api.service
for unit in profectus-prepare-classes profectus-morning-email; do
  install -m 0644 "$APP_DIR/deploy/lxc/$unit.service" "/etc/systemd/system/$unit.service"
  install -m 0644 "$APP_DIR/deploy/lxc/$unit.timer" "/etc/systemd/system/$unit.timer"
done
systemctl daemon-reload
systemctl enable profectus-api
systemctl restart profectus-api
systemctl enable --now profectus-prepare-classes.timer profectus-morning-email.timer
sleep 2
curl -fsS http://127.0.0.1:8000/health && echo

echo "==> Hermes agents (one per Profectus role)"
if id hermes >/dev/null 2>&1 && sudo -iu hermes bash -lc 'command -v hermes' >/dev/null 2>&1; then
  "$APP_DIR/deploy/lxc/hermes-agents.sh" || echo "    Couldn't set up the Hermes agents; see README, 'Hermes agents per role'."
else
  echo "    Hermes isn't installed yet. Install it (README, 'Route AI through Hermes'), then run:"
  echo "      $APP_DIR/deploy/lxc/hermes-agents.sh"
fi

# shellcheck disable=SC2016  # quotes below are literal text in the message
cat <<MSG

Profectus is running on port 8000.
${FIRST_INSTALL:+
Next steps (first install):
  1. Create your account:
       sudo -u profectus bash -c 'set -a; . $ENV_FILE; cd $APP_DIR/backend && .venv/bin/profectus create-user --email you@example.com --name "Your Name"'
  2. Route AI through Hermes: deploy/lxc/README.md, section "Route AI through Hermes"
     (then deploy/lxc/hermes-agents.sh creates one Hermes agent per role).
  3. Point Nginx Proxy Manager at http://<this-lxc-ip>:8000 (README, "Nginx Proxy Manager").
}
MSG
