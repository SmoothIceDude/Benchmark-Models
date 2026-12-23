#!/usr/bin/env bash
# Set up Portainer and a Gemma 4 container that uses the NVIDIA graphics card.
# Run it as yourself, not with sudo: it asks for your password when it needs it.
# Running it again is safe.
#
# Usage: bash containers/setup.sh
set -euo pipefail
cd "$(dirname "$0")"

MODEL=gemma4:12b
KEY=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
LIST=/etc/apt/sources.list.d/nvidia-container-toolkit.list

step() { printf '\n== %s\n' "$1"; }
stop() { printf '\nSTOPPED: %s\n' "$1" >&2; exit 1; }
trap 'printf "\nSTOPPED at line %s. Fix the error above, then run this again.\n" "$LINENO" >&2' ERR

[ "$EUID" -ne 0 ] || stop "run this without sudo: bash containers/setup.sh"
command -v nvidia-smi >/dev/null || stop "the NVIDIA driver is not installed."

step "1 of 5: Install Docker and Docker Compose"
sudo apt-get update -q
sudo apt-get install -y -q docker.io docker-compose-v2 curl gpg

step "2 of 5: Let containers use the graphics card"
if ! command -v nvidia-ctk >/dev/null; then
  # NVIDIA's own package source, from its install guide.
  curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | sudo gpg --dearmor --yes -o "$KEY"
  curl -fsSL https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list |
    sed "s#deb https://#deb [signed-by=$KEY] https://#" | sudo tee "$LIST" >/dev/null
  sudo apt-get update -q
  sudo apt-get install -y -q nvidia-container-toolkit
fi
if ! sudo docker info --format '{{json .Runtimes}}' | grep -q '"nvidia"'; then
  sudo nvidia-ctk runtime configure --runtime=docker
  sudo systemctl restart docker  # Kanboard stops for a few seconds, then comes back
fi

step "3 of 5: Start Portainer and the Gemma container (about 3.6 GB to download)"
sudo docker compose up -d --wait --wait-timeout 120

step "4 of 5: Download $MODEL into the container (about 8 GB)"
sudo docker exec gemma ollama pull "$MODEL"

step "5 of 5: Test it"
# Both copies of Ollama share one graphics card, so unload anything that is using it.
if command -v ollama >/dev/null; then
  ollama ps 2>/dev/null | awk 'NR > 1 { print $1 }' | xargs -r -n1 ollama stop || true
fi
sudo docker exec gemma nvidia-smi --query-gpu=name --format=csv,noheader
reply=$(curl -fsS -m 300 http://localhost:11435/api/chat -d '{"model":"'"$MODEL"'","stream":false,"think":false,"messages":[{"role":"user","content":"What is the capital of Peru? One word."}]}')
grep -q Lima <<<"$reply" || stop "Gemma did not answer correctly: $reply"
echo "Gemma answered: Lima"
sudo docker exec gemma ollama ps
# Portainer locks itself if no password is created within 5 minutes of starting,
# and the download above can take longer than that.
sudo docker restart portainer >/dev/null

cat <<'END'

DONE
  Portainer: https://localhost:9443  (create your password within 5 minutes)
             It asks for a setup token. To see it, run:
             sudo docker logs portainer 2>&1 | grep setup_token= | tail -1
  Gemma:     http://localhost:11435
END
