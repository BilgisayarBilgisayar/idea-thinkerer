#!/usr/bin/env bash
# Type-check, compile and test the pages' TypeScript (S2 brief, step 72). Run in Ubuntu: bash build.sh
#   (no argument)  compile into static/ and run the page tests
#   --check        compile elsewhere, compare with static/ (line ends aside), run the page tests; changes nothing
#   --tsc          print the compiler's path
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"

# A Windows path as Ubuntu sees it: C:/x -> /mnt/c/x. Other paths stay.
linux_path() {
  local p="${1//\\//}"
  if [[ "$p" =~ ^([A-Za-z]):(/.*)$ ]]; then
    printf '/mnt/%s%s\n' "${BASH_REMATCH[1],,}" "${BASH_REMATCH[2]}"
  else
    printf '%s\n' "$p"
  fi
}

# The main checkout: the folder itself, or the one a worktree's .git file names.
main_checkout() {
  local root
  root="$(cd "$HERE/../.." && pwd)"
  if [[ -f "$root/.git" ]]; then
    local gitdir
    gitdir="$(sed -n 's/^gitdir: //p' "$root/.git" | tr -d '\r')"
    gitdir="$(linux_path "$gitdir")"
    [[ "$gitdir" == /* ]] || gitdir="$root/$gitdir"
    printf '%s\n' "${gitdir%/.git/worktrees/*}"
  else
    printf '%s\n' "$root"
  fi
}

find_tsc() {
  local at
  if [[ -n "${THINKERER_TSC:-}" ]]; then
    [[ -f "$THINKERER_TSC" ]] && { printf '%s\n' "$THINKERER_TSC"; return 0; }
    echo "build.sh: THINKERER_TSC names no file" >&2
    return 1
  fi
  for at in "$HERE" "$(main_checkout)/runner/web"; do
    if [[ -f "$at/node_modules/typescript/bin/tsc" ]]; then
      printf '%s\n' "$at/node_modules/typescript/bin/tsc"
      return 0
    fi
  done
  echo "build.sh: no TypeScript compiler. Looked in THINKERER_TSC, web/node_modules and runner/web/node_modules of the main checkout." >&2
  return 1
}

compile() {  # $1: the compiler, $2: an empty folder to make the new static/ in
  local tsc="$1" out="$2"
  local -a run=("$tsc")
  head -n 1 "$tsc" | grep -qa node && run=(node "$tsc")
  "${run[@]}" -p "$HERE/tsconfig.json" --outDir "$out/all"
  mkdir -p "$out/static"
  cp -r "$out/all/src/." "$out/static/"
  cp "$HERE"/src/styles/*.css "$out/static/"
}

same_text() { cmp -s <(tr -d '\r' < "$1") <(tr -d '\r' < "$2"); }

files_in() { (cd "$1" && find . -type f | LC_ALL=C sort); }

compare() {  # $1: what static/ should be
  local want="$1" name wrong=0
  if [[ ! -d "$HERE/static" ]]; then
    echo "build.sh: there is no static/" >&2
    return 1
  fi
  while IFS= read -r name; do
    if [[ ! -f "$HERE/static/$name" ]]; then
      echo "build.sh: static/${name#./} is missing" >&2
      wrong=1
    elif ! same_text "$want/$name" "$HERE/static/$name"; then
      echo "build.sh: static/${name#./} is not what compiles" >&2
      wrong=1
    fi
  done < <(files_in "$want")
  while IFS= read -r name; do
    if [[ ! -f "$want/$name" ]]; then
      echo "build.sh: static/${name#./} is no longer made" >&2
      wrong=1
    fi
  done < <(files_in "$HERE/static")
  return "$wrong"
}

replace() {  # $1: what static/ should be
  local want="$1" name
  mkdir -p "$HERE/static"
  while IFS= read -r name; do
    [[ -f "$want/$name" ]] || rm "$HERE/static/$name"
  done < <(files_in "$HERE/static")
  find "$HERE/static" -mindepth 1 -type d -empty -delete
  while IFS= read -r name; do
    mkdir -p "$(dirname "$HERE/static/$name")"
    [[ -f "$HERE/static/$name" ]] && same_text "$want/$name" "$HERE/static/$name" || cp "$want/$name" "$HERE/static/$name"
  done < <(files_in "$want")
}

mode="${1:-}"
case "$mode" in
  "" | --check | --tsc) ;;
  *) echo "build.sh: unknown argument $mode" >&2; exit 2 ;;
esac

tsc="$(find_tsc)"
if [[ "$mode" == --tsc ]]; then
  printf '%s\n' "$tsc"
  exit 0
fi

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
compile "$tsc" "$tmp"
if [[ "$mode" == --check ]]; then
  compare "$tmp/static"
else
  replace "$tmp/static"
fi
cd "$HERE"
node --test --test-reporter=tap tests/*.test.ts
