"""Finite history only. Keep every event ID for exactly-once replay counts."""
import os,sys,hashlib
from pathlib import Path
sys.path.insert(0,'/deps')
import pymysql
from pyspark.sql import functions as F, SparkSession

spark=SparkSession.builder.appName('pitchlab-replay').config('spark.sql.session.timeZone','UTC').getOrCreate()
spark.sparkContext.setLogLevel('WARN')
version=hashlib.sha256(Path('/out/predictions.csv').read_bytes()).hexdigest()[:16]
schema='event_id STRING, event_time TIMESTAMP, source STRING, event_type STRING, payload STRUCT<team:INT, confidence:DOUBLE, track:STRING>'
raw=(spark.readStream.format('kafka').option('kafka.bootstrap.servers','kafka:9092')
     .option('subscribe','pitchlab.teams.v1.'+version).option('startingOffsets','earliest').load())
events=(raw.select(F.from_json(F.col('value').cast('string'),schema).alias('e')).select('e.*')
        .where("event_id IS NOT NULL AND event_time IS NOT NULL AND source IS NOT NULL AND event_type='classification' AND payload.team IN (0,1) AND payload.confidence BETWEEN 0.5 AND 1")
        .dropDuplicates(['event_id']))
stats=(events.groupBy(F.window('event_time','10 seconds'),'source',F.col('payload.team').alias('team'))
       .agg(F.count('*').alias('n'),F.sum((F.col('payload.confidence')<.8).cast('int')).alias('low'))
       .select('source',(F.col('window.start').cast('long')%86400).alias('start_sec'),'team','n','low'))

def write(batch,epoch):
    rows=[tuple(r) for r in batch.collect()]
    if not rows:
        return
    db=pymysql.connect(host='db',user='pitchlab',password=os.environ['MYSQL_PASSWORD'],database='pitchlab')
    try:
        with db.cursor() as c:
            c.executemany('REPLACE INTO replay_windows VALUES (%s,%s,%s,%s,%s)',rows)
        db.commit()
        print('batch',epoch,rows,flush=True)
    finally:
        db.close()
writer=(stats.writeStream.outputMode('update').foreachBatch(write)
        .option('checkpointLocation',os.getenv('CHECKPOINT','hdfs://hdfs:9000/pitchlab/checkpoint/v1/'+version)))
if '--once' in sys.argv:
    writer=writer.trigger(availableNow=True)
else:
    writer=writer.trigger(processingTime='5 seconds')
writer.start().awaitTermination()
