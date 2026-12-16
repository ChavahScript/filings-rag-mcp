#!/bin/sh
# The project's PostgreSQL 17.12 with pgvector 1.0.0, in its own container (SPEC 1, 2).
#
#   scripts/db.sh start    starts the container, and creates it the first time
#   scripts/db.sh status   prints its state (running, exited, ...), or "absent"
#   scripts/db.sh stop     stops it, and keeps the container and its volume
#
# Run it from the repository root. It calls docker as PATH finds it, publishes the
# database only on 127.0.0.1:5435, and no argument removes the container or the volume.

usage() {
    echo "usage: scripts/db.sh start, status or stop (SPEC 2)" >&2
    exit 2
}

[ "$#" -eq 1 ] || usage

case "$1" in
    status)
        # A failing inspect means only that the container is absent.
        if state=$(docker inspect --format '{{.State.Status}}' filings-rag-pg 2>/dev/null); then
            printf '%s\n' "$state"
        else
            echo absent
        fi
        ;;
    start)
        if docker inspect --format '{{.State.Status}}' filings-rag-pg >/dev/null 2>&1; then
            docker start filings-rag-pg || exit
        else
            docker run -d --name filings-rag-pg \
              -e POSTGRES_DB=filings -e POSTGRES_USER=filings -e POSTGRES_HOST_AUTH_METHOD=trust \
              -p 127.0.0.1:5435:5432 -v filings-rag-pgdata:/var/lib/postgresql/data \
              pgvector/pgvector:pg17@sha256:5b07d56d9dff59b4dcfa6bb385f1870c9c4a2f30389bab4444e8d361e0739061 || exit
        fi
        ;;
    stop)
        docker stop filings-rag-pg || exit
        ;;
    *)
        usage
        ;;
esac
exit 0
