#!/usr/bin/env bash
# Put the public chat page on the internet at your own domain, through a Cloudflare Tunnel.
# ANYONE can use it, without a login. It can't reach your saved chats or Kanboard.
# It REPLACES whatever yourdomain.com and www.yourdomain.com show now.
# Do api/setup.sh first. Run this as yourself, not with sudo. Running it again is safe.
#
# Usage: bash site/setup.sh yourdomain.com
set -euo pipefail
cd "$(dirname "$0")"

HOST=${1:-}
TUNNEL=chief-site
PORT=8791
HERE=$PWD

step() { printf '\n== %s\n' "$1"; }
stop() { printf '\nSTOPPED: %s\n' "$1" >&2; exit 1; }
trap 'printf "\nSTOPPED at line %s. Fix the error above, then run this again.\n" "$LINENO" >&2' ERR
is_ours() { curl -s -m 10 "$1" | grep 'content="fein-chat"' >/dev/null; }

[ "$EUID" -ne 0 ] || stop "run this without sudo: bash site/setup.sh yourdomain.com"
[[ $HOST =~ ^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z]{2,})+$ && $HOST != www.* ]] ||
  stop "give your domain in small letters, without www, such as: bash site/setup.sh yourdomain.com"
systemctl is-active -q ollama || stop "Ollama is not running. Start it with: sudo systemctl start ollama"
command -v cloudflared >/dev/null && [ -f ~/.cloudflared/cert.pem ] ||
  stop "set up the API first: bash api/setup.sh api.$HOST"

step "1 of 5: Make sure Ollama finds the graphics card"
# While the computer starts, a hard drive can be so busy that Ollama gives up looking for
# the card after 30 seconds and uses the processor instead. Reading the files first avoids that.
sudo mkdir -p /etc/systemd/system/ollama.service.d
sudo tee /etc/systemd/system/ollama.service.d/preload.conf >/dev/null <<'END'
[Service]
TimeoutStartSec=5min
ExecStartPre=-/bin/sh -c 'cat /usr/local/bin/ollama /usr/local/lib/ollama/llama-server /usr/local/lib/ollama/*.so /usr/local/lib/ollama/cuda_v12/* /usr/lib/x86_64-linux-gnu/libcuda.so.1 /usr/lib/x86_64-linux-gnu/libnvidia-*.so.1 >/dev/null 2>&1'
END
sudo systemctl daemon-reload
SINCE=$(date '+%Y-%m-%d %H:%M:%S')
sudo systemctl restart ollama
found() { sudo journalctl -u ollama --since "$SINCE" -o cat --no-pager | grep 'msg="inference compute"' || true; }
for _ in {1..45}; do [ -n "$(found)" ] && break; sleep 1; done
if found | grep -q 'library=CUDA'; then
  echo "Ollama is using the graphics card."
else
  echo "WARNING: Ollama did not find the graphics card, so answers will be slow."
fi

step "2 of 5: Start the chat page on this computer"
# It can read its own folder, but nothing else in your home folder,
# and it can only talk to this computer.
sudo tee /etc/systemd/system/chief-site.service >/dev/null <<END
[Unit]
Description=Public chat page for the local model
After=ollama.service

[Service]
User=$USER
ExecStart=/usr/bin/python3 -B "$HERE/site.py"
Restart=always
RestartSec=3
ProtectHome=tmpfs
BindReadOnlyPaths="$HERE"
ProtectSystem=strict
PrivateTmp=true
PrivateDevices=true
NoNewPrivileges=true
CapabilityBoundingSet=
IPAddressDeny=any
IPAddressAllow=localhost
MemoryMax=512M

[Install]
WantedBy=multi-user.target
END
sudo systemctl daemon-reload
sudo systemctl enable -q chief-site
sudo systemctl restart chief-site
for _ in {1..20}; do is_ours "http://127.0.0.1:$PORT/" && break; sleep 0.5; done
is_ours "http://127.0.0.1:$PORT/" || stop "the page did not start. See why with: journalctl -u chief-site -n 20"
echo "Running."

step "3 of 5: Create the tunnel"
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
sudo install -D -m 600 ~/.cloudflared/"$ID".json /etc/cloudflared/chief-site.json
sudo tee /etc/systemd/system/chief-site-tunnel.service >/dev/null <<END
[Unit]
Description=Cloudflare Tunnel to the public chat page
Wants=network-online.target
After=network-online.target chief-site.service

[Service]
DynamicUser=true
LoadCredential=tunnel.json:/etc/cloudflared/chief-site.json
ExecStart=$(command -v cloudflared) tunnel --no-autoupdate run --credentials-file %d/tunnel.json --url http://127.0.0.1:$PORT $ID
Restart=always
RestartSec=5
ProtectHome=true
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
END
sudo systemctl daemon-reload
sudo systemctl enable -q chief-site-tunnel
sudo systemctl restart chief-site-tunnel

step "4 of 5: Point $HOST and www.$HOST at it"
for name in "$HOST" "www.$HOST"; do
  cloudflared tunnel route dns --overwrite-dns "$ID" "$name" ||
    stop "Cloudflare did not replace the record for $name. At https://dash.cloudflare.com open DNS > Records, delete the A, AAAA and CNAME records for that name only, then run this again."
done

step "5 of 5: Test it from the internet (up to 2 minutes)"
for _ in {1..24}; do is_ours "https://$HOST/" && break; sleep 5; done
if is_ours "https://$HOST/"; then
  echo "DONE. https://$HOST is online, and anyone can use it."
else
  echo "Set up, but https://$HOST doesn't show the chat page from here yet."
  echo "The old address can be remembered for a while. Try it again in 10 minutes."
fi
echo "  Take it offline:  sudo systemctl disable --now chief-site-tunnel"
