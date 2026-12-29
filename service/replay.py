"""Read-only baseline. Run on the server after the first version is published."""
import argparse
import json
import os
from pathlib import Path
from check import Client

def replay(source, client, output, group):
    cases = json.loads(source.read_text("utf-8-sig"))
    if len(cases)!=140 or len({x["id"] for x in cases})!=140 or any(
            set(x)!={"id","group","question"} for x in cases):
        raise ValueError("Expected 140 unique question IDs with only id, group, question")
    client.rpc("admin","initialize",protocolVersion="2025-11-25",capabilities={},clientInfo={"name":"replay","version":"1"})
    client.http("admin",dict(jsonrpc="2.0",method="notifications/initialized"),status=202)
    active = client.tool("list_versions")["active_version"]
    if not active:
        raise SystemExit("Publish a version before replay.")
    done=0
    with output.open("x",encoding="utf8") as log:
        for item in cases:
            if group and item["group"] != group:
                continue
            result = client.tool("resolve_semantics",mentions=[item["question"]],version=active)
            log.write(json.dumps(dict(**item,version=active,results=result.get("results",[])),ensure_ascii=False)+"\n")
            log.flush()
            done+=1
    print("Version",active,"replayed",done,"questions. No scoring or training.")
if __name__=="__main__":
    os.umask(0o077)
    p=argparse.ArgumentParser()
    p.add_argument("--state",type=Path,required=True)
    p.add_argument("--questions",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--group",choices=["legacy","validation","transfer","novel","guard"])
    p.add_argument("--origin")
    p.add_argument("--ca")
    args=p.parse_args()
    if args.origin and not args.origin.startswith("https://"):
        p.error("Use HTTPS")
    client=Client(args.origin or "http://127.0.0.1:8765",args.state,args.ca)
    replay(args.questions,client,args.out,args.group)
