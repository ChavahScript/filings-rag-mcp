#!/bin/sh
# The planted bugs of TESTING P: apply each patch of tests/planted/, run the tests that its
# first line names, reverse it, run them again, and record in results/planted.txt whether
# the tests caught it. Run from the repository root, with no argument: scripts/planted.sh
#
# Exit status: 0 when every bug is caught; 1 when one is missed or unapplied, when the
# tree could not be restored, or when interrupted; 2 when it cannot start (TESTING P).

set -u
set -f # node ids and file names are split at spaces, never expanded as patterns

ME=scripts/planted.sh
PLANTED=tests/planted/
RESULTS=results/planted.txt
NAME_RE='^P[1-9][0-9]*\.patch$'
FIRST_LINE_RE='^Tests:( tests/[^[:space:]:]+\.py::[A-Za-z_][A-Za-z0-9_]*)+$'

cannot_start() {
    printf '%s: %s\n' "$ME" "$1" >&2
    exit 2
}

# The tree is clean when this prints nothing (TESTING P).
tree_is_clean() {
    changes=$(git status --porcelain --untracked-files=all -- . ':(exclude)results/planted.txt') ||
        return 1
    [ -z "$changes" ]
}

[ "$#" -eq 0 ] || cannot_start "it takes no argument"
cd "$(dirname "$0")/.." || cannot_start "cannot enter the repository root"
tree_is_clean || cannot_start "the tree is not clean: commit or stash the changes first"

# What git sees in tests/planted/: since the tree is clean, the tracked files there.
[ -d "$PLANTED" ] || cannot_start "$PLANTED holds no patch"
files=$(git ls-files --cached --others --exclude-standard -- "$PLANTED") ||
    cannot_start "git ls-files failed on $PLANTED"
[ -n "$files" ] || cannot_start "$PLANTED holds no patch"
numbers=
for path in $files; do
    name=${path#"$PLANTED"}
    printf '%s\n' "$name" | LC_ALL=C grep -Eq "$NAME_RE" ||
        cannot_start "$path is not named P<n>.patch"
    printf '%s\n' "$(head -n 1 "$path")" | LC_ALL=C grep -Eq "$FIRST_LINE_RE" ||
        cannot_start "$path: its first line is not 'Tests:' and node ids, each after one space"
    n=${name#P}
    numbers="$numbers ${n%.patch}"
done
numbers=$(printf '%s\n' $numbers | sort -n)

# A patch applied and not yet reversed is reversed however the script ends.
applied=
restore() {
    status=$?
    if [ -n "$applied" ]; then
        if git apply -R "$applied"; then
            applied=
        else
            printf '%s: %s could not be reversed: restore the tree by hand\n' "$ME" "$applied" >&2
            status=1
        fi
    fi
    exit "$status"
}
trap restore EXIT
trap 'exit 1' HUP INT TERM

mkdir -p results || exit 1
: >"$RESULTS" || exit 1

caught=0
total=0
for n in $numbers; do
    patch="${PLANTED}P$n.patch"
    first=$(head -n 1 "$patch")
    ids=${first#Tests: }
    if git apply --check "$patch" 2>/dev/null; then
        git apply "$patch" || exit 1
        applied=$patch
        uv run pytest -q $ids
        with=$?
        if ! git apply -R "$patch"; then
            printf '%s: %s could not be reversed: restore the tree by hand\n' "$ME" "$patch" >&2
            applied=
            exit 1
        fi
        applied=
        if ! tree_is_clean; then
            printf '%s: the tree is not clean once %s is reversed\n' "$ME" "$patch" >&2
            exit 1
        fi
        uv run pytest -q $ids
        after=$?
        if [ "$with" -eq 1 ] && [ "$after" -eq 0 ]; then
            outcome=caught
            caught=$((caught + 1))
        else
            outcome=missed
        fi
    else
        outcome=unapplied
        with=-
        after=-
    fi
    total=$((total + 1))
    line="P$n $outcome with=$with after=$after $ids"
    printf '%s\n' "$line" >>"$RESULTS" || exit 1
    printf '%s: %s\n' "$ME" "$line"
done
printf '%s of %s caught\n' "$caught" "$total" >>"$RESULTS" || exit 1
printf '%s: %s of %s caught\n' "$ME" "$caught" "$total"

[ "$caught" -eq "$total" ]
