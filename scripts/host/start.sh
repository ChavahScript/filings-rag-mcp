#!/bin/bash
# Steps 1 to 4 of a GPU session on the host, PLAN M5 and M8 (SPEC 16, "Session scripts"):
# the host check, the clocks, the server, then the runs. The session starts it from
# ~/work/filings-rag-mcp on the host, detached:
#
#   setsid nohup bash scripts/host/start.sh <stop-at> <setting>/<run> ... \
#       > data/runs/start.log 2>&1 < /dev/null &
#
# <stop-at> is the stop line, YYYY-MM-DDTHH:MM:SSZ in UTC, as `hostrun --stop-at` takes it.
# Each run is a setting of hostrun (single, shared or dev), a slash, and a run of
# config/eval.toml, or the <run>-repeat of one (SPEC 13, 23.1). The script stops at the
# first step that fails, with its status: 10 or 11, the host check; 12, the clocks; 13 to
# 15, the server; 16, a run. It exits 2, before any step, when its arguments are not as
# above, and 0 when no run is left, with the server up for stop.sh. Bash 3.2 runs it for
# the tests (T16.4), so it uses nothing of bash 4 or later.

export PATH="$HOME/.local/bin:$PATH"
cd "$HOME/work/filings-rag-mcp" || exit

# The server's command, [vllm].serve of config/eval.toml with each ~ as the home (T16.4).
SERVE=(
    "$HOME/work/llm-envs/vllm-0.35.0/bin/vllm" serve "$HOME/work/models/nemotron-nano-9b-v2-fp8"
    --served-model-name nemotron-fp8 --dtype bfloat16
    --max-model-len 32768 --max-num-seqs 8 --max-num-batched-tokens 2048
    --gpu-memory-utilization 0.90 --mamba-ssm-cache-dtype float32
    --disable-prefix-caching --generation-config vllm --seed 0
    --host 127.0.0.1 --port 8000
)
MODEL_DIR="$HOME/work/models/nemotron-nano-9b-v2-fp8"
PINS="$HOME/work/filings-rag-mcp/pins/nemotron-nano-9b-v2-fp8.sha256"
LOCK=/tmp/gpu-timing.lock
UTC_FORM='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$'
RUN_NAME='^[A-Za-z0-9][A-Za-z0-9_-]*$'
CONCURRENCY='Maximum concurrency for 32,768 tokens per request: ([0-9]+\.[0-9]+)x'

say() { # a line of the log, after the UTC time
    printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"
}

now() { # the time now, in seconds
    date -u +%s
}

usage() { # usage <reason>: before any step, the reason and the usage, then status 2
    echo "start.sh: $1" >&2
    echo "usage: bash scripts/host/start.sh <stop-at> <setting>/<run> ..." >&2
    exit 2
}

finish() { # finish <status> <line>: the line, then the script's exit with that status
    say "$2"
    say "start.sh exits $1"
    exit "$1"
}

hostrun() { # this repository's code, as SPEC 16 runs it on the host
    uv run --no-project --python 3.13 python -m filings.hostrun "$@"
}

group_up() { # group_up <id>: whether a process of that process group is still up
    kill -0 -- "-$1" 2>/dev/null
}

stop_server() { # stop_server <pid>: TERM to the server's process group, then KILL if needed
    local id=$1 checks=0
    kill -TERM -- "-$id"
    say "kill -TERM -- -$id: exit status $?"
    while group_up "$id" && [ "$checks" -lt 90 ]; do # up to 90 seconds, a check a second
        sleep 1
        checks=$((checks + 1))
    done
    if group_up "$id"; then
        kill -KILL -- "-$id"
        say "still up after $checks checks; kill -KILL -- -$id: exit status $?"
        checks=0
        while group_up "$id" && [ "$checks" -lt 30 ]; do # up to 30 seconds more
            sleep 1
            checks=$((checks + 1))
        done
    fi
    if group_up "$id"; then
        say "the server's process group $id is still up"
    else
        say "the server's process group $id has ended"
    fi
}

give_up() { # give_up <status> <reason>, in step 3: the server stopped, then the exit
    say "step 3 fails: $2"
    stop_server "$pid"
    finish "$1" "stop.sh still runs after this script"
}

# --- The arguments, checked before any step ------------------------------------------------

