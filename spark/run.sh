#!/bin/bash
set -eu
export PYTHONPATH=/deps:$PYTHONPATH
extra=$(echo /extra/*.jar | tr ' ' ',')
job=$1
shift
exec /opt/spark/bin/spark-submit --master 'local[2]' --driver-memory 768m \
 --conf spark.ui.enabled=false --conf spark.sql.shuffle.partitions=3 \
 --conf spark.sql.adaptive.enabled=false --jars "$extra" "/jobs/$job.py" "$@"
