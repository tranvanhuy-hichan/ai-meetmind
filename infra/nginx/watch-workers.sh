#!/bin/sh
# Runs next to nginx. When the API changes the list of workers, nginx loads it without closing open connections.
LIST=/etc/nginx/workers/workers.conf

watch_workers() {
    seen=$(cksum "$LIST" 2>/dev/null)
    while sleep 2; do
        now=$(cksum "$LIST" 2>/dev/null)
        if [ "$now" != "$seen" ]; then
            seen=$now
            nginx -t -q && nginx -s reload
        fi
    done
}

watch_workers &
