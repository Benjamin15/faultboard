import asyncio, sys, json
from pathlib import Path
from faultboard import categories, rig, runner
from faultboard.manifest import load
async def main(path, n):
    c=categories.get("queue"); m=load(path); im=await rig.build_images(m)
    s=next(s for s in c.scenarios() if s.id=="courant-coupe")
    for i in range(n):
        r=await runner.run_once(c,m,im,s,Path(f"/tmp/cc/{m.id}-{i}"))
        print(m.id, {k:v for k,v in r.outcome.counts.items() if v}, round(r.outcome.recovery_s,2), flush=True)
asyncio.run(main(sys.argv[1], int(sys.argv[2])))
