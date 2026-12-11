"""Selective Kaggle ZIP64 acquisition. Never store signed URLs or API credentials."""
from pathlib import Path
from datetime import datetime, timezone
import argparse, hashlib, json, struct, time, zlib
import requests

RAW = Path('data/raw')
URL = 'https://www.kaggle.com/api/v1/datasets/download/atomscott/teamtrack'
SESSION = requests.Session()

def log(**info):
    with (RAW/'fetch.jsonl').open('a', encoding='utf8') as out:
        print(json.dumps(dict(time=datetime.now(timezone.utc).isoformat(), url=URL, **info)), file=out)

def get(span):
    for attempt in range(4):
        status = None
        try:
            with SESSION.get(URL, headers={'Range': 'bytes='+span}, stream=True, timeout=(20,90)) as r:
                status = r.status_code
                if status != 206:
                    raise IOError(f'Range unsupported, HTTP {status}')
                start, end = map(int, r.headers['Content-Range'].split('/')[0].split(' ')[1].split('-'))
                if not span.startswith('-') and start != int(span.split('-')[0]):
                    raise IOError('Range start mismatch')
                payload = r.content
                if len(payload) != end-start+1:
                    raise IOError('Incomplete response')
                return payload
        except Exception as ex:
            log(span=span, status=status, error=type(ex).__name__, attempt=attempt+1)
            if attempt == 3:
                raise RuntimeError(f'Range {span} failed: {type(ex).__name__}, HTTP {status}') from None
            time.sleep(2**attempt)

def catalog():
    tail = get('-262144')
    files = {}
    for entry in tail.split(b'PK\x01\x02')[1:]:
        if len(entry)<42:
            continue
        crc, n, size, length, extra = struct.unpack_from('<IIIHH',entry,12)
        name = entry[42:42+length].decode()
        if '/soccer_side/' not in name or not name.startswith('teamtrack/'):
            continue
        pos = struct.unpack_from('<I',entry,38)[0]
        ext = entry[42+length:42+length+extra]
        if ext[:2] == b'\x01\x00':
            off = 4
            values = [size,n,pos]
            for i,v in enumerate(values):
                if v==0xffffffff:
                    values[i] = struct.unpack_from('<Q',ext,off)[0]
                    off += 8
            size,n,pos = values
        files[name] = dict(offset=pos, compressed=n, size=size, crc=crc, method=struct.unpack_from('<H',entry,6)[0])
    if not files:
        raise RuntimeError('No soccer_side files in ZIP index')
    (RAW/'index.json').write_text(json.dumps(files,indent=2))
    log(status=206, files=len(files), index_sha256=hashlib.sha256(tail).hexdigest())
    return files

def fetch(name, meta):
    path = RAW/Path(name).name
    if path.is_file() and zlib.crc32(path.read_bytes()) == meta['crc']:
        return
    pos,n = meta['offset'],meta['compressed']
    data = get(f'{pos}-{pos+n+1023}')
    assert data[:4]==b'PK\x03\x04'
    i = 30 + sum(struct.unpack_from('<HH',data,26))
    if data[30:30+len(name.encode())] != name.encode():
        raise ValueError('Archive index changed')
    body = data[i:i+n]
    if meta['method']==8:
        body = zlib.decompress(body,-15)
    if zlib.crc32(body)!=meta['crc'] or len(body)!=meta['size']:
        log(file=name,status=206,error='CRC/size mismatch')
        raise ValueError(name)
    path.write_bytes(body)
    log(file=name,status=206,bytes=len(body),sha256=hashlib.sha256(body).hexdigest())
    print(path,len(body),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('clips',nargs='*')
    args=p.parse_args()
    RAW.mkdir(parents=True,exist_ok=True)
    files=catalog()
    for name,meta in files.items():
        if not args.clips:
            print(name,meta['size'])
        elif Path(name).stem in args.clips:
            fetch(name,meta)
    for clip in args.clips:
        if not all((RAW/(clip+ext)).exists() for ext in ('.csv','.mp4')):
            raise FileNotFoundError(f'Missing annotation/video pair: {clip}')
