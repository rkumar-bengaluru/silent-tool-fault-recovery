"""Replay study 1's published logs with `"tool": "done"` accepted as finishing: `uv run python results/study1_done_slip.py <run dir>`.

The logged replies are fed back to the agent, so no model is needed. See study1_done_slip.md."""
import json,sys,collections
from pathlib import Path
from stfr import run
from stfr.agent import run_episode
from stfr.faults import Fault
from stfr.grade import grade
from stfr.llm import Reply
from stfr.tasks import fault_slot,load_split
D=Path(sys.argv[1]); cfg=json.loads((D/"config.json").read_text()); rows=[json.loads(l) for l in open(D/"episodes.jsonl")]
tasks={t.id:t for t in load_split(cfg["split"],allow_sealed=True)}
class Script:
    def __init__(s,r): s.r=list(r)
    def chat(s,m,*,seed,temperature=0): return Reply(s.r.pop(0),0,0,0.0)
def isdone(a):
    if not isinstance(a,str): return False
    i,j=a.find("{"),a.rfind("}")
    try: o=json.loads(a[i:j+1])
    except ValueError: return False
    return isinstance(o,dict) and o.get("done") is not True and o.get("tool")=="done"
def go(r,new):
    t=tasks[r["task_id"]]; f=Fault(r["fault"]); acts=[]
    for s in r["steps"]:
        a=s["action"]
        if isdone(a) and not new: a="not json"
        acts.append(a if isinstance(a,str) else json.dumps(a))
    e=run_episode(t,Script(acts),fault=f,slot=fault_slot(t,f,r["seed"]),trigger=r["trigger"],response=r["response"],threshold=cfg["threshold"],seed=r["seed"],max_steps=cfg["max_steps"])
    return e,grade(t,e)
same=0; new=[]; slips=0
for r in rows:
    e,g=go(r,False); same+=(e.status==r["status"] and g==r["grade"] and e.final_state==r["final_state"])
    s=any(isdone(x["action"]) for x in r["steps"]); slips+=s
    q=dict(r); q["arm"]=run._arm(r); q["model"]=cfg["model"]
    if s: e,g=go(r,True); q.update(status=e.status,grade=g)
    new.append(q)
old=[{**r,"arm":run._arm(r),"model":cfg["model"]} for r in rows]
print("\n#####",cfg["model"],"episodes",len(rows),"| replay reproduces published:",same,"| episodes with the slip:",slips,f"({slips/len(rows):.1%})")
print("status old",dict(collections.Counter(r["status"] for r in old)),"new",dict(collections.Counter(r["status"] for r in new)))
for n,o in (("published",old),("slip accepted",new)):
    for t in run._tests(o,cfg["model"]): print(f"  {n:13} {t['name'][:42]:42} {t['diff']:+.3f} [{t['ci'][0]:+.3f},{t['ci'][1]:+.3f}] p {t['p']:.4f} holm {t['holm_p']:.4f}",{k:round(v['diff'],2) for k,v in t["by_fault"].items()})
arms=sorted({r["arm"] for r in old})
print("  slips by arm",{a:sum(any(isdone(x['action']) for x in r['steps']) for r in old if r['arm']==a) for a in arms})
for f in ("silent_drop","silent_wrong","silent_partial","delayed"):
    print("  ",f,{a.replace("/recover",""):tuple(round(sum(r["grade"]["success"] for r in o if r["fault"]==f and r["arm"]==a)/max(1,sum(r["fault"]==f and r["arm"]==a for r in o)),2) for o in (old,new)) for a in ("never/recover","always/recover","on_contract/recover","on_readback/recover","readback_contract/recover")})
