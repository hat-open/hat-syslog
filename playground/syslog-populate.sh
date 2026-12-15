#!/bin/sh

set -e

PLAYGROUND_PATH=$(dirname "$(realpath "$0")")
. $PLAYGROUND_PATH/env.sh

ADDR=${ADDR:-tcp://127.0.0.1:6514}

log() {
    level=$1
    text=$2
    shift 2
    $PLAYGROUND_PATH/syslog-generator.sh --addr $ADDR \
                                         --level $level \
                                         --text "$text" \
                                         "$@"
}

log INFO "server started, listening on 0.0.0.0:2404"
log DEBUG "loading configuration from /etc/app/config.yaml"
log INFO "connected to database at 10.0.0.5:5432"
log INFO "connection established with remote peer 10.0.0.21" --count 3
log DEBUG "polling device state" --count 5
log DEBUG "raw frame: 68 0e 00 00 02 00 64 01 06 00 01 00"
log INFO "sent 120 measurements"
log INFO "received interrogation command"
log WARNING "response time above threshold (1250 ms)" --count 2
log WARNING "retrying connection to 10.0.0.22 (attempt 2 of 3)"
log ERROR "failed to process request: connection reset by peer" --with-exc
log ERROR "invalid response from device 7"
log INFO "a rather long message describing in detail what the component is doing right now, including parameters host=10.0.0.15 port=502 unit=7 timeout=3.0s retries=3"
log DEBUG "polling device state" --count 3
log WARNING "disk /var is 91% full"
log CRITICAL "database unavailable" --with-exc
log ERROR "lost connection to remote peer 10.0.0.21"
log INFO "reconnecting to database"
log INFO "connected to database at 10.0.0.5:5432"
log DEBUG "polling device state" --count 3
log INFO "sent 85 measurements"
