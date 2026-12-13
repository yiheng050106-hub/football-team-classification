#!/bin/bash
set -eu
export HADOOP_CONF_DIR=/tmp/football-conf
hdfs dfsadmin -safemode wait
hdfs dfs -mkdir -p /pitchlab/raw/source
hdfs dfs -put -f /out/observations.csv /raw/fetch.jsonl /pitchlab/raw/
hdfs dfs -put -f /raw/F_*.csv /raw/F_*.mp4 /pitchlab/raw/source/
hdfs dfs -mkdir -p /pitchlab/raw/auxiliary
hdfs dfs -put -f /raw/teamtrack-project.html /out/auxiliary.json /pitchlab/raw/auxiliary/
hdfs dfs -ls /pitchlab/raw/
