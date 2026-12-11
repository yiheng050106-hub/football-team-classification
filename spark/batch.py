from pyspark.sql import SparkSession, functions as F
from pathlib import Path
import os, sys, json
sys.path.insert(0,'/deps')
import pymysql

spark=SparkSession.builder.appName('pitchlab-batch').getOrCreate()
spark.sparkContext.setLogLevel('WARN')
root='hdfs://hdfs:9000/pitchlab'
df=spark.read.option('header',True).option('inferSchema',True).csv(root+'/raw/observations.csv')
clean=(df.na.drop().filter("team IN (0,1) AND frame > 0 AND x>=0 AND y>=0 AND w>=9 AND h>=18 AND x+w<=6500 AND y+h<=1000 AND split IN ('train','test','val')")
       .dropDuplicates(['clip','frame','team','player']).dropDuplicates(['sha256']).cache())
assert clean.count()>=1000
assert not clean.groupBy('track').agg(F.countDistinct('split').alias('n')).filter('n>1').count()
clean.write.mode('overwrite').parquet(root+'/clean')
feat=clean.withColumn('crop_path',F.concat(F.lit('data/crops/'),F.col('id'),F.lit('.png'))).withColumn('crowded',F.col('overlap')>=.15)
feat.coalesce(1).write.mode('overwrite').parquet(root+'/feature')
feat.coalesce(1).write.mode('overwrite').parquet('/out/features')
feat.createOrReplaceTempView('players')
stats=spark.sql('SELECT split,team,count(*) AS n,count(DISTINCT track) AS tracks,avg(h) AS mean_height FROM players GROUP BY split,team ORDER BY split,team')
stats.write.mode('overwrite').parquet(root+'/result/batch')
rows=stats.collect()
print(rows)
db=pymysql.connect(host='db',user='pitchlab',password=os.environ['MYSQL_PASSWORD'],database='pitchlab')
with db.cursor() as c:
    c.executemany('REPLACE INTO batch_stats VALUES (%s,%s,%s,%s,%s)',[tuple(r) for r in rows])
db.commit()
db.close()
Path('/out/batch.json').write_text(json.dumps([r.asDict() for r in rows],indent=2))
spark.stop()
