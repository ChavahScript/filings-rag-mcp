#!/bin/bash
# Step 5 of a GPU session on the host, PLAN M5 and M8 (SPEC 16, "Session scripts"): T10.13,
# if the deadline leaves time and the server is up; the server stopped; the GPU left with no
# compute process; then the clocks recorded again. The session starts it after start.sh,
# whatever start.sh gave, from ~/work/filings-rag-mcp on the host, detached:
#
#   setsid nohup bash scripts/host/stop.sh [<deadline>] \
#       > data/runs/stop.log 2>&1 < /dev/null &
#
# <deadline>, YYYY-MM-DDTHH:MM:SSZ in UTC like the stop line, is when T10.13 must have ended.
# The script exits 2, before any step, when its arguments are not as above; else 0 once it
# has done all this, whatever T10.13 and the clocks gave: their statuses are in its log.
# Bash 3.2 runs it for the tests (T16.5), so it uses nothing of bash 4 or later.

export PATH="$HOME/.local/bin:$PATH"
cd "$HOME/work/filings-rag-mcp" || exit

LOCK=/tmp/gpu-timing.lock
UTC_FORM='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$'
PID_FORM='^[1-9][0-9]*$'

say() { # a line of the log, after the UTC time
    printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"
}

now() { # the time now, in seconds
    date -u +%s
}

usage() { # usage <reason>: before any step, the reason and the usage, then status 2
    echo "stop.sh: $1" >&2
    echo "usage: bash scripts/host/stop.sh [<deadline>]" >&2
    exit 2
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

server_up() { # whether data/runs/server.pid names a live process
    [[ $pid =~ $PID_FORM ]] && [ "$pid" -gt 1 ] && kill -0 "$pid" 2>/dev/null
}

# --- The argument, checked before any step -------------------------------------------------

[ $# -le 1 ] || usage "at most one argument, the deadline"
deadline=
if [ $# -eq 1 ]; then
    [[ $1 =~ $UTC_FORM ]] || usage "the deadline '$1' is not YYYY-MM-DDTHH:MM:SSZ"
    deadline=$(date -u -d "$1" +%s) || usage "date cannot read the deadline '$1'"
fi
say "stop.sh: the deadline ${1:-none}"

# --- Step 5 --------------------------------------------------------------------------------

say "step 5 starts"
pid=
if [ -f data/runs/server.pid ]; then
    read -r pid < data/runs/server.pid
fi

if [ -z "$deadline" ]; then
    say "T10.13 is not run: no deadline"
elif ! server_up; then
    say "T10.13 is not run: data/runs/server.pid names no live process"
else
    t=$(now)
    left=$((deadline - t))
    if [ "$left" -le 60 ]; then
        say "T10.13 is not run: the deadline is $left s away, not more than 60"
    else
        say "T10.13 starts, $left s before the deadline"
        timeout --kill-after=15 "$left" flock "$LOCK" uv run --no-project --python 3.13 \
            --with pytest==9.2.0 python -m pytest -q -m gpu tests/test_gpu.py
        say "T10.13 ends: exit status $?"
    fi
fi

if server_up; then
    say "the server, PID $pid, is stopped"
    stop_server "$pid"
else
    say "no server to stop: data/runs/server.pid names no live process"
fi

checks=0
while :; do # up to 60 seconds, a check a second, until nvidia-smi prints nothing
    apps=$(nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader)
    status=$?
    checks=$((checks + 1))
    if [ -z "$apps" ]; then
        say "nvidia-smi lists no compute process, at check $checks: exit status $status"
        break
    fi
    if [ "$checks" -ge 60 ]; then
        say "nvidia-smi still lists compute processes after $checks checks: exit status $status"
        printf '%s\n' "$apps"
        break
    fi
    sleep 1
done

hostrun --clocks data/runs/clocks-after.csv
say "hostrun --clocks data/runs/clocks-after.csv: exit status $?"
say "step 5 ends"
say "stop.sh exits 0"
exit 0
