#!/usr/bin/env bash
#
# Simple concurrency benchmark for TTS server.
# Usage: ./test/bench.sh [CONCURRENCY] [TOTAL_REQUESTS] [BASE_URL]
#
# Requires: curl, GNU parallel (or xargs -P)

set -euo pipefail

CONCURRENCY="${1:-1}"
TOTAL="${2:-10}"
BASE_URL="${3:-http://localhost:8000}"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
RESULTS_DIR="$SCRIPT_DIR/results/bench"

rm -rf "$RESULTS_DIR"
mkdir -p "$RESULTS_DIR"

TEXT="Съешьте ещё этих мягких французских булочек, да выпейте чаю."
BODY="{\"model\":\"v5_ru\",\"input\":\"$TEXT\",\"voice\":\"xenia\",\"response_format\":\"wav\",\"sample_rate\":48000}"

echo "=== TTS Concurrency Benchmark ==="
echo "URL:         $BASE_URL"
echo "Concurrency: $CONCURRENCY"
echo "Total:       $TOTAL requests"
echo ""

single_request() {
    local i="$1"
    local t_start t_end duration http_code
    t_start=$(date +%s%N)
    http_code=$(curl -s -o "$RESULTS_DIR/req_${i}.wav" -w "%{http_code}" \
        -X POST "$BASE_URL/v1/audio/speech" \
        -H "Content-Type: application/json" \
        -d "$BODY" \
        --max-time 120)
    t_end=$(date +%s%N)
    duration=$(( (t_end - t_start) / 1000000 ))
    echo "${i} ${http_code} ${duration}"
}

export -f single_request
export RESULTS_DIR BASE_URL BODY

echo "i status_code latency_ms" > "$RESULTS_DIR/raw.txt"

seq 1 "$TOTAL" | xargs -P "$CONCURRENCY" -I{} bash -c 'single_request {}' >> "$RESULTS_DIR/raw.txt"

# Parse results
ok=0
fail=0
total_ms=0
min_ms=999999
max_ms=0

while read -r i code ms; do
    [ "$i" = "i" ] && continue
    if [ "$code" = "200" ]; then
        ok=$((ok + 1))
    else
        fail=$((fail + 1))
    fi
    total_ms=$((total_ms + ms))
    [ "$ms" -lt "$min_ms" ] && min_ms=$ms
    [ "$ms" -gt "$max_ms" ] && max_ms=$ms
done < "$RESULTS_DIR/raw.txt"

count=$((ok + fail))
avg_ms=$((total_ms / count))

echo ""
echo "=== Results ==="
echo "OK:      $ok / $count"
echo "Failed:  $fail"
echo "Latency: min=${min_ms}ms  avg=${avg_ms}ms  max=${max_ms}ms"
echo "Total time for all requests: ${total_ms}ms (with concurrency=$CONCURRENCY)"

# Estimate throughput
if [ "$total_ms" -gt 0 ] && [ "$max_ms" -gt 0 ]; then
    # wall-clock ~ max latency when requests overlap
    echo ""
    echo "Approx wall-clock: ~${max_ms}ms for $CONCURRENCY concurrent requests"
fi
