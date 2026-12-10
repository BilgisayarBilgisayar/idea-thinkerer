#!/bin/bash
# Part 6 of the sandbox plan (SPEC.md section 8): MATLAB for Linux inside Ubuntu, for build steps that run MATLAB code.
# Used once on 2026-12-10 for test 9, then taken out again (MATLAB, mpm and the packages this added):
# runs don't get MATLAB (FINDINGS.md section 9). Kept in case that changes. Run as root, outside any run:
#   wsl -d Ubuntu-24.04 -u root -e bash /mnt/c/Projects/_claude/phase0/ubuntu_matlab.sh
# Safe to run again: it installs what's missing. Base MATLAB only, the release Building_Acc uses
# (its CLAUDE.md: R2025b, no toolboxes). A toolbox is added later with
#   /usr/local/MATLAB/mpm install --release=R2025b --destination=/usr/local/MATLAB/R2025b --products=<Name>
# Nothing here signs in to MathWorks: the installer downloads without a login, and MATLAB stays
# unactivated until you activate it yourself.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
RELEASE=R2025b
DEST=/usr/local/MATLAB/${RELEASE}
MPM=/usr/local/MATLAB/mpm
DEPS="https://raw.githubusercontent.com/mathworks-ref-arch/container-images/main/matlab-deps/r2025b/ubuntu24.04/base-dependencies.txt"

echo "== apt: what MATLAB needs on Ubuntu 24.04 (MathWorks' own list for its containers)"
apt-get update -qq
mapfile -t pkgs < <(curl -fsSL "$DEPS" | grep -E '^[a-z0-9][a-z0-9.+-]*$')
echo "${#pkgs[@]} packages"
apt-get install -y -qq --no-install-recommends "${pkgs[@]}" >/dev/null

echo "== mpm, MathWorks' package manager"
mkdir -p /usr/local/MATLAB
if [ ! -x "$MPM" ]; then
  curl -fsSL -L https://www.mathworks.com/mpm/glnxa64/mpm -o "$MPM"
  chmod +x "$MPM"
fi

echo "== MATLAB ${RELEASE} into ${DEST} (several GB; takes a while)"
if [ ! -x "${DEST}/bin/matlab" ]; then
  "$MPM" install --release="$RELEASE" --destination="$DEST" --products=MATLAB
fi
ln -sf "${DEST}/bin/matlab" /usr/local/bin/matlab

echo "== done"
ls "${DEST}"
du -sh "${DEST}"
