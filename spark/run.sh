#!/bin/bash
set -eu
export PYTHONPATH=/deps:$PYTHONPATH
extra=$(echo /extra/*.jar | tr ' ' ',')
job=$1
shift
exec /opt/spark/bin/spark-submit --master 'spark://spark:7077' --deploy-mode client \
 --driver-memory 768m --executor-memory 768m --executor-cores 1 --total-executor-cores 2 \
 --conf spark.driver.host=spark --conf spark.driver.bindAddress=0.0.0.0 \
 --conf spark.hadoop.dfs.replication=2 \
 --conf spark.ui.enabled=false --conf spark.sql.shuffle.partitions=3 \
 --conf spark.sql.adaptive.enabled=false --jars "$extra" "/jobs/$job.py" "$@"
