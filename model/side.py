"""Report the visually screened side-view subset separately."""
from model.train import RUN,metrics,Path,json,pd

def annotate():
    ids=Path('docs/side_ids.txt').read_text().splitlines()
    df=pd.read_csv(RUN/'predictions.csv').set_index('id')
    sub=df.loc[ids]
    path=RUN/'metrics.json'
    result=json.loads(path.read_text())
    for k,v in result['models'].items():
        v['slices']['side']=metrics(sub.team.to_numpy(),sub[k].to_numpy())
    path.write_text(json.dumps(result,indent=2))
    print('Side-view audit:',len(sub),{k:v['slices']['side']['accuracy'] for k,v in result['models'].items()})

if __name__=='__main__':
    annotate()
