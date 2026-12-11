import subprocess,time,socket,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend.db import connect

for _ in range(60):
    try:
        with connect() as db, db.cursor() as cursor:
            cursor.execute('SELECT 1 FROM batch_stats LIMIT 1')
        with socket.create_connection(('127.0.0.1',19092),timeout=2):
            pass
        check=subprocess.run(['docker','compose','exec','-T','hdfs','bash','-c',
            'HADOOP_CONF_DIR=/tmp/football-conf hdfs dfsadmin -report'],capture_output=True,timeout=15)
        if check.returncode==0 and b'Live datanodes (1)' in check.stdout:
            print('MySQL, Kafka and HDFS ready')
            break
    except Exception as exc:
        print('Waiting for project services:',type(exc).__name__)
    time.sleep(3)
else:
    raise RuntimeError('Service readiness timed out. Inspect docker compose logs.')
