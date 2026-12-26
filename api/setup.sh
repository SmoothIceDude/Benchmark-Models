#!/usr/bin/env bash
# Put the API on the internet at your own web address, through a Cloudflare Tunnel.
# No router ports are opened. Only the API is reachable, and only with a token.
# Run it as yourself, not with sudo: it asks for your password when it needs it.
# Running it again is safe.
#
# Usage: bash api/setup.sh api.yourdomain.com
set -euo pipefail
cd "$(dirname "$0")"

HOST=${1:-}
TUNNEL=chief-api
PORT=8790
HERE=$PWD
TOKENS=$HOME/.config/chief-api
KEY=/usr/share/keyrings/cloudflare-public-v2.gpg

step() { printf '\n== %s\n' "$1"; }
stop() { printf '\nSTOPPED: %s\n' "$1" >&2; exit 1; }
trap 'printf "\nSTOPPED at line %s. Fix the error above, then run this again.\n" "$LINENO" >&2' ERR
code() { curl -s -m 10 -o /dev/null -w '%{http_code}' "$1" || true; }

[ "$EUID" -ne 0 ] || stop "run this without sudo: bash api/setup.sh api.yourdomain.com"
[[ $HOST =~ ^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.){2,}[a-z]{2,}$ ]] ||
  stop "give the address to use, in small letters, such as: bash api/setup.sh api.yourdomain.com"
systemctl is-active -q ollama || stop "Ollama is not running. Start it with: sudo systemctl start ollama"

step "1 of 5: Install Cloudflare's tunnel program"
if ! command -v cloudflared >/dev/null; then
  curl -fsSL https://pkg.cloudflare.com/cloudflare-public-v2.gpg | sudo tee "$KEY" >/dev/null
  echo "deb [signed-by=$KEY] https://pkg.cloudflare.com/cloudflared any main" |
    sudo tee /etc/apt/sources.list.d/cloudflared.list >/dev/null
  sudo apt-get update -q
  sudo apt-get install -y -q cloudflared
fi

step "2 of 5: Give the models a longer memory (16384 tokens instead of 4096)"
CONTEXT=/etc/systemd/system/ollama.service.d/api-context.conf
if [ ! -f "$CONTEXT" ]; then
  sudo mkdir -p "$(dirname "$CONTEXT")"
  printf '[Service]\nEnvironment="OLLAMA_CONTEXT_LENGTH=16384"\n' | sudo tee "$CONTEXT" >/dev/null
  sudo systemctl daemon-reload
  sudo systemctl restart ollama
fi

step "3 of 5: Start the API on this computer"
mkdir -p -m 700 "$TOKENS"
# It can read its own code and the token list, but nothing else in your home folder,
# and it can only talk to this computer.
sudo tee /etc/systemd/system/chief-api.service >/dev/null <<END
[Unit]
Description=Token-protected API for the local models
After=ollama.service

[Service]
User=$USER
ExecStart=/usr/bin/python3 -B "$HERE/api.py" serve
Restart=always
RestartSec=3
ProtectHome=tmpfs
BindReadOnlyPaths="$HERE" "$TOKENS"
ProtectSystem=strict
PrivateTmp=true
PrivateDevices=true
NoNewPrivileges=true
CapabilityBoundingSet=
IPAddressDeny=any
IPAddressAllow=localhost
MemoryMax=1G

[Install]
WantedBy=multi-user.target
END
sudo systemctl daemon-reload
sudo systemctl enable -q chief-api
sudo systemctl restart chief-api
for _ in {1..20}; do [ "$(code "http://127.0.0.1:$PORT/v1/models")" = 401 ] && break; sleep 0.5; done
[ "$(code "http://127.0.0.1:$PORT/v1/models")" = 401 ] ||
  stop "the API did not start. See why with: journalctl -u chief-api -n 20"
echo "Running, and it refuses requests without a token."

step "4 of 5: Connect $HOST"
if [ ! -f ~/.cloudflared/cert.pem ]; then
  echo "A browser page will open. Sign in to Cloudflare and choose your domain."
  cloudflared tunnel login
fi
find_id() {
  cloudflared tunnel list --name "$TUNNEL" -o json |
    python3 -c 'import json, sys; print(next((t["id"] for t in json.load(sys.stdin) or []), ""))'
}
ID=$(find_id)
if [ -z "$ID" ]; then
  cloudflared tunnel create "$TUNNEL"
  ID=$(find_id)
fi
[ -f ~/.cloudflared/"$ID".json ] ||
  stop "the tunnel $TUNNEL belongs to another computer. Delete it at Cloudflare, then run this again."
# This stops rather than replacing a DNS record you already have.
cloudflared tunnel route dns "$ID" "$HOST"
sudo install -D -m 600 ~/.cloudflared/"$ID".json /etc/cloudflared/chief-api.json
sudo tee /etc/systemd/system/chief-tunnel.service >/dev/null <<END
[Unit]
Description=Cloudflare Tunnel to the local model API
Wants=network-online.target
After=network-online.target chief-api.service

[Service]
DynamicUser=true
LoadCredential=tunnel.json:/etc/cloudflared/chief-api.json
ExecStart=$(command -v cloudflared) tunnel --no-autoupdate run --credentials-file %d/tunnel.json --url http://127.0.0.1:$PORT $ID
Restart=always
RestartSec=5
ProtectHome=true
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
END
sudo systemctl daemon-reload
sudo systemctl enable -q chief-tunnel
sudo systemctl restart chief-tunnel

step "5 of 5: Test it from the internet (up to 2 minutes)"
for _ in {1..24}; do [ "$(code "https://$HOST/v1/models")" = 401 ] && break; sleep 5; done
[ "$(code "https://$HOST/v1/models")" = 401 ] ||
  stop "https://$HOST does not answer yet. A new domain can take up to 48 hours. Run this again later."

cat <<END

DONE. https://$HOST is online, and it refuses requests without a token.
  Create a token:  python3 api/api.py token my-laptop
  Turn it off:     sudo systemctl disable --now chief-tunnel
END
