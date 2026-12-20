#!/usr/bin/env bash
set -eo pipefail
if [ "$#" -gt 1 ]; then echo "usage: ./build.sh [OEM_BACKUP]" >&2; exit 2; fi
root="$(cd "$(dirname "$0")" && pwd)"
out="$root/build"
mkdir -p "$out" "$root/captures"
(
  # Keep relative backup paths relative to the caller.
  if [[ $# == 1 && "$1" != /* ]]; then set -- "$PWD/$1"; fi
  cd "$root"
  PATH="${LLVM_BIN:-/opt/homebrew/opt/llvm/bin}:$PATH" python3 -m tools.images "$out" "$@"
)
idf.py -C "$root/bridge" -B "$out" -DSDKCONFIG="$out/sdkconfig" build
