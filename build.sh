#!/usr/bin/env bash
set -eo pipefail
if [ "$#" -gt 1 ]; then echo "usage: ./build.sh [OEM_BACKUP]" >&2; exit 2; fi
root="$(cd "$(dirname "$0")" && pwd)"
out="$root/build"
mkdir -p "$out" "$root/captures"
PATH="${LLVM_BIN:-/opt/homebrew/opt/llvm/bin}:$PATH" python3 "$root/images.py" "$out" "$@"
idf.py -C "$root/bridge" -B "$out" -DSDKCONFIG="$out/sdkconfig" build
