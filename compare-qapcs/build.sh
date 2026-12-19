#!/usr/bin/env bash
set -euo pipefail
shift_dir=$(cd "$(dirname "$0")/.." && pwd)
upstream=$(realpath "${1:-$shift_dir/../plonkish_basefold/plonkish}")
example="$upstream/plonkish_backend/examples/shift_qapcs_compare.rs"
if [[ -e $example ]]; then
    echo "Refusing to overwrite $example" >&2
    exit 1
fi
mkdir -p "$(dirname "$example")"
cp "$shift_dir/compare-qapcs/shift_qapcs_compare.rs" "$example"
trap 'rm -f "$example"' EXIT
cd "$upstream"
export SHIFT_BENCHMARK_INPUTS="$shift_dir/src/benchmark_inputs.rs"
cargo build --offline --release -p plonkish_backend --example shift_qapcs_compare
