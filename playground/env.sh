: ${PLAYGROUND_PATH:?}

PYTHON=${PYTHON:-python3}
CONTAINER_ENGINE=${CONTAINER_ENGINE:-$(command -v podman || command -v docker || true)}
ROOT_PATH=$PLAYGROUND_PATH/..
DATA_PATH=$PLAYGROUND_PATH/data
VERSION=$($PYTHON -m hat.json.convert $ROOT_PATH/pyproject.toml | \
          jq -r .project.version)
CONTAINER_IMAGE=docker.io/bozokopic/hat-syslog

: ${VERSION:?}

export PYTHONPATH=$ROOT_PATH/src_py

mkdir -p $DATA_PATH
