#!/bin/sh
# Site integration template, NOT a verified resource-isolation backend.
# A site scheduler must enforce CPU/memory/network policy before use.
# Never count image inspection as scientific runtime validation.
set -eu
runtime="${BIOPACK_SIF_RUNTIME:-apptainer}"
exec "$runtime" exec --cleanenv --containall --no-home \
  --bind "$PWD/inputs:/inputs:ro,$PWD/run:/run:ro,$PWD/outputs:/outputs,$PWD/work:/work,$PWD/cache:/cache" \
  "$1" biotool run --request /run/request.json --output /outputs
