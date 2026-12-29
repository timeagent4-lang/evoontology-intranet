"""Offline smoke test. Default mode only uses temporary state and loopback."""
import argparse
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
from contextlib import contextmanager
from urllib import request, error
import gateway as g
from waitress import create_server

if not __debug__:
    raise SystemExit("Run without -O")

class Client:
    def __init__(self, base, home, ca=None):
        self.base = base
        self.keys = {r:(home / (r + ".key")).read_text().strip() for r in g.ROLES}
        import ssl
        self.opener = request.build_opener(request.ProxyHandler({}), NoRedirect(),
                request.HTTPSHandler(context=ssl.create_default_context(cafile=ca)))
        self.calls = set()
    def http(self, role, message=None, path="/mcp", headers=None, status=200):
        h = {"Content-Type":g.JSON, "Accept":"application/json, text/event-stream"}
        if role == "viewer":
            h["Authorization"] = "Basic " + g.base64.b64encode(("viewer:" + self.keys[role]).encode()).decode()
        elif role:
            h["Authorization"] = "Bearer " + self.keys[role]
        h.update(headers or {})
        req = request.Request(self.base+path, None if message is None else g.encode(message), h)
        try:
            res = self.opener.open(req, timeout=45)
        except error.HTTPError as e:
            res = e
        with res:
            data = res.read()
            assert res.status == status,(path,res.status,data[:120])
            return data
    def rpc(self, role, method, **params):
        data = json.loads(self.http(role,dict(jsonrpc="2.0",id=12,method=method,params=params)))
        assert data["id"] == 12 and "result" in data, data.get("error")
        return data["result"]
    def tool(self, name, credential="admin", **args):
        result = self.rpc(credential,"tools/call",name=name,arguments=args)
        text = result["content"][0]["text"]
        assert not result.get("isError"), (name,text[:220])
        self.calls.add(name)
        return json.loads(text)

class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None

@contextmanager
def test_server(home):
    g.init(home)
    assert not list((home/"workspace").iterdir())
    app = g.Gateway(home, 0)
    srv = create_server(app,host="127.0.0.1",port=0,threads=2,max_request_body_size=g.MAX_BODY)
    host = "127.0.0.1:"+str(srv.effective_port)
    app.hosts = {host}
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    try:
        yield Client("http://" + host, home)
    finally:
        srv.task_dispatcher.shutdown()
        srv.close()

def handshake(c):
    assert json.loads(c.http(None,path="/healthz"))["status"]=="ok"
    c.http(None,path="/mcp",status=401)
    c.http(None,path="/explorer",status=401)
    c.http("reader",status=405)
    c.http("reader",{},headers={"Origin":"https://invalid.example"},status=403)
    for role,n in [("reader",2),("admin",29)]:
        resp = c.rpc(role,"initialize",protocolVersion="2025-11-25",capabilities={},clientInfo={"name":"check","version":"1"})
        assert resp["protocolVersion"]=="2025-11-25"
        c.http(role,dict(jsonrpc="2.0",method="notifications/initialized"),status=202)
        assert len(c.rpc(role,"tools/list")["tools"]) == n
    forbidden = json.loads(c.http("reader",dict(jsonrpc="2.0",id=1,method="tools/call",params={"name":"set_active_version","arguments":{}})))
    assert forbidden["error"]["code"]==-32602
    assert c.rpc("reader","tools/call",name="resolve_semantics",arguments={"workspace":"/other","mentions":["a"]})["isError"]
    assert c.rpc("admin","tools/call",name="list_versions",arguments={"workspace":"/other"})["isError"]
    print("PASS handshake, authentication, origin, fixed workspace, reader=2 admin=29")

def published(c):
    assert c.tool("validate_semantics")["passed"]
    assert c.tool("list_versions")["active_version"]=="test_v0"
    assert c.tool("browse_semantics", "reader",query="虚拟温度")["status"]=="ok"
    data = c.tool("resolve_semantics","reader",mentions=["虚拟温度"])
    assert "workspace" not in data
    row = data["results"][0]
    assert row["term"]["id"]=="demo0" and row["mappings"][0]["id"]=="field0"
    assert c.rpc("reader","resources/read",uri="evo-semantic://session-manifest")["contents"]
    assert b"local-neighborhood-v1" in c.http("viewer",path="/explorer")
    print("PASS synthetic lookup, manifest, bounded active explorer")

