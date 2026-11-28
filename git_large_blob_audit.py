"""Report large Git blobs reachable from local refs without changing them."""
from __future__ import annotations
import argparse, json, os, re, subprocess, sys
from pathlib import Path
from typing import Any

_OID = re.compile(rb"^[0-9a-f]{40}$|^[0-9a-f]{64}$")
class GitError(RuntimeError): pass

def _run(repo: str, args: list[str], *, data: bytes | None = None) -> bytes:
    env=os.environ.copy(); env["GIT_OPTIONAL_LOCKS"]="0"
    p=subprocess.run(["git","-C",repo,*args],input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,check=False)
    if p.returncode:
        msg=p.stderr.decode(errors="replace").strip()
        raise GitError(msg or f"git {' '.join(args)} failed ({p.returncode})")
    return p.stdout

def _reachable_paths(repo: str) -> tuple[str, dict[str,str]]:
    root=_run(repo,["rev-parse","--show-toplevel"]).decode(errors="replace").strip()
    data=_run(root,["rev-list","--objects","-z","--all"])
    paths: dict[bytes,str]={}; current: bytes | None=None
    for token in data.split(b"\0"):
        if not token: continue
        if _OID.fullmatch(token):
            current=token
        elif token.startswith(b"path=") and current is not None:
            paths.setdefault(current,os.fsdecode(token[5:]))
    return os.path.normpath(root),{oid.decode("ascii"):path for oid,path in paths.items()}

def audit(repository: str | os.PathLike[str], threshold: int=10*1024*1024, limit: int=100) -> dict[str,Any]:
    if threshold < 0: raise ValueError("threshold must be zero or greater")
    if limit < 1: raise ValueError("limit must be at least one")
    repo=os.path.abspath(os.fspath(repository))
    root,paths=_reachable_paths(repo)
    raw=_run(root,["rev-list","--objects","--no-object-names","--all"])
    oids=list(dict.fromkeys(line.strip() for line in raw.splitlines() if _OID.fullmatch(line.strip())))
    if not oids: return {"repository":root,"threshold_bytes":threshold,"scanned_blobs":0,"matches":[],"truncated":False}
    batch=_run(root,["cat-file","--batch-check=%(objectname) %(objecttype) %(objectsize)"],data=b"".join(oid+b"\n" for oid in oids))
    matches=[]; scanned=0
    for line in batch.splitlines():
        fields=line.split()
        if len(fields)!=3 or fields[1]!=b"blob": continue
        scanned+=1; oid=fields[0].decode("ascii"); size=int(fields[2])
        if size>=threshold:
            matches.append({"object":oid,"size_bytes":size,"path":paths.get(oid)})
    matches.sort(key=lambda item:(-item["size_bytes"],item["path"] or "",item["object"]))
    return {"repository":root,"threshold_bytes":threshold,"scanned_blobs":scanned,"matches":matches[:limit],"truncated":len(matches)>limit}

def main(argv: list[str] | None=None) -> int:
    p=argparse.ArgumentParser(description="Find large blobs reachable from local Git refs; read-only.")
    p.add_argument("repository",help="path inside a local Git repository")
    p.add_argument("--threshold",type=int,default=10*1024*1024,metavar="BYTES",help="minimum blob size, inclusive (default: 10485760)")
    p.add_argument("--limit",type=int,default=100,help="maximum matches to print (default: 100)")
    p.add_argument("--format",choices=("text","json"),default="text")
    a=p.parse_args(argv)
    if a.threshold<0 or a.limit<1: p.error("--threshold must be >= 0 and --limit must be >= 1")
    try: report=audit(a.repository,a.threshold,a.limit)
    except (GitError,OSError,ValueError) as e:
        print(f"error: {e}",file=sys.stderr); return 2
    if a.format=="json": print(json.dumps(report,ensure_ascii=True,indent=2))
    else:
        print(f"scanned blobs: {report['scanned_blobs']}; threshold: {report['threshold_bytes']} bytes")
        for item in report["matches"]:
            print(f"{item['size_bytes']:>12} bytes  {item['object']}  {item['path'] or '(path unavailable)'}")
        if not report["matches"]: print("no matching blobs")
        if report["truncated"]: print(f"results limited to {a.limit}; raise --limit to show more")
    return 0
if __name__=="__main__": raise SystemExit(main())
