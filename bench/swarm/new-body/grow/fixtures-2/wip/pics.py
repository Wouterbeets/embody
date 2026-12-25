from bench import *
import overhead
for L in map(int,sys.argv[1:]):
    s=Scene("OpenCabinet",L); h=door_info(s); c=np.mean([k["p"] for k in h],0); s.d.qpos[s.bq:s.bq+2]+=50; mujoco.mj_forward(s.m,s.d)
    f=overhead.Frame(*c[:2],h[0]["yaw"]); s.picture(f"/tmp/k{L}.png",eye=f.world((0.0,-1.7,1.35))-0*c,at=c) if False else None
    r=mujoco.Renderer(s.m,480,640); cam=mujoco.MjvCamera(); cam.lookat[:]=f.world((0,0,1.15)); cam.distance=1.9; cam.azimuth=math.degrees(f.yaw); cam.elevation=8; r.update_scene(s.d,cam)
    from PIL import Image; Image.fromarray(r.render()).save(f"/tmp/k{L}.png")
