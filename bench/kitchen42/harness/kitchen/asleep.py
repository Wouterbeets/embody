import run, time, json
from pathlib import Path
world,bridge,_,wl,cl=run._start_world_and_bridge(3,3,2700,'k3-asleep')
try:
    while world.poll() is None:
        if bridge.poll() is not None:
            raise RuntimeError('bridge stopped')
        time.sleep(1)
    if world.returncode: raise RuntimeError('world failed')
finally:
    run._stop_procs(bridge,world)
    wl.close(); cl.close()
    run._write_summary(dict(source='k2-gen-opus56-20261222T1311Z/final_save/body_r019',layout=3,style=3,seed=42,mind_visits=0,world_rc=world.returncode,live=run.read_world_live()))
