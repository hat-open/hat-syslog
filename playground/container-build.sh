#!/bin/sh

set -e

PLAYGROUND_PATH=$(dirname "$(realpath "$0")")
. $PLAYGROUND_PATH/env.sh

: ${CONTAINER_ENGINE:?podman or docker required}

cd $ROOT_PATH
exec $CONTAINER_ENGINE build -t $CONTAINER_IMAGE:$VERSION .
