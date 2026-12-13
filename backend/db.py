import os,json
from pathlib import Path
import pymysql
from crawler.auxiliary import SNAPSHOT

def connect():
    config={}
    if Path('.env').is_file():
        config=dict(line.split('=',1) for line in Path('.env').read_text().splitlines() if '=' in line and not line.startswith('#'))
    return pymysql.connect(host='127.0.0.1',port=13316,user='pitchlab',database='pitchlab',connect_timeout=2,
        password=os.getenv('MYSQL_PASSWORD') or config['MYSQL_PASSWORD'],cursorclass=pymysql.cursors.DictCursor)

def publish():
    metrics=json.loads(Path('data/run/metrics.json').read_text())['models']
    logs=[json.loads(x) for x in Path('data/raw/fetch.jsonl').read_text().splitlines()]
    auxiliary=SNAPSHOT.read_text(encoding='utf-8')
    with connect() as db:
        with db.cursor() as cur:
            cur.execute(Path('sql/02_auxiliary.sql').read_text(encoding='utf-8'))
            cur.execute('REPLACE INTO auxiliary_catalog (url,snapshot) VALUES (%s,%s)',
                (json.loads(auxiliary)['url'],auxiliary))
            cur.executemany('REPLACE INTO model_scores VALUES (%s,%s)',[(k,json.dumps(v)) for k,v in metrics.items()])
            cur.executemany('REPLACE INTO ingestion VALUES (%s,%s,%s,%s,%s)',
                [(r['file'],r['time'],r['bytes'],r['sha256'],r['status']) for r in logs if 'sha256' in r])
        db.commit()

if __name__=='__main__':
    publish()
