import json
import threading
import urllib.request
import urllib.error
from dataclasses import replace
import pytest
from backend.static_engine import api
from backend.static_engine.pipeline import progress

@pytest.fixture
def service(tmp_path,monkeypatch):
    monkeypatch.setattr(api,"cfg",replace(api.cfg,jobs=tmp_path))
    server=api.ThreadingHTTPServer(("127.0.0.1",0),api.Handler)
    worker=threading.Thread(target=server.serve_forever,daemon=True)
    worker.start()
    yield "http://127.0.0.1:"+str(server.server_address[1])
    server.shutdown()
    server.server_close()

def call(service,path,body=None,headers=None):
    h={"Authorization":"Bearer "+api.TOKEN}
    if headers:h.update(headers)
    try:
        r=urllib.request.urlopen(urllib.request.Request(service+path,data=body,headers=h),timeout=5)
        return r.status,json.load(r)
    except urllib.error.HTTPError as error:return error.code,json.load(error)

def test_authentication(service):
    assert call(service,"/health",headers={"Authorization":"bad"})[0]==403
    assert call(service,"/health",headers={"Origin":"http://external.example"})[0]==403
    assert call(service,"/health")[0]==200

def test_invalid_upload(service):
    assert call(service,"/jobs",body=b"broken")[0]==400
    assert not api.lock.locked()

def test_unknown_job(service):
    assert call(service,"/jobs/../file")[0]==404
    assert call(service,"/jobs/"+"a"*32)[0]==404

def test_streamed_schema(service):
    work=api.cfg.jobs/("a"*32);work.mkdir()
    (work/"app_schema.json").write_text('{"test":"stream"}')
    assert call(service,"/jobs/"+work.name+"/schema")== (200,{"test":"stream"})

def test_interrupted_job(service):
    work=api.cfg.jobs/("a"*32);work.mkdir()
    (work/"progress.json").write_text('{"stage":"jadx","pid":2147483647}')
    assert call(service,"/jobs/"+work.name)[1]["stage"]=="failed"