[ $# -ge 2 ] || usage "the stop line and at least one run are needed"
stop_at=$1
shift
[[ $stop_at =~ $UTC_FORM ]] || usage "the stop line '$stop_at' is not YYYY-MM-DDTHH:MM:SSZ"
stop=$(date -u -d "$stop_at" +%s) || usage "date cannot read the stop line '$stop_at'"
for item in "$@"; do
    setting=${item%%/*}
    run=${item#*/}
    [[ $item == */* ]] || usage "'$item' is not <setting>/<run>"
    case $setting in
        single | shared | dev) ;;
        *) usage "'$item': the setting is not single, shared or dev" ;;
    esac
    [[ $run =~ $RUN_NAME ]] || usage "'$item': '$run' is not the name of a run"
    if ! grep -q -E '^\[runs\.'"${run%-repeat}"'\]([[:space:]]|$)' config/eval.toml; then
        usage "'$item': '$run' is not a run of config/eval.toml, nor the -repeat of one"
    fi
done
say "start.sh: the stop line $stop_at; the runs $*"

# --- Step 1, the host check ----------------------------------------------------------------

say "step 1 starts: the host check"
if [ -f config/freeze.json ]; then
    hostrun --verify-host
    status=$?
    say "hostrun --verify-host: exit status $status"
    [ "$status" -eq 0 ] || finish 11 "step 1 fails: the host does not match config/freeze.json"
else
    sums=$(cd "$MODEL_DIR" && sha256sum -c "$PINS")
    status=$?
    [ -z "$sums" ] || printf '%s\n' "$sums"
    ok=$(printf '%s\n' "$sums" | grep -c ': OK$')
    say "sha256sum -c of the pins file, in the model folder: exit status $status," \
        "$ok lines that end ': OK'"
    if [ "$status" -ne 0 ] || [ "$ok" -ne 16 ]; then
        finish 10 "step 1 fails: sha256sum must exit 0 with 16 lines that end ': OK'"
    fi
    hostrun --record-host
    status=$?
    say "hostrun --record-host: exit status $status"
    [ "$status" -eq 0 ] || finish 11 "step 1 fails: hostrun --record-host"
fi
say "step 1 ends"

# --- Step 2, the clocks before the server --------------------------------------------------

say "step 2 starts: the clocks"
hostrun --clocks data/runs/clocks-before.csv
status=$?
say "hostrun --clocks data/runs/clocks-before.csv: exit status $status"
[ "$status" -eq 0 ] || finish 12 "step 2 fails (3 is an application-clock setting)"
say "step 2 ends"

# --- Step 3, the server --------------------------------------------------------------------

say "step 3 starts: the server"
t=$(now)
if [ $((stop - t)) -lt 300 ]; then
    finish 13 "step 3 fails: the stop line is $((stop - t)) s away, less than 5 minutes"
fi
# server.log is emptied first, so that no line of an earlier server is read below.
: > data/runs/server.log
# The & ends this simple command, so $! is the PID of setsid, which leads no process group
# here: it makes a new session without forking, and nohup runs the server in the same
# process. So server.pid holds the server's PID, which is also its process group's id.
setsid nohup "${SERVE[@]}" > data/runs/server.log 2>&1 < /dev/null &
echo $! > data/runs/server.pid
pid=$!
say "the server's PID is $pid, in data/runs/server.pid; waiting for its start-up"
checks=1
while ! grep -q -s -F 'Application startup complete.' data/runs/server.log; do
    if grep -q -s -F 'Traceback' data/runs/server.log; then
        give_up 14 "a line of data/runs/server.log contains Traceback"
    fi
    if ! kill -0 "$pid" 2>/dev/null; then
        give_up 14 "the server's process has ended"
    fi
    t=$(now)
    if [ $((stop - t)) -lt 60 ]; then
        give_up 14 "the stop line is less than 60 seconds away"
    fi
    sleep 5
    checks=$((checks + 1))
done
say "data/runs/server.log has 'Application startup complete.', at check $checks"
found=
seen=
while IFS= read -r line || [ -n "$line" ]; do
    if [[ $line =~ $CONCURRENCY ]]; then
        x=${BASH_REMATCH[1]}
        seen="$seen ${x}x"
        # x is [0-9]+.[0-9]+, so it is at least 8 when its whole part is.
        if ((10#${x%%.*} >= 8)); then
            found=$x
            break
        fi
    fi
done < data/runs/server.log
if [ -z "$found" ]; then
    give_up 15 "no maximum concurrency of at least 8 for 32,768 tokens (found:${seen:- none})"
fi
say "step 3 ends: the server is up, with a maximum concurrency of ${found}x"

# --- Step 4, the runs ----------------------------------------------------------------------

say "step 4 starts: the runs"
runs=("$@")
k=0
while [ "$k" -lt "${#runs[@]}" ]; do
    item=${runs[$k]}
    k=$((k + 1))
    t=$(now)
    if [ "$t" -ge "$stop" ]; then
        say "$item is not started: the stop line $stop_at has passed"
        continue
    fi
    say "$item starts"
    flock "$LOCK" uv run --no-project --python 3.13 python -m filings.hostrun \
        --setting "${item%%/*}" --run "${item#*/}" --stop-at "$stop_at"
    status=$?
    say "$item ends: exit status $status"
    if [ "$status" -ne 0 ]; then
        finish 16 "step 4 fails at $item; the server is left up for stop.sh"
    fi
    if [ "$item" = single/nemotron-off ]; then
        # More than 5 rows error or not_run is a failure known when the run is collected
        # (SPEC 13): the repeat runs next, and single/nemotron-off-2 is left out.
        rows=data/runs/single/nemotron-off/rows.jsonl
        if [ -f "$rows" ]; then
            failed=$(grep -c -F -e '"status": "error"' -e '"status": "not_run"' "$rows")
        else
            failed=0
            say "$rows is not there"
        fi
        say "$rows: $failed lines with the status error or not_run"
        if [ "$failed" -gt 5 ]; then
            rest=(single/nemotron-off-repeat)
            j=$k
            while [ "$j" -lt "${#runs[@]}" ]; do
                case ${runs[$j]} in
                    single/nemotron-off-2 | single/nemotron-off-repeat) ;;
                    *) rest+=("${runs[$j]}") ;;
                esac
                j=$((j + 1))
            done
            runs=("${runs[@]:0:k}" "${rest[@]}")
            say "more than 5: single/nemotron-off-repeat runs next, without single/nemotron-off-2"
        fi
    fi
done
say "step 4 ends: no run is left, and the server is up for stop.sh"
say "start.sh exits 0"
exit 0
