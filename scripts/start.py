import os,sys,webbrowser,threading,time
from pathlib import Path
from urllib.request import build_opener,ProxyHandler
import uvicorn

os.chdir(Path(__file__).resolve().parents[1])
sys.path.insert(0,str(Path.cwd()))
url='http://127.0.0.1:8765/'
def running():
    try:
        with build_opener(ProxyHandler({})).open(url+'api/overview',timeout=1) as r:
            return b'by_split' in r.read()
    except OSError:
        return False

def show():
    for _ in range(40):
        if running():
            webbrowser.open(url)
            return
        time.sleep(.3)

if __name__=='__main__':
    if running():
        webbrowser.open(url)
    else:
        threading.Thread(target=show,daemon=True).start()
        uvicorn.run('backend.app:app',host='127.0.0.1',port=8765)
