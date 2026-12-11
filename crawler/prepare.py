"""Read SportsLabKit's 3-level header and sample every tenth frame."""
import argparse, hashlib, json
from pathlib import Path
from collections import Counter
import pandas as pd
import cv2
import numpy as np

RAW = Path('data/raw')
RUN = Path('data/run')

def boxes(df, frame):
    row = df.loc[frame]
    for (team,player), v in row.groupby(level=[0,1],sort=False):
        if team not in ('0','1') or not v.notna().all():
            continue
        a = dict(zip(v.index.get_level_values(2), v))
        x,y,w,h = [round(a['bb_'+k]) for k in ('left','top','width','height')]
        yield int(team), str(player), x,y,w,h

def torso(img,x,y,w,h):
    return img[y+int(h*.14):y+int(h*.62), x+int(w*.22):x+int(w*.78)]

def overlap(box,others):
    x,y,w,h=box
    return max([max(0,min(x+w,a+c)-max(x,a))*max(0,min(y+h,b+d)-max(y,b))/(w*h)
                for a,b,c,d in others if c>0 and d>0]+[0])

def build(pilot=False):
    RUN.mkdir(parents=True,exist_ok=True)
    crops=Path('data/pilot' if pilot else 'data/crops')
    crops.mkdir(exist_ok=True)
    index=json.loads((RAW/'index.json').read_text())
    records, seen, counts=[],set(),Counter()
    for ann in sorted(RAW.glob('F_*.csv')):
        clip=ann.stem
        key=next(k for k in index if k.endswith('/'+ann.name))
        split=key.split('/')[-3]
        df=pd.read_csv(ann, header=[0,1,2],index_col=0)
        cap=cv2.VideoCapture(str(ann.with_suffix('.mp4')))
        fps=cap.get(cv2.CAP_PROP_FPS)
        assert cap.isOpened() and fps and df.index.is_unique
        assert df.index.min()==1 and df.index.max()<=cap.get(cv2.CAP_PROP_FRAME_COUNT)
        for frame in range(1,int(df.index.max())+1):
            if not cap.grab():
                raise IOError(f'{clip} decode error at {frame}')
            if (frame-1)%10 or frame not in df.index:
                continue
            ok,img=cap.retrieve()
            if not ok:
                raise IOError(clip)
            rows=list(boxes(df,frame))
            for i,(team,player,x,y,w,h) in enumerate(rows):
                counts['sampled']+=1
                if x<0 or y<0 or x+w>img.shape[1] or y+h>img.shape[0] or w<9 or h<18:
                    counts['invalid']+=1
                    continue
                crop=torso(img,x,y,w,h)
                buf=cv2.imencode('.png',crop)[1].tobytes()
                digest=hashlib.sha256(buf).hexdigest()
                if digest in seen:
                    counts['duplicate']+=1
                    continue
                seen.add(digest)
                uid=f'{clip}-{frame:04}-{team}-{player}'
                (crops/(uid+'.png')).write_bytes(buf)
                ratio=overlap((x,y,w,h),[r[2:] for j,r in enumerate(rows) if i!=j])
                records.append(dict(id=uid,clip=clip,split=split,frame=frame,second=(frame-1)/fps,
                    track=f'{clip}-{team}-{player}',team=team,player=player,x=x,y=y,w=w,h=h,
                    overlap=round(ratio,4),light=round(float(cv2.cvtColor(crop,cv2.COLOR_BGR2GRAY).mean()),2),
                    sha256=digest))
                if pilot and len(records)==64:
                    cap.release()
                    pd.DataFrame(records).to_csv(RUN/'pilot.csv',index=False)
                    print('Pilot OK',len(records))
                    return
        cap.release()
        print(clip,len(records),flush=True)
    out=pd.DataFrame(records)
    assert not pilot and set(out.split)=={'train','val','test'} and out.id.is_unique
    assert out.groupby('track').split.nunique().max()==1
    out.to_csv(RUN/'observations.csv',index=False)
    out.to_parquet(RUN/'local.parquet',index=False)
    quality=dict(counts,total=len(out),clips=int(out['clip'].nunique()),stride=10,
                 split=out.groupby('split').size().to_dict(),teams=out.groupby('team').size().to_dict(),
                 by_split=out.groupby(['split','team']).size().unstack().to_dict('index'))
    (RUN/'quality.json').write_text(json.dumps(quality,indent=2))
    print(quality)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--pilot',action='store_true')
    build(p.parse_args().pilot)

