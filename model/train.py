"""Fixed clip split. Compare rules, logistic regression and MobileNetV3 variants."""
import argparse, json, time, random
from pathlib import Path
import cv2
import numpy as np
import pandas as pd
import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset
from torchvision.models import mobilenet_v3_small, MobileNet_V3_Small_Weights
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, confusion_matrix
import joblib
from model.color import features, vote

RUN=Path('data/run')
WEIGHTS=Path('data/models')
DEVICE='cuda' if torch.cuda.is_available() else 'cpu'
SIDE=96
SEED=42
cv2.setNumThreads(1)
torch.set_num_threads(4)

def load_net(improved=False, pretrained=False):
    model=mobilenet_v3_small(weights=None)
    if pretrained:
        file=WEIGHTS/'mobilenet_v3_small-047dcff4.pth'
        if not file.exists():
            torch.hub.download_url_to_file(MobileNet_V3_Small_Weights.DEFAULT.url,str(file),hash_prefix='047dcff4')
        model.load_state_dict(torch.load(file,map_location='cpu',weights_only=True))
    if improved:
        model.avgpool=SpatialPool()
    model.classifier[3]=nn.Linear(1024,2)
    return model.to(DEVICE)

class SpatialPool(nn.Module):
    """Learn a residual spatial weighting, initialized as global average pooling."""
    def __init__(self):
        super().__init__()
        self.score=nn.Conv2d(576,1,1,bias=False)
        nn.init.zeros_(self.score.weight)
    def forward(self,x):
        weights=self.score(x).flatten(2).softmax(2)
        avg=x.mean((2,3),keepdim=True)
        pooled=(x.flatten(2)*weights).sum(2)[:,:,None,None]
        return (avg+pooled)*.5

def to_tensor(ims):
    arr=np.stack([cv2.resize(im,(SIDE,SIDE))[:,:,::-1] for im in ims])
    return torch.from_numpy(arr).permute(0,3,1,2).to(DEVICE)

def transform(x,aug=False):
    x=x.float()/255
    if aug:
        n=len(x)
        rand=lambda *s: torch.rand(*s,device=x.device)
        mu=x.mean((2,3),keepdim=True)
        x=((x-mu)*(.75+.5*rand(n,1,1,1))+mu)*(.65+.7*rand(n,1,1,1))
        a=(rand(n)-.5)*.35
        c,s=a.cos(),a.sin()
        z=torch.zeros_like(a)
        theta=torch.stack([c,-s,z,s,c,z],1).reshape(-1,2,3)
        grid=nn.functional.affine_grid(theta,x.shape,align_corners=False)
        x=nn.functional.grid_sample(x,grid,padding_mode='border',align_corners=False).clamp(0,1)
    return (x-x.new_tensor([.485,.456,.406])[None,:,None,None])/x.new_tensor([.229,.224,.225])[None,:,None,None]

@torch.inference_mode()
def predict(net,x):
    net.eval()
    return torch.cat([net(transform(b)).softmax(1)[:,1] for b in x.split(128)]).cpu().numpy()

def train(name,xt,yt,xv,yv,epochs):
    random.seed(SEED)
    np.random.seed(SEED)
    torch.manual_seed(SEED)
    net=load_net(name=='spatial',True)
    for layer in net.features[:9]:
        layer.requires_grad_(False)
    opt=torch.optim.AdamW([p for p in net.parameters() if p.requires_grad],lr=.0004)
    loader=DataLoader(TensorDataset(xt,torch.as_tensor(yt,dtype=torch.long,device=DEVICE)),batch_size=96,shuffle=True)
    history=[]
    best=-1
    for epoch in range(1,epochs+1):
        net.train()
        net.features[:9].eval()
        loss_sum=0
        for batch,y in loader:
            opt.zero_grad(set_to_none=True)
            loss=nn.functional.cross_entropy(net(transform(batch,name!='mobile')),y)
            loss.backward()
            opt.step()
            loss_sum+=loss.item()*len(y)
        f1=f1_score(yv,predict(net,xv)>=.5,average='macro')
        history.append(dict(epoch=epoch,loss=loss_sum/len(xt),val_f1=float(f1)))
        print(name,history[-1],flush=True)
        if f1>best:
            best=f1
            torch.save(net.state_dict(),WEIGHTS/(name+'.pth'))
    net.load_state_dict(torch.load(WEIGHTS/(name+'.pth'),map_location=DEVICE,weights_only=True))
    return net,history

