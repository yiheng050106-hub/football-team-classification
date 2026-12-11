"""Get the Spark 3.5.5 Kafka connector and its runtime dependencies."""
import hashlib
from pathlib import Path
import requests
from concurrent.futures import ThreadPoolExecutor

artifacts=[
    ('org.apache.spark','spark-sql-kafka-0-10_2.12','3.5.5'),
    ('org.apache.spark','spark-token-provider-kafka-0-10_2.12','3.5.5'),
    ('org.apache.kafka','kafka-clients','3.4.1'),
    ('org.apache.commons','commons-pool2','2.11.1')]
def get(a):
    group,name,ver=a
    dest=Path('data/jars')/f'{name}-{ver}.jar'
    dest.parent.mkdir(parents=True,exist_ok=True)
    for host in ('https://repo.maven.apache.org/maven2/','https://maven.aliyun.com/repository/central/'):
        url=f"{host}{group.replace('.','/')}/{name}/{ver}/{dest.name}"
        try:
            expected=requests.get(url+'.sha1',timeout=20).text.strip().split()[0]
            if dest.exists() and hashlib.sha1(dest.read_bytes()).hexdigest()==expected:
                return
            r=requests.get(url,timeout=90)
            r.raise_for_status()
            if hashlib.sha1(r.content).hexdigest()!=expected:
                raise ValueError('Maven checksum mismatch')
            dest.write_bytes(r.content)
            print(dest)
            return
        except Exception as exc:
            print(type(exc).__name__,dest)
    raise RuntimeError(dest)
if __name__=='__main__':
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(get,artifacts))
