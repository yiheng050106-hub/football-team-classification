import json
import re
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend.db import connect


def topology():
    report = subprocess.check_output(
        ['docker', 'compose', 'exec', '-T', 'hdfs', 'hdfs', 'dfsadmin', '-report', '-live'],
        timeout=15,
    ).decode('utf-8')
    datanodes = sorted(re.findall(r'^Hostname: (\S+)', report, flags=re.MULTILINE))
    if datanodes != ['hdfs-data-1', 'hdfs-data-2']:
        raise RuntimeError(f'Expected two HDFS DataNodes, found {datanodes}')

    opener = build_opener(ProxyHandler({}))
    with opener.open('http://127.0.0.1:18080/json/', timeout=3) as response:
        master = json.load(response)
    workers = sorted(worker['host'] for worker in master['workers'] if worker['state'] == 'ALIVE')
    if workers != ['spark-worker-1', 'spark-worker-2']:
        raise RuntimeError(f'Expected two Spark workers, found {workers}')

    return {
        'namenode': 'hdfs://hdfs:9000',
        'datanodes': datanodes,
        'spark_master': master['url'],
        'spark_workers': workers,
    }


def wait():
    for _ in range(30):
        try:
            with connect() as db, db.cursor() as cursor:
                cursor.execute('SELECT 1 FROM batch_stats LIMIT 1')
            with socket.create_connection(('127.0.0.1', 19092), timeout=2):
                pass
            nodes = topology()
            print('MySQL, Kafka, HDFS and Spark ready', nodes)
            return
        except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
            print('Waiting for project services:', exc)
        except Exception as exc:
            print('Waiting for database:', type(exc).__name__)
        time.sleep(3)
    raise RuntimeError('Service readiness timed out. Inspect docker compose logs.')


if __name__ == '__main__':
    wait()
