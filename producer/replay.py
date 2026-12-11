"""Use a fixed UTC origin for offsets within each historical video."""
import argparse, csv, json,time,hashlib
from collections import defaultdict
from pathlib import Path
from datetime import datetime,timedelta,timezone

RUN=Path('data/run')
def topic():
    version=hashlib.sha256((RUN/'predictions.csv').read_bytes()).hexdigest()[:16]
    return 'pitchlab.teams.v1.'+version

def events():
    with (RUN/'predictions.csv').open() as f:
        for r in sorted(csv.DictReader(f),key=lambda a:(a['clip'],float(a['second']),a['id'])):
            dt=datetime(2000,1,1,tzinfo=timezone.utc)+timedelta(seconds=float(r['second']))
            p=float(r['spatial'])
            yield dict(event_id=r['id'],event_time=dt.isoformat(),source=r['clip'],event_type='classification',
                       payload=dict(team=int(p>=.5),confidence=max(p,1-p),track=r['track']))

def aggregate(data):
    windows=defaultdict(lambda:[0,0])
    seen=set()
    for e in data:
        if e['event_id'] in seen:
            continue
        seen.add(e['event_id'])
        sec=datetime.fromisoformat(e['event_time']).second//10*10
        v=windows[e['source'],sec,e['payload']['team']]
        v[0]+=1
        v[1]+=int(e['payload']['confidence']<.8)
    return [dict(source=k[0],start_sec=k[1],team=k[2],observations=v[0],uncertain=v[1]) for k,v in sorted(windows.items())]

def run(send,speed):
    data=list(events())
    (RUN/'windows.json').write_text(json.dumps(aggregate(data),indent=2))
    if not send:
        print('local reference:',len(data))
        return
    from kafka import KafkaProducer
    producer=KafkaProducer(bootstrap_servers='127.0.0.1:19092',acks='all')
    prev=0
    channel=topic()
    futures=[]
    for e in data:
        dt=datetime.fromisoformat(e['event_time']).timestamp()
        if speed>0 and prev:
            time.sleep(max(0,dt-prev)/speed)
        prev=dt
        futures.append(producer.send(channel,key=e['source'].encode(),value=json.dumps(e).encode()))
    producer.flush(timeout=60)
    for f in futures:
        f.get(timeout=10)
    producer.close()
    print('Kafka acknowledged:',len(data),channel)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--send',action='store_true')
    p.add_argument('--speed',type=float,default=0,help='0 for fast replay, 1 for original speed')
    args=p.parse_args()
    run(args.send,args.speed)
