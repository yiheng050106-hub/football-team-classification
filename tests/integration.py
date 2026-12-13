"""Fail closed: file fallback is not acceptable for the big-data smoke test."""
import json
import hashlib
from pathlib import Path
import pandas as pd
from backend.app import auxiliary,models,batch,windows
from backend.db import connect
from crawler.auxiliary import HTML,SNAPSHOT,parse_catalog
from producer.replay import aggregate,events
from scripts.wait_stack import topology

def verify():
    root=Path('data/run')
    local=pd.read_parquet(root/'local.parquet')
    features=pd.read_parquet(root/'features')
    cols=['id','team','split','sha256','track']
    pd.testing.assert_frame_equal(local[cols].sort_values('id').reset_index(drop=True),
        features[cols].sort_values('id').reset_index(drop=True),check_dtype=False)
    assert models()['source']=='MySQL'
    assert batch()['source'].startswith('HDFS')
    assert sum(r['n'] for r in batch()['rows'])==len(local)
    assert windows()['source'].startswith('Kafka')
    assert windows()['rows']==aggregate(events())
    catalog=auxiliary()
    assert catalog.pop('source')=='MySQL'
    assert catalog==json.loads(SNAPSHOT.read_text(encoding='utf-8'))
    assert catalog['sha256']==hashlib.sha256(HTML.read_bytes()).hexdigest()
    assert catalog['rows']==parse_catalog(HTML.read_text(encoding='utf-8'))
    with connect() as db,db.cursor() as c:
        c.execute('SELECT COUNT(*) AS n FROM ingestion')
        files=c.fetchone()['n']
        assert files>=16
    summary=dict(topology=topology(),files=files,spark_rows=len(features),auxiliary_records=len(catalog['rows']),
        windows=len(windows()['rows']),
        replay_events=sum(w['observations'] for w in windows()['rows']),
        low_confidence=sum(w['uncertain'] for w in windows()['rows']))
    (root/'verified.json').write_text(json.dumps(summary,indent=2))
    print(summary)
if __name__=='__main__':
    verify()
