#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
phase=${1:-main}
for base in rs hfc-rs hfc basefold-qa; do
    case "$base" in
        rs|hfc-rs) binary=experiments/.build/final-gold/release/gust ;;
        *) binary=experiments/.build/final-m127/release/gust ;;
    esac
    optimization=()
    if [[ "$base" != rs ]]; then optimization=(--rank-one); fi
    ids=()
    case "$phase" in
        main) for bits in 20 24 28; do ids+=("$base-n$bits-r2-S2"); done ;;
        fixed) for bits in 20 24 28; do ids+=("$base-n$bits-r2-S0"); done ;;
        appendix) ids+=("$base-n26-r2-S2" "$base-n28-r4-S2") ;;
        optimization)
            if [[ "$base" != basefold-qa ]]; then continue; fi
            ids+=("$base-n24-r2-S2" "$base-n28-r2-S2")
            optimization=(--reencode)
            ;;
        *) printf 'Unknown phase %s\n' "$phase" >&2; exit 2 ;;
    esac
    flock /tmp/gust-cpus-64-95.lock python3 experiments/scripts/run.py \
        --binary "$binary" --run-dir experiments/raw/final-gust \
        --configs experiments/configs/final.json --cpus 64-95 --samples 3 \
        --verify-reps 3 --wire-only --retry-failed --memory-gib 360 --timeout 1200 \
        "${optimization[@]}" --ids "${ids[@]}"
done
