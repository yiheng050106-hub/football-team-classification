"""Independent person detection, ByteTrack and team classification. No annotation input."""
import argparse,json,os,subprocess
from pathlib import Path
import cv2, torch, imageio_ffmpeg
from model.train import load_net, to_tensor, predict, colors, rule, DEVICE, WEIGHTS, RUN
from crawler.prepare import torso

def render(video, full=False):
    Path('data/yolo').mkdir(parents=True,exist_ok=True)
    os.environ.setdefault('YOLO_CONFIG_DIR',str(Path('data/yolo').resolve()))
    os.environ['YOLO_AUTOINSTALL']='false'
    from ultralytics import YOLO
    detector=YOLO(str(WEIGHTS/'yolov8n.pt'))
    net=load_net(True)
    net.load_state_dict(torch.load(WEIGHTS/'spatial.pth',map_location=DEVICE,weights_only=True))
    cap=cv2.VideoCapture(video)
    if not cap.isOpened():
        raise IOError(video)
    fps=cap.get(cv2.CAP_PROP_FPS)
    step=max(1,round(fps/12))
    fps_out=fps/step
    enc=subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(),'-loglevel','error','-y','-f','rawvideo',
        '-pix_fmt','bgr24','-s','1280x720','-r',str(fps_out),'-i','-','-an','-c:v','libx264',
        '-crf','17','-preset','veryfast','-pix_fmt','yuv420p','-movflags','+faststart',str(RUN/'replay.mp4')],stdin=subprocess.PIPE)
    tracks=[]
    try:
        for i in range(int(cap.get(cv2.CAP_PROP_FRAME_COUNT))):
            if not cap.grab():
                break
            if i%step:
                continue
            ok,frame=cap.retrieve()
            if not ok:
                raise IOError('decode failed')
            # A fixed field viewport for the 6500 x 1000 fisheye test video.
            if not full and frame.shape[1]==6500:
                frame=frame[220:940,2600:3880]
            im=cv2.resize(frame,(1280,720))
            boxes=detector.track(im,tracker='bytetrack.yaml',classes=[0],imgsz=1280,persist=True,
                                 conf=.24,verbose=False,device=DEVICE)[0].boxes
            items,ims=[],[]
            if boxes.id is not None:
                for (x,y,x2,y2),tid in zip(boxes.xyxy.int().cpu().tolist(),boxes.id.int().cpu().tolist()):
                    if x2-x<8 or y2-y<18:
                        continue
                    crop=torso(im,x,y,x2-x,y2-y)
                    ims.append(crop)
                    items.append(dict(id=tid,x=x,y=y,w=x2-x,h=y2-y,hsv=int(rule(colors(crop)))))
            if ims:
                for item,p in zip(items,predict(net,to_tensor(ims))):
                    item.update(team=int(p>=.5),confidence=round(float(max(p,1-p)),4))
            tracks.append(items)
            enc.stdin.write(im.tobytes())
    finally:
        cap.release()
        enc.stdin.close()
        if enc.wait():
            raise RuntimeError('video encoder failed')
    result=dict(source=Path(video).stem,fps=fps_out,frames=tracks,observations=sum(map(len,tracks)))
    (RUN/'tracks.json').write_text(json.dumps(result,separators=(',',':')))
    print(len(tracks),result['observations'])

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--video',default='data/raw/F_20220220_1_1710_1740.mp4')
    p.add_argument('--full',action='store_true')
    args=p.parse_args()
    render(args.video,args.full)
