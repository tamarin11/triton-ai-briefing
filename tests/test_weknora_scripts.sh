#!/bin/sh
# Smoke tests for scripts/weknora-health.sh.
#
# Docker is never started. Instead a stub `docker` and `curl` are placed first
# on PATH, and each test makes one dependency fail to check that the health
# script reports DOWN and exits 1, plus one all-healthy case that exits 0.
#
# Run from anywhere:  sh tests/test_weknora_scripts.sh
set -u

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
REPO_ROOT=$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)
HEALTH="$REPO_ROOT/scripts/weknora-health.sh"

[ -f "$HEALTH" ] || { echo "missing $HEALTH" >&2; exit 1; }

pass_count=0
fail_count=0
RC=0
OUT=

ok() {
    pass_count=$((pass_count + 1))
    printf 'ok %d - %s\n' "$pass_count" "$1"
}

not_ok() {
    fail_count=$((fail_count + 1))
    printf 'not ok %d - %s\n' "$fail_count" "$1"
}

STUBDIR=$(mktemp -d "${TMPDIR:-/tmp}/weknora-test.XXXXXX") || exit 1
trap 'rm -rf "$STUBDIR"' EXIT HUP INT TERM

# --- stubs ------------------------------------------------------------------
# docker stub: behaviour is chosen per test through STUB_* environment vars.
cat > "$STUBDIR/docker" <<'STUB'
#!/bin/sh
case "${1:-}" in
info)
    if [ "${STUB_INFO_FAIL:-0}" = 1 ]; then
        echo "stub docker: cannot connect to the daemon" >&2
        exit 1
    fi
    exit 0
    ;;
compose)
    case "${2:-}" in
    port)
        [ "${STUB_PORT_FAIL:-0}" = 1 ] && exit 1
        echo "127.0.0.1:18080"
        ;;
    ps)
        svc=${4:-}
        [ "${STUB_PS_FAIL:-}" = "$svc" ] && exit 1
        # A stopped service yields no id but a zero exit status, like compose.
        [ "${STUB_PS_EMPTY:-}" = "$svc" ] && exit 0
        echo "cid-$svc"
        ;;
    *) exit 1 ;;
    esac
    ;;
inspect)
    last=
    for a in "$@"; do last=$a; done
    # Real docker fails when given an empty container id.
    [ -z "$last" ] && exit 1
    [ "${STUB_INSPECT_FAIL:-0}" = 1 ] && exit 1
    echo "${STUB_HEALTH:-healthy}"
    ;;
*) exit 1 ;;
esac
STUB

# curl stub: STUB_CURL_FAIL=1 simulates an unreachable URL (exit 7).
cat > "$STUBDIR/curl" <<'STUB'
#!/bin/sh
if [ "${STUB_CURL_FAIL:-0}" = 1 ]; then
    echo "stub curl: (7) Failed to connect" >&2
    exit 7
fi
exit 0
STUB

chmod +x "$STUBDIR/docker" "$STUBDIR/curl"

# run_health VAR=value ... : run the health script with the stubs on PATH.
run_health() {
    OUT=$(env "$@" PATH="$STUBDIR:$PATH" sh "$HEALTH" 2>&1)
    RC=$?
}

expect_rc() {
    desc=$1
    want=$2
    if [ "$RC" -eq "$want" ]; then
        ok "$desc (exit $RC)"
    else
        not_ok "$desc (exit $RC, want $want; output: $OUT)"
    fi
}

expect_output() {
    desc=$1
    needle=$2
    case $OUT in
    *"$needle"*) ok "$desc" ;;
    *) not_ok "$desc (missing '$needle'; output: $OUT)" ;;
    esac
}

# --- tests ------------------------------------------------------------------
run_health STUB_INFO_FAIL=1
expect_rc "docker daemon unavailable exits 1" 1
expect_output "docker daemon unavailable reports DOWN (Docker daemon)" "DOWN (Docker daemon)"

run_health STUB_PORT_FAIL=1
expect_rc "frontend port lookup fails exits 1" 1
expect_output "frontend port lookup fails reports DOWN (frontend)" "DOWN (frontend)"

run_health STUB_PS_EMPTY=app
expect_rc "app container not running exits 1" 1
expect_output "app container not running reports DOWN (app)" "DOWN (app)"

run_health STUB_HEALTH=unhealthy
expect_rc "app health status unhealthy exits 1" 1
expect_output "unhealthy app reports DOWN (app)" "DOWN (app)"

run_health STUB_HEALTH=starting
expect_rc "app health status starting exits 1" 1
expect_output "starting app reports DOWN (app)" "DOWN (app)"

run_health STUB_INSPECT_FAIL=1
expect_rc "docker inspect fails exits 1" 1
expect_output "docker inspect failure reports DOWN (app)" "DOWN (app)"

# The main scope of this task: the UI URL is unreachable.
run_health STUB_CURL_FAIL=1
expect_rc "unreachable UI URL exits 1" 1
expect_output "unreachable UI URL reports DOWN (UI)" "DOWN (UI)"

# Control case: everything healthy, including the URL, must exit 0.
run_health
expect_rc "all healthy exits 0" 0
expect_output "all healthy prints OK with endpoint" "OK http://127.0.0.1:18080/"

# --- summary ----------------------------------------------------------------
printf '\n%d passed, %d failed\n' "$pass_count" "$fail_count"
[ "$fail_count" -eq 0 ]
