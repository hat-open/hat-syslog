#!/bin/sh

set -e

PLAYGROUND_PATH=$(dirname "$(realpath "$0")")
. $PLAYGROUND_PATH/env.sh

: ${CONTAINER_ENGINE:?podman or docker required}

$CONTAINER_ENGINE login docker.io

if ! $CONTAINER_ENGINE image inspect $CONTAINER_IMAGE:$VERSION >/dev/null 2>&1; then
    $PLAYGROUND_PATH/container-build.sh
fi

$CONTAINER_ENGINE tag $CONTAINER_IMAGE:$VERSION $CONTAINER_IMAGE:latest
$CONTAINER_ENGINE push $CONTAINER_IMAGE:$VERSION
$CONTAINER_ENGINE push $CONTAINER_IMAGE:latest
