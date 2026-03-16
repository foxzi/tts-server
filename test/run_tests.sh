#!/usr/bin/env bash
#
# Test all available voices for Russian and English models.
# Usage: ./test/run_tests.sh [BASE_URL]
#
# Results are saved to test/results/<model>/<voice>.wav
# A summary report is written to test/results/report.txt

set -euo pipefail

BASE_URL="${1:-http://localhost:8000}"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
RESULTS_DIR="$SCRIPT_DIR/results"
REPORT="$RESULTS_DIR/report.txt"

# --- test texts ---
RU_TEXT="Съешьте ещё этих мягких французских булочек, да выпейте чаю."
EN_TEXT="Can you can a canned can into an un-canned can like a canner can can a canned can into an un-canned can?"

# --- voices ---
RU_MODEL="v5_ru"
RU_VOICES=(aidar baya kseniya xenia eugene)

EN_MODEL="v3_en"
EN_VOICES=($(seq -f "en_%.0f" 0 117) random)

# --- prepare ---
rm -rf "$RESULTS_DIR"
mkdir -p "$RESULTS_DIR/$RU_MODEL" "$RESULTS_DIR/$EN_MODEL"

passed=0
failed=0
total=0

echo "=== TTS Voice Test ===" | tee "$REPORT"
echo "URL: $BASE_URL" | tee -a "$REPORT"
echo "Date: $(date -Iseconds)" | tee -a "$REPORT"
echo "" | tee -a "$REPORT"

run_test() {
    local model="$1"
    local voice="$2"
    local text="$3"
    local outfile="$RESULTS_DIR/$model/${voice}.wav"

    total=$((total + 1))

    http_code=$(curl -s -o "$outfile" -w "%{http_code}" \
        -X POST "$BASE_URL/v1/audio/speech" \
        -H "Content-Type: application/json" \
        -d "{\"model\": \"$model\", \"input\": \"$text\", \"voice\": \"$voice\", \"response_format\": \"wav\", \"sample_rate\": 48000}" \
        --max-time 120)

    if [ "$http_code" = "200" ] && [ -s "$outfile" ]; then
        size=$(stat -c%s "$outfile" 2>/dev/null || stat -f%z "$outfile" 2>/dev/null)
        echo "OK   $model/$voice  ${size} bytes" | tee -a "$REPORT"
        passed=$((passed + 1))
    else
        echo "FAIL $model/$voice  HTTP $http_code" | tee -a "$REPORT"
        rm -f "$outfile"
        failed=$((failed + 1))
    fi
}

# --- Russian ---
echo "--- Russian ($RU_MODEL): ${#RU_VOICES[@]} voices ---" | tee -a "$REPORT"
for voice in "${RU_VOICES[@]}"; do
    run_test "$RU_MODEL" "$voice" "$RU_TEXT"
done

echo "" | tee -a "$REPORT"

# --- English ---
echo "--- English ($EN_MODEL): ${#EN_VOICES[@]} voices ---" | tee -a "$REPORT"
for voice in "${EN_VOICES[@]}"; do
    run_test "$EN_MODEL" "$voice" "$EN_TEXT"
done

# --- summary ---
echo "" | tee -a "$REPORT"
echo "=== Summary ===" | tee -a "$REPORT"
echo "Total: $total  Passed: $passed  Failed: $failed" | tee -a "$REPORT"

if [ "$failed" -eq 0 ]; then
    echo "ALL TESTS PASSED" | tee -a "$REPORT"
else
    echo "SOME TESTS FAILED" | tee -a "$REPORT"
    exit 1
fi
