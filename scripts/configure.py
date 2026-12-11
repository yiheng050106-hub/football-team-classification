from pathlib import Path
from secrets import token_hex
import shutil, pymysql

if not Path('.env').exists():
    Path('.env').write_text('MYSQL_PASSWORD='+token_hex(24)+'\nMYSQL_ROOT_PASSWORD='+token_hex(24)+'\n')
Path('data/run').mkdir(parents=True,exist_ok=True)
shutil.copytree(Path(pymysql.__file__).parent,Path('data/deps/pymysql'),dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__'))
