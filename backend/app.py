"""Local-only dashboard. Serve a narrow set of artifacts, never the project root."""
import csv,json
from functools import lru_cache
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
import pymysql
from backend.db import connect
from crawler.auxiliary import SOURCE, SNAPSHOT

RUN=Path('data/run')
WEB=Path('frontend')
app=FastAPI(title='PitchLab 球队分类实验室',version='1.0')

def read(name):
    path=RUN/(name+'.json')
    if not path.is_file():
        raise HTTPException(503,'请先完成数据准备与模型训练')
    return json.loads(path.read_text(encoding='utf8'))

@app.get('/')
def home():
    return FileResponse(WEB/'index.html')

@app.get('/assets/{asset}')
def assets(asset:str):
    paths={'vue.js':'node_modules/vue/dist/vue.global.prod.js',
           'charts.js':'node_modules/echarts/dist/echarts.min.js','app.js':'app.js','style.css':'style.css'}
    if asset not in paths:
        raise HTTPException(404)
    return FileResponse(WEB/paths[asset])

@app.get('/api/overview')
def overview():
    return read('quality')

@app.get('/api/models')
def models():
    result=read('metrics')
    result['source']='本地评估文件'
    try:
        with connect() as db, db.cursor() as cur:
            cur.execute('SELECT model,metrics FROM model_scores')
            scores={r['model']:json.loads(r['metrics']) for r in cur.fetchall()}
            # MySQL JSON may change the last binary digit of a float.
            def normalized(obj):
                return json.loads(json.dumps(obj),parse_float=lambda x:round(float(x),10))
            if normalized(scores)==normalized(result['models']):
                result.update(models=scores,source='MySQL')
    except (KeyError,pymysql.MySQLError):
        pass
    return result

@app.get('/api/windows')
def windows():
    try:
        with connect() as db, db.cursor() as cur:
            cur.execute('SELECT * FROM replay_windows ORDER BY source,start_sec,team')
            rows=cur.fetchall()
            if rows:
                return dict(source='Kafka → Spark → MySQL',rows=rows)
    except (KeyError,pymysql.MySQLError):
        pass
    return dict(source='本地文件回放',rows=read('windows'))

@app.get('/api/batch')
def batch():
    try:
        with connect() as db, db.cursor() as cur:
            cur.execute('SELECT split_name AS split,team,observations AS n,tracks,mean_height FROM batch_stats ORDER BY split_name,team')
            rows=cur.fetchall()
            if rows:
                return dict(source='HDFS → Spark → MySQL',rows=rows)
    except (KeyError,pymysql.MySQLError):
        pass
    if (RUN/'batch.json').is_file():
        return dict(source='Spark 导出文件',rows=read('batch'))
    return dict(source='本地样本清单',rows=[dict(split=k,team=int(t),n=n) for k,v in read('quality')['by_split'].items() for t,n in v.items()])

@app.get('/api/tracks')
def tracks():
    return FileResponse(RUN/'tracks.json')

@app.get('/api/auxiliary')
def auxiliary():
    try:
        with connect() as db, db.cursor() as cur:
            cur.execute('SELECT snapshot FROM auxiliary_catalog WHERE url=%s',(SOURCE,))
            record=cur.fetchone()
            if record:
                return dict(source='MySQL',**json.loads(record['snapshot']))
    except (KeyError,pymysql.MySQLError):
        pass
    if SNAPSHOT.is_file():
        return dict(source='本地采集文件',**read('auxiliary'))
    return dict(source='尚未采集',url=SOURCE,rows=[])

@app.get('/api/replay.mp4')
def video():
    return FileResponse(RUN/'replay.mp4',media_type='video/mp4')

@app.get('/api/cases')
def cases():
    with (RUN/'predictions.csv').open() as f:
        rows=list(csv.DictReader(f))
    result={}
    for key in ('corrected','miss','crowded'):
        subset=[]
        for row in rows:
            y=int(row['team'])
            p=float(row['spatial'])
            hsv=int(float(row['hsv']))
            if {'corrected':hsv!=y and int(p>=.5)==y,'miss':int(p>=.5)!=y,'crowded':float(row['overlap'])>=.3}[key]:
                subset.append(dict(id=row['id'],truth=y,hsv=hsv,pred=int(p>=.5),confidence=max(p,1-p)))
        result[key]=subset[::max(1,len(subset)//12)][:12]
    return result

@app.get('/api/crop/{uid}')
def crop(uid:str):
    import re
    if not re.fullmatch(r'F_[0-9_]+-[0-9]+-[01]-[0-9]+',uid):
        raise HTTPException(404)
    path=Path('data/crops')/(uid+'.png')
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(path)

@lru_cache(maxsize=1)
def network():
    from model.train import load_net,WEIGHTS,DEVICE,torch
    net=load_net(True)
    net.load_state_dict(torch.load(WEIGHTS/'spatial.pth',map_location=DEVICE,weights_only=True))
    return net.eval()

@app.post('/api/classify')
async def classify(request:Request):
    import io
    from PIL import Image
    import numpy as np
    from model.train import colors,rule,predict,to_tensor
    data=bytearray()
    async for block in request.stream():
        data.extend(block)
        if len(data)>4_000_000:
            raise HTTPException(413,'图片过大')
    try:
        with Image.open(io.BytesIO(data),formats=['JPEG','PNG','WEBP']) as pic:
            if pic.width*pic.height>6000000 or min(pic.size)<4:
                raise ValueError()
            im=np.ascontiguousarray(np.asarray(pic.convert('RGB'))[:,:,::-1])
    except (OSError,ValueError,Image.DecompressionBombError):
        raise HTTPException(400,'请选择清晰的球员上半身图片')
    p=float(predict(network(),to_tensor([im]))[0])
    return dict(team=int(p>=.5),confidence=max(p,1-p),hsv=int(rule(colors(im))))