def colors(im):
    hsv=cv2.cvtColor(im,cv2.COLOR_BGR2HSV)
    h,s,v=cv2.split(hsv)
    keep=~((h>=35)&(h<89)&(s>35))
    if not keep.any():
        keep[:]=True
    h,s,v=h[keep],s[keep],v[keep]
    hist=np.histogramdd((h,s,v),bins=(12,4,3),range=((0,180),(0,256),(0,256)))[0]
    blue=((h>=91)&(h<=138)&(s>=75)).mean()
    yellow=((h>=15)&(h<=38)&(s>=65)).mean()
    red=(((h<14)|(h>167))&(s>=65)).mean()
    white=(s<68).mean()
    return np.r_[blue,yellow,red,white,hist.ravel()/len(h)]

def old(im):
    f,_=features(im)
    if f is None:
        return 0.
    v=vote(f)
    return float(v['stripe']>v['yellow'])

def rule(vector):
    b,y,r,w=vector[:4]
    return float(b+y>r+w)

def metrics(y,p):
    pred=(p>=.5).astype(int)
    cm=confusion_matrix(y,pred,labels=[0,1])
    return dict(n=len(y),accuracy=float((y==pred).mean()),macro_f1=float(f1_score(y,pred,average='macro',labels=[0,1],zero_division=0)),
                recall=(cm.diagonal()/np.maximum(cm.sum(1),1)).tolist(),cm=cm.tolist())

def bench(fn,ims):
    for im in ims[:8]:
        fn(im)
    times=[]
    for im in ims[:100]:
        start=time.perf_counter()
        fn(im)
        times.append(1000*(time.perf_counter()-start))
    return round(float(np.median(times)),4)

def main(index,epochs):
    WEIGHTS.mkdir(exist_ok=True,parents=True)
    df=pd.read_parquet(index).sort_values('id')
    assert df.id.is_unique and df.sha256.is_unique and df.groupby('clip').split.nunique().max()==1
    tr,va,te=[df[df.split==s].reset_index(drop=True) for s in ('train','val','test')]
    def read(d):
        return [cv2.imread('data/crops/'+i+'.png') for i in d.id]
    it,iv,ie=map(read,[tr,va,te])
    xt,xv,xe=map(to_tensor,[it,iv,ie])
    y=te.team.to_numpy()
    print(DEVICE,len(tr),len(va),len(te),flush=True)
    outputs={}
    hist={}
    latency={}
    nets={}
    for name in ['mobile','augmented','spatial']:
        net,hist[name]=train(name,xt,tr.team.to_numpy(),xv,va.team.to_numpy(),epochs)
        nets[name]=net
        outputs[name]=predict(net,xe)
        latency[name]=bench(lambda im:predict(net,to_tensor([im])),ie)
    clf=make_pipeline(StandardScaler(),LogisticRegression(max_iter=1000,random_state=SEED))
    clf.fit(np.array([colors(im) for im in it]),tr.team)
    joblib.dump(clf,WEIGHTS/'logistic.joblib')
    def classic(ims):
        feats=np.array([colors(im) for im in ims])
        return dict(original=np.array([old(im) for im in ims]),hsv=np.array([rule(f) for f in feats]),
                    logistic=clf.predict_proba(feats)[:,1])
    outputs.update(classic(ie))
    latency.update(original=bench(old,ie),hsv=bench(lambda im:rule(colors(im)),ie),
                   logistic=bench(lambda im:clf.predict_proba([colors(im)]),ie))
    results={}
    for k,p in outputs.items():
        te[k]=p
        results[k]=dict(**metrics(y,p),latency_ms=latency[k],slices={})
        for key,mask in [('overlap',te.overlap>=.15),('small',te.h<40),('clear',te.overlap==0)]:
            if mask.any():
                results[k]['slices'][key]=metrics(y[mask],p[mask])
    for key in ['dim','bright','occlusion']:
        def stress(im):
            if key=='dim':
                return cv2.convertScaleAbs(im,alpha=.55)
            if key=='bright':
                return cv2.convertScaleAbs(im,alpha=1.45,beta=12)
            a=im.copy()
            a[:,:round(a.shape[1]*.33)]=92
            return a
        imgs=list(map(stress,ie))
        x=to_tensor(imgs)
        ps=classic(imgs)
        ps.update({k:predict(n,x) for k,n in nets.items()})
        for k,p in ps.items():
            results[k]['slices'][key]=metrics(y,p)
    te.to_csv(RUN/'predictions.csv',index=False)
    summary=dict(device=torch.cuda.get_device_name() if DEVICE=='cuda' else 'CPU',epochs=epochs,seed=SEED,
                 history=hist,models=results)
    (RUN/'metrics.json').write_text(json.dumps(summary,indent=2))
    print({k:(v['accuracy'],v['macro_f1'],v['latency_ms']) for k,v in results.items()})

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--index',default='data/run/local.parquet')
    p.add_argument('--epochs',type=int,default=5)
    args=p.parse_args()
    main(args.index,args.epochs)
