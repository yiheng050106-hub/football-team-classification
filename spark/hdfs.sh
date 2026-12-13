#!/bin/bash
set -eu
export HADOOP_CONF_DIR=/tmp/football-conf
mkdir -p "$HADOOP_CONF_DIR"
cp -r "$HADOOP_HOME/etc/hadoop/." "$HADOOP_CONF_DIR/"
cat > "$HADOOP_CONF_DIR/core-site.xml" <<'EOF'
<configuration>
 <property><name>fs.defaultFS</name><value>hdfs://hdfs:9000</value></property>
</configuration>
EOF
cat > "$HADOOP_CONF_DIR/hdfs-site.xml" <<'EOF'
<configuration>
 <property><name>dfs.replication</name><value>2</value></property>
 <property><name>dfs.namenode.name.dir</name><value>file:///dfs/name</value></property>
 <property><name>dfs.datanode.data.dir</name><value>file:///dfs/data</value></property>
 <property><name>dfs.namenode.safemode.extension</name><value>0</value></property>
 <property><name>dfs.namenode.safemode.min.datanodes</name><value>2</value></property>
</configuration>
EOF
export HADOOP_HEAPSIZE_MAX=320
case "${1:-}" in
  namenode)
    if [ ! -f /dfs/name/current/VERSION ]; then
      hdfs namenode -format -nonInteractive
    fi
    exec hdfs namenode
    ;;
  datanode)
    # Seed the first worker from an older combined NameNode/DataNode volume.
    if [ ! -e /dfs/data ] && [ -f /legacy/data/current/VERSION ]; then
      copy=$(mktemp -d /dfs/import.XXXXXX)
      cp -a /legacy/data/. "$copy/"
      mv -T "$copy" /dfs/data
    fi
    exec hdfs datanode
    ;;
  *)
    echo "Expected namenode or datanode" >&2
    exit 2
    ;;
esac
