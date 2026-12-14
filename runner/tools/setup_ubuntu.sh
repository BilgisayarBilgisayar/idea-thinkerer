#!/bin/bash
# Part 1 of the sandbox plan (SPEC.md section 8): the tools build steps use inside Ubuntu. Run as root, outside any run:
#   wsl -d Ubuntu-24.04 -u root -e bash /mnt/c/Projects/_claude/runner/tools/setup_ubuntu.sh
# Safe to run again: it installs what's missing and upgrades Node to the newest LTS.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive

echo "== apt: pip, venv, C/C++ build tools, unzip"
apt-get update -qq
apt-get install -y -qq python3-pip python3-venv python3-dev build-essential unzip xz-utils >/dev/null

echo "== Node.js: newest LTS from nodejs.org, checked against its SHASUMS256.txt"
read -r VER < <(python3 - <<'EOF'
import json, urllib.request
rows = json.load(urllib.request.urlopen("https://nodejs.org/dist/index.json", timeout=30))
print(next(r["version"] for r in rows if r.get("lts")))
EOF
)
NAME="node-${VER}-linux-x64"
DEST="/usr/local/lib/nodejs/${NAME}"
if [ ! -x "${DEST}/bin/node" ]; then
  tmp=$(mktemp -d)
  curl -fsSL "https://nodejs.org/dist/${VER}/${NAME}.tar.xz" -o "${tmp}/${NAME}.tar.xz"
  curl -fsSL "https://nodejs.org/dist/${VER}/SHASUMS256.txt" -o "${tmp}/SHASUMS256.txt"
  (cd "${tmp}" && grep " ${NAME}.tar.xz\$" SHASUMS256.txt | sha256sum -c -)
  mkdir -p /usr/local/lib/nodejs
  tar -xJf "${tmp}/${NAME}.tar.xz" -C /usr/local/lib/nodejs
  rm -rf "${tmp}"
fi
for b in node npm npx corepack; do
  ln -sf "${DEST}/bin/${b}" "/usr/local/bin/${b}"
done

echo "== versions"
python3 --version
python3 -m pip --version | cut -d' ' -f1-2
python3 -m venv --help >/dev/null && echo "venv ok"
gcc --version | head -1
node --version
npm --version
