import json,unittest
from pathlib import Path
import numpy as np
import pandas as pd
import torch
from fastapi.testclient import TestClient
from backend.app import app
from model.train import SpatialPool,metrics
from crawler.prepare import overlap,torso
from producer.replay import events,aggregate

run=Path('data/run')

class UnitTests(unittest.TestCase):
    def test_spatial_initialization(self):
        x=torch.randn(4,576,3,3)
        pool=SpatialPool()
        out=pool(x)
        torch.testing.assert_close(out,x.mean((2,3),keepdim=True))
        out.sum().backward()
        self.assertGreater(pool.score.weight.grad.abs().sum().item(),0)
    def test_crop(self):
        self.assertEqual(torso(np.zeros((100,100,3)),0,0,100,100).shape,(48,56,3))
        self.assertEqual(overlap((0,0,10,10),[(5,5,10,10)]),.25)
    def test_metrics(self):
        r=metrics(np.array([0,1,0]),np.array([0,.1,.7]))
        self.assertEqual(r['cm'],[[1,1],[1,0]])
    def test_endpoints_reject_invalid_inputs(self):
        c=TestClient(app)
        self.assertEqual(c.post('/api/classify',content=b'bad image').status_code,400)
        self.assertEqual(c.get('/api/crop/.env').status_code,404)
        self.assertEqual(c.get('/assets/.env').status_code,404)

@unittest.skipUnless((run/'predictions.csv').exists(),'Generate local artifacts first')
class ExperimentTests(unittest.TestCase):
    def test_no_shared_crops_or_tracks(self):
        d=pd.read_parquet(run/'local.parquet')
        self.assertTrue(d.sha256.is_unique and d.id.is_unique)
        self.assertGreaterEqual(len(d),1000)
        for k in ('clip','track'):
            self.assertEqual(d.groupby(k).split.nunique().max(),1)
        self.assertEqual(set(d[d.split=='test'].id),set(pd.read_csv(run/'predictions.csv').id))
    def test_report(self):
        d=pd.read_csv(run/'predictions.csv')
        report=json.loads((run/'metrics.json').read_text())
        for name,score in report['models'].items():
            actual=metrics(d.team.to_numpy(),d[name].to_numpy())
            self.assertEqual(actual['cm'],score['cm'])
            self.assertAlmostEqual(actual['macro_f1'],score['macro_f1'])
    def test_event_dedup(self):
        data=list(events())
        agg=aggregate(data)
        self.assertEqual(aggregate(data+data),agg)
        self.assertEqual(sum(w['observations'] for w in agg),len(data))
        self.assertEqual(len(agg),12)
    def test_api(self):
        c=TestClient(app)
        for name in ('overview','models','windows','batch','tracks','cases'):
            self.assertEqual(c.get('/api/'+name).status_code,200)
        self.assertEqual(c.get('/api/replay.mp4',headers={'Range':'bytes=0-100'}).status_code,206)
        uid=c.get('/api/cases').json()['miss'][0]['id']
        response=c.post('/api/classify',content=c.get('/api/crop/'+uid).content)
        self.assertIn(response.json()['team'],[0,1])
    def test_video(self):
        data=json.loads((run/'tracks.json').read_text())
        self.assertTrue(data['observations']>0 and len(data['frames'])>0)
        self.assertEqual(sum(map(len,data['frames'])),data['observations'])

if __name__=='__main__':
    unittest.main()