def sandbox(c,home):
    handshake(c)
    c.http("viewer",path="/explorer",status=409)
    assert c.tool("list_versions")["versions"]==[]
    db = home / "sqlite" / "synthetic.sqlite"
    conn = sqlite3.connect(db)
    conn.executescript("create table demo(sensor text, value real);insert into demo values('demo0',123.45);")
    conn.close()
    project = dict(schema_version=1,mode="rolling_trajectory",workload_source="synthetic",evaluation={"type":"external_evaluator"},boundary={"strategy":"rolling_trajectory"})
    project["data_source"] = {"type":"sqlite","path":str(db)}
    c.tool("configure_ontology_project",project=project)
    work = c.tool("prepare_ontology_workload",questions=["虚拟温度是多少？"])
    records = dict(terms=[],mappings=[],evidence=[],constraints=[],relations=[])
    for i in range(155):
        records["terms"].append(dict(id=f"demo{i}",type="metric",name=f"虚拟温度{i}" if i else "虚拟温度"))
        records["mappings"].append(dict(id=f"field{i}",term_id=f"demo{i}",table="demo",column="value",semantic_filter=f"sensor='demo{i}'"))
    c.tool("save_version",version="test_v0",records=records)
    assert c.tool("validate_semantics",version="test_v0")["passed"]
    c.tool("annotate_ontology_version",version="test_v0",summary="临时联通检查",limitations=["仅合成样例"],links=[])
    pub = c.tool("publish_ontology_build",version="test_v0")
    assert pub["status"]=="published" and pub["presentation"]["status"]=="ok"
    assert not pub["presentation"]["opened_in_browser"]
    print("PASS empty workspace, synthetic build, validate, annotate, publish and render")
    published(c)
    assert c.tool("visualize_ontology")["status"]=="ok"
    task = c.tool("start_ontology_task",question_id=work["questions"][0]["id"])["task_id"]
    c.tool("resolve_ontology_task",task_id=task,mentions=["虚拟温度"])
    c.tool("record_ontology_task_event",task_id=task,tool="synthetic_read",arguments={},result={"unit":"demo"},event_id="demo0")
    response = c.tool("execute_ontology_query",task_id=task,query="SELECT value FROM demo WHERE sensor='demo0'",event_id="demo1")
    assert response["result"]["rows"]==[[123.45]],response
    c.tool("finish_ontology_task", task_id=task, final_answer="合成数据 123.45")
    assert c.tool("ontology_workflow_status")["completed_tasks"]==1
    c.tool("evolution_status")
    c.tool("start_evolution_run",parent_version="test_v0",profile="quick",max_rounds=1)
    assert c.tool("begin_evolution_round",hypothesis="integration check",candidate_version="trial_v1")["round"]==1
    assert c.tool("evolution_run_status")["run"]["current_candidate"]=="trial_v1"
    print("PASS synthetic SQLite query 123.45, task trajectory, start evolution and open round")
    c.tool("resume_evolution_run")
    c.tool("confirm_trajectory_sources",sources=[{"path":"synthetic","scope":"test","purpose":"smoke"}])
    c.tool("record_evolution_round",decision="reject",notes="test branch")
    c.tool("extend_evolution_budget",max_rounds=2)
    c.tool("begin_evolution_round",hypothesis="synthetic alias",candidate_version="trial_v2")
    records["terms"][0]["aliases"]=["模拟读数"]
    c.tool("save_version",version="trial_v2",records=records)
    gate=dict(protocol="ground_truth",case_ids=["synthetic"],parent_scores=[0],candidate_scores=[1],unacceptable_regressions=False)
    c.tool("record_evolution_evaluation",subject="trial_v2",role="candidate",result={"metrics":{"ex":1},"gate_input":gate})
    assert c.tool("accept_evolution",new_version="ontology_v1")["accepted_version"]=="ontology_v1"
    assert c.tool("finalize_evolution_run")["status"]=="accepted"
    c.tool("set_active_version",version="test_v0")
    c.tool("start_evolution_run",parent_version="test_v0",max_rounds=1)
    c.tool("mark_evolution_incomplete",reason="user_interrupted")
    print("PASS simulated gate, approval, rollback and interruption (test values only)")

if __name__=="__main__":
    os.umask(0o077)
    p = argparse.ArgumentParser()
    p.add_argument("--live",type=Path,help="Existing state directory; non-mutating checks only")
    p.add_argument("--port",type=int,default=8765)
    p.add_argument("--origin",help="HTTPS base URL for direct TLS")
    p.add_argument("--ca",help="Intranet CA bundle")
    opts=p.parse_args()
    if opts.live:
        if opts.origin and not opts.origin.startswith("https://"):
            p.error("Use HTTPS")
        client=Client(opts.origin or "http://127.0.0.1:"+str(opts.port),opts.live,opts.ca)
        handshake(client)
        print("Active:",client.tool("list_versions")["active_version"])
    else:
        with tempfile.TemporaryDirectory() as temp:
            with test_server(Path(temp)/"empty") as c:
                sandbox(c,Path(temp)/"empty")
                assert len(c.calls)==29, set(g.catalog(True))-c.calls
                print("Distinct tools exercised:",len(c.calls))
