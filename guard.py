"""Read-only Flagsmith release review. Approvals bind both snapshots."""
import argparse, hashlib, json, os, sys
from pathlib import Path
from http.client import HTTPException
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
URL = "https://edge.api.flagsmith.com/api/v1/flags/"
def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)
def unique(pairs):
    out={}
    for k,v in pairs:
        if k in out: raise ValueError("duplicate JSON key")
        out[k]=v
    return out
def parse(s): return json.loads(s,object_pairs_hook=unique)
def digest(x): return hashlib.sha256(canonical(x).encode()).hexdigest()
def states(rows):
    if not isinstance(rows,list): raise ValueError("expected Flagsmith flag array")
    out={}
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get("feature"),dict): raise ValueError("bad flag")
        name=row["feature"].get("name")
        if not isinstance(name,str) or not name.strip() or name in out or type(row.get("enabled")) is not bool or "feature_state_value" not in row: raise ValueError("invalid flag")
        out[name]={"enabled":row["enabled"],"value":row["feature_state_value"]}
    canonical(out)
    return out
def plan(before,after):
    for x in (before,after):
        if not isinstance(x,dict) or set(x)!={"environment","flags"} or not isinstance(x["environment"],str) or not x["environment"].strip(): raise ValueError("invalid snapshot")
    a,b=states(before["flags"]),states(after["flags"])
    changes=[{"flag":n,"before_hash":digest(a.get(n)),"after_hash":digest(b.get(n)),"kind":"added" if n not in a else "removed" if n not in b else "changed"} for n in sorted(a.keys()|b.keys()) if canonical(a.get(n))!=canonical(b.get(n))]
    body={"source":before["environment"],"target":after["environment"],"source_hash":digest(a),"target_hash":digest(b),"changes":changes}
    return {**body,"plan_id":digest(body)}
def review(before,after,approval=None):
    p=plan(before,after)
    approved=isinstance(approval,dict) and set(approval)=={"approved_plan_id"} and approval["approved_plan_id"]==p["plan_id"]
    return {**p,"decision":"no_drift" if not p["changes"] else "approved" if approved else "review_required"}
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): raise ValueError("redirect refused")
def snapshot(label,key,local_port=None):
    if not label.strip() or not key: raise ValueError("environment and key required")
    if local_port is not None and (type(local_port) is not int or not 1 <= local_port <= 65535): raise ValueError("invalid local port")
    endpoint=URL if local_port is None else f"http://127.0.0.1:{local_port}/api/v1/flags/"
    req=Request(endpoint,headers={"X-Environment-Key":key,"Accept":"application/json"})
    handlers=[NoRedirect()]
    if local_port is not None: handlers.append(ProxyHandler({}))
    with build_opener(*handlers).open(req,timeout=15) as resp: raw=resp.read(2_000_001)
    if len(raw)>2_000_000: raise ValueError("response too large")
    rows=parse(raw); states(rows)
    return {"environment":label,"flags":rows}
def live_review(source,target,source_key,target_key,local_port=None,approved_plan_id=None):
    """Fetch fresh snapshots and review them without persisting flag values."""
    if source == target: raise ValueError("distinct environment labels required")
    if not source_key or not target_key or source_key == target_key: raise ValueError("distinct environment keys required")
    before=snapshot(source,source_key,local_port)
    after=snapshot(target,target_key,local_port)
    approval=None if approved_plan_id is None else {"approved_plan_id":approved_plan_id}
    return review(before,after,approval)
def read(path): return parse(Path(path).read_text(encoding="utf-8"))
def main():
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest="cmd",required=True)
    s=sub.add_parser("snapshot"); s.add_argument("environment"); s.add_argument("output"); s.add_argument("--key-env",default="FLAGSMITH_ENVIRONMENT_KEY"); s.add_argument("--local-port",type=int,help="Use an isolated loopback-only Flagsmith instance")
    r=sub.add_parser("review"); r.add_argument("before"); r.add_argument("after"); r.add_argument("--approval")
    a=sub.add_parser("approve"); a.add_argument("before"); a.add_argument("after"); a.add_argument("--plan-id",required=True); a.add_argument("output")
    l=sub.add_parser("live-review",help="Fetch both environments and evaluate a fresh plan without storing snapshots")
    l.add_argument("source"); l.add_argument("target"); l.add_argument("--source-key-env",default="FLAGSMITH_SOURCE_KEY"); l.add_argument("--target-key-env",default="FLAGSMITH_TARGET_KEY"); l.add_argument("--local-port",type=int); l.add_argument("--approved-plan-id")
    args=p.parse_args()
    try:
        if args.cmd=="snapshot":
            data=snapshot(args.environment,os.environ.get(args.key_env,""),args.local_port)
            with open(args.output,"x",encoding="utf-8",opener=lambda path,flags: os.open(path,flags,0o600)) as f: json.dump(data,f)
            print("Snapshot saved privately."); return 0
        if args.cmd=="live-review":
            result=live_review(args.source,args.target,os.environ.get(args.source_key_env,""),os.environ.get(args.target_key_env,""),args.local_port,args.approved_plan_id)
            print(json.dumps(result,indent=2)); return int(result["decision"]=="review_required")
        before,after=read(args.before),read(args.after)
        if args.cmd=="approve":
            q=plan(before,after)
            if args.plan_id!=q["plan_id"]: raise ValueError("stale plan")
            with open(args.output,"x",encoding="utf-8") as f: json.dump({"approved_plan_id":q["plan_id"]},f)
            print("Approval recorded for exact plan. No Flagsmith changes made."); return 0
        result=review(before,after,read(args.approval) if args.approval else None)
        print(json.dumps(result,indent=2)); return int(result["decision"]=="review_required")
    except (ValueError,TypeError,OSError,KeyError,HTTPException) as e:
        print("Invalid input or API failure: "+type(e).__name__,file=sys.stderr); return 2
if __name__=="__main__": raise SystemExit(main())
