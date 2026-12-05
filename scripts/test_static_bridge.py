"""HTTP checks against an already running local production dashboard and service."""
import argparse
import hashlib
import json
import urllib.request
import urllib.error
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument("job")
a=p.parse_args()
base="http://127.0.0.1:3000/api/static-engine"
passed=0
def check(path,status,body=None,headers=None):
    global passed
    try:
        response=urllib.request.urlopen(urllib.request.Request(base+path,data=body,headers=headers or {}),timeout=30)
    except urllib.error.HTTPError as error:response=error
    assert response.code==status,(path,response.code)
    passed+=1
    return response
check("?health=1",200)
check("?id=invalid",400)
check("",403,b"x",{"Origin":"http://outside.example"})
check("",403,b"x",{"Origin":"invalid-origin"})
check("",400,b"broken")
check("?benchmark=unknown",400,b"")
response=check("?id="+Path(a.job).name+"&schema=1&download=1",200)
assert "attachment" in response.headers["Content-Disposition"]
digest=hashlib.sha256()
while True:
    chunk=response.read(65536)
    if not chunk:break
    digest.update(chunk)
with (Path(a.job)/"app_schema.json").open("rb") as stream:
    assert digest.hexdigest()==hashlib.file_digest(stream,"sha256").hexdigest()
print(str(passed)+" production bridge checks passed")
