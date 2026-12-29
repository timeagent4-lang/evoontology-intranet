"""Intranet adapter for EvoOntology 379f611. No changes to upstream files."""
import argparse
import base64
import copy
import hmac
import json
import os
from pathlib import Path
import secrets
import sys
import threading
from datetime import datetime
from http import HTTPStatus

BASE = Path(__file__).resolve().parent
sys.path[:0] = [str(BASE / "official")] + [str(p) for p in (BASE / "lib").glob("*.whl")]
import fastjsonschema
from waitress import serve
from evoontology.runtime.mcp_server import SemanticMCPServer
from evoontology.runtime.tools import TOOLS, OPERATIONS
from evoontology.visualization import renderer
from evoontology.ontology.store import SemanticStore
from evoontology.workspace import validate_path_component
from ui.adapt import patch

PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26")
MAX_BODY = 32 * 1024 * 1024
ROLES = ("reader", "admin", "viewer")
JSON = "application/json"
def encode(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()

def init(home):
    if home.exists():
        raise SystemExit("Refusing to overwrite an existing state directory.")
    home.mkdir(mode=0o700, parents=True)
    (home / "workspace").mkdir()
    (home / "sqlite").mkdir()
    for role in ROLES:
        fd = os.open(home / (role + ".key"),os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"w",encoding="ascii") as key:
            key.write(secrets.token_urlsafe(36) + "\n")
    print("Initialized empty workspace", home, "(no keys printed)")

def explorer(ws):
    # Build just the active version; never send candidate versions to the viewer.
    version = SemanticStore.active_version(ws)
    store = renderer.load_ontology(ws, version)
    content = renderer.build_content_elements(store)
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    payload = {
        "meta": dict(initial_version=version, active_version=version, versions=[version], generated_at=now),
        "versions": {version: {
            "meta": dict(version=version, active=True, counts=store.counts(),
                         warnings=content["warnings"], generated_at=now),
            "content": {key: content[key] for key in ("nodes", "edges")},
            "schema": renderer.build_schema_view(), "tools": renderer.build_tool_view(store),
            "experience": renderer.build_experience(ws, version),
        }},
    }
    return patch(renderer.render_html(payload)).encode()

def tool_error(msg):
    return {"content": [{"type": "text", "text": msg}], "isError": True}

def catalog(admin):
    entries = {}
    for tool in copy.deepcopy(TOOLS + OPERATIONS if admin else TOOLS):
        schema = tool["inputSchema"]
        for field in (["workspace"] if admin else ["workspace", "version"]):
            schema["properties"].pop(field, None)
            if field in schema.get("required", []):
                schema["required"].remove(field)
        if not schema.get("required"):
            schema.pop("required", None)
        schema["additionalProperties"] = False
        if "open_browser" in schema["properties"]:
            tool["description"] += " On this server, no browser is started. Use /explorer for the active version."
        entries[tool["name"]] = (tool, fastjsonschema.compile(schema, use_default=False))
    return entries

class Gateway:
    def __init__(self, home, port, origin=""):
        self.ws = home / "workspace"
        self.sqlite = (home / "sqlite").resolve()
        self.lock = threading.Lock()
        self.catalogs = {role: catalog(role == "admin") for role in ("reader", "admin")}
        self.keys = {}
        for role in ROLES:
            path = home / (role + ".key")
            if os.name == "posix" and path.stat().st_mode & 0o077:
                raise ValueError("Require chmod 600 on key files")
            self.keys[role] = path.read_text(encoding="ascii").strip()
        if len(set(self.keys.values())) != len(ROLES) or min(map(len,self.keys.values())) < 32:
            raise ValueError("Require unique strong keys")
        self.hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        self.origins = {"http://" + host for host in self.hosts}
        if origin:
            from urllib.parse import urlsplit
            url = urlsplit(origin)
            if url.scheme != "https" or not url.hostname or url.username or origin != "https://" + url.netloc:
                raise ValueError("Use an exact https://host[:port] origin, without a trailing slash")
            self.hosts.add(url.netloc)
            self.origins.add(origin)
        self.backend = SemanticMCPServer(str(self.ws))

    def tool(self, role, params):
        name = params.get("name")
        entry = self.catalogs[role].get(name)
        if not entry:
            raise KeyError("Tool not available")
        args = params.get("arguments", {})
        try:
            entry[1](args)
        except fastjsonschema.JsonSchemaException as exc:
            return tool_error("Invalid tool arguments at " + exc.name + " (" + str(exc.rule) + ")")
        args = dict(args, workspace=str(self.ws))
        for field in ("version", "parent_version", "candidate_version", "new_version", "run_id", "task_id"):
            if args.get(field):
                validate_path_component(args[field], label=field)
        if name in {"visualize_ontology", "finalize_evolution_run", "publish_ontology_build"}:
            args.update(open_browser=False, presentation="external")
        if name == "save_version":
            if (self.ws / "versions" / args["version"]).exists():
                return tool_error("Version exists. Save under a new version ID.")
        if name == "set_active_version":
            from evoontology.validate import validate
            if not validate(str(self.ws), version=args["version"]).get("passed"):
                return tool_error("Version failed validation.")
        if name == "execute_ontology_query":
            task = json.loads((self.ws / "tasks" / (args["task_id"] + ".json")).read_text("utf8"))
            src = task["data_source"]
            db = Path(str(src.get("path", "") if isinstance(src, dict) else src))
            if not (db.is_absolute() and db.resolve().is_relative_to(self.sqlite)
                    and db.is_file() and db.suffix in {".sqlite", ".db", ".sqlite3"}):
                return tool_error("SQLite replay requires a local file in the designated sqlite directory. Use host tools for other sources.")
        out = self.backend.dispatch("tools/call", {"name": name, "arguments": args})
        if role == "reader":
            if out["isError"]:
                return tool_error("Semantic lookup unavailable. Check the active version.")
            data = json.loads(out["content"][0]["text"])
            data.pop("workspace", None)
            out["content"][0]["text"] = encode(data).decode()
        return out

    def dispatch(self, role, method, params):
        if method == "initialize":
            ver = params.get("protocolVersion")
            return self.backend.dispatch(method, {"protocolVersion": ver if ver in PROTOCOLS else PROTOCOLS[0]})
        if method == "tools/list":
            return {"tools": [item[0] for item in self.catalogs[role].values()]}
        if method == "tools/call":
            return self.tool(role, params)
        if method in {"ping","resources/list","resources/read","resources/templates/list"}:
            return self.backend.dispatch(method, params)
        raise KeyError("Unknown method")

    def __call__(self, env, start):
        def send(status, body=b"", extra=(), kind=JSON):
            if not isinstance(body, bytes):
                body = encode(body)
            headers = [("Content-Type",kind), ("Content-Length",str(len(body))),
                       ("Cache-Control","no-store"), ("X-Content-Type-Options","nosniff"),
                       ("Referrer-Policy","no-referrer"), ("X-Frame-Options","DENY")]
            start(f"{status} {HTTPStatus(status).phrase}", headers + list(extra))
            return [body]
        path, verb = env["PATH_INFO"], env["REQUEST_METHOD"]
        if env.get("HTTP_HOST") not in self.hosts or ("HTTP_ORIGIN" in env and env["HTTP_ORIGIN"] not in self.origins):
            return send(403)
        if path == "/healthz" and verb == "GET":
            return send(200, {"status":"ok"})
        auth = env.get("HTTP_AUTHORIZATION","").encode("latin1")
        if path in ("/", "/explorer"):
            expected = b"Basic " + base64.b64encode(("viewer:" + self.keys["viewer"]).encode())
            if not hmac.compare_digest(auth, expected):
                return send(401, extra=[("WWW-Authenticate",'Basic realm="EvoOntology"')])
            if verb != "GET":
                return send(405, extra=[("Allow","GET")])
            with self.lock:
                if not (self.ws / "active.json").is_file():
                    return send(409, {"error":"No published ontology"})
                html = explorer(self.ws)
            csp = "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data: blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
            return send(200, html, [("Content-Security-Policy",csp)], "text/html; charset=utf-8")
        if path != "/mcp":
            return send(404)
        role = next((r for r in self.catalogs if hmac.compare_digest(auth, ("Bearer " + self.keys[r]).encode())), None)
        if not role:
            return send(401, extra=[("WWW-Authenticate",'Bearer realm="EvoOntology"')])
        if verb != "POST":
            return send(405, extra=[("Allow","POST")])
        if env.get("HTTP_MCP_PROTOCOL_VERSION", "2025-03-26") not in PROTOCOLS:
            return send(400)
        if env.get("CONTENT_TYPE","").partition(";")[0].strip().lower() != JSON:
            return send(415)
        length = env.get("CONTENT_LENGTH") or ""
        if length and (not length.isdecimal() or len(length)>12 or int(length) > MAX_BODY):
            return send(413)
        req_id = None
        def error(code, msg, status=200):
            return send(status, {"jsonrpc":"2.0","id":req_id,"error":{"code":code,"message":msg}})
        try:
            raw = env["wsgi.input"].read(MAX_BODY + 1)
            if len(raw)>MAX_BODY:
                return send(413)
            req = json.loads(raw.decode("utf8"))
        except (ValueError, RecursionError):
            return error(-32700,"Parse error",400)
        if not isinstance(req,dict) or req.get("jsonrpc") != "2.0":
            return error(-32600,"Invalid request",400)
        if "method" not in req and "id" in req and ("error" in req or "result" in req):
            return send(202)
        method, params = req.get("method"), req.get("params",{})
        if not isinstance(method,str) or not isinstance(params,dict):
            return error(-32600,"Invalid request",400)
        if "id" not in req:
            return send(202)
        if type(req["id"]) not in (str,int):
            return error(-32600,"Invalid ID",400)
        req_id = req["id"]
        try:
            with self.lock:
                result = self.dispatch(role, method, params)
            return send(200, {"jsonrpc":"2.0","id":req_id,"result":result})
        except KeyError:
            return error(-32602 if method == "tools/call" else -32601, "Unknown tool or method")
        except (TypeError,ValueError,FileNotFoundError):
            return error(-32602, "Invalid parameters or missing object")
        except Exception:
            return error(-32603, "Operation failed")

def serve_tls(app, args):
    import ipaddress
    from gunicorn.app.base import BaseApplication
    addr = ipaddress.IPv4Address(args.tls_ip)
    if addr.is_unspecified or addr.is_multicast or addr.is_global:
        raise SystemExit("Choose a specific intranet IPv4 address.")
    if not (args.origin and args.cert and args.key):
        raise SystemExit("TLS requires --origin --cert --key")
    import ssl
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(args.cert, args.key)
    def context(config, factory):
        tls = factory()
        tls.minimum_version = ssl.TLSVersion.TLSv1_2
        return tls
    class Server(BaseApplication):
        def load_config(self):
            for k,v in dict(bind=f"{addr}:{args.port}", workers=1, worker_class="sync",
                            certfile=str(args.cert.resolve()),keyfile=str(args.key.resolve()),
                            ssl_context=context,timeout=120,umask=0o077,
                            control_socket_disable=True, forwarded_allow_ips="", limit_request_line=4096).items():
                self.cfg.set(k,v)
        def load(self):
            return app
    Server().run()

if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["init","serve"])
    parser.add_argument("--state", required=True, type=Path)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--origin", default="")
    parser.add_argument("--tls-ip")
    parser.add_argument("--cert",type=Path)
    parser.add_argument("--key",type=Path)
    args = parser.parse_args()
    home = args.state.expanduser().resolve()
    if args.action == "init":
        init(home)
    else:
        import fcntl
        lock = (home / "gateway.lock").open("a")
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        app = Gateway(home, args.port, args.origin)
        if args.tls_ip:
            serve_tls(app,args)
        elif args.cert or args.key:
            parser.error("provide --tls-ip to enable direct TLS")
        else:
            serve(app,host="127.0.0.1",port=args.port,threads=4,connection_limit=64,
                  max_request_body_size=MAX_BODY,channel_timeout=90,expose_tracebacks=False)
