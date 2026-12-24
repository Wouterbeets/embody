"""One pass for colour and depth, at twice the size and averaged down (looks like the live camera's 4x multisampling), drawing only what is in view."""
import mujoco, numpy as np
def shrink(m, most=1024):
    """Halve textures larger than anything a 320x240 picture can show, in place: the renderer copies them all, and four kitchens must fit in 16 GB."""
    for t in range(m.ntex):
        while m.tex_type[t] == 0 and max(m.tex_width[t], m.tex_height[t]) > most and m.tex_width[t] % 2 == 0 and m.tex_height[t] % 2 == 0:
            a, h, w, c = int(m.tex_adr[t]), int(m.tex_height[t]), int(m.tex_width[t]), int(m.tex_nchannel[t])
            x = m.tex_data[a:a + h * w * c].reshape(h, w, c)
            y = ((x[::2, ::2].astype(np.uint16) + x[1::2, ::2] + x[::2, 1::2] + x[1::2, 1::2] + 2) >> 2).astype(np.uint8)
            m.tex_data[a:a + y.size] = y.ravel()
            m.tex_height[t], m.tex_width[t] = h // 2, w // 2


class Draw:
    def __init__(s, m, w, h, up=2):
        m.vis.quality.offsamples, m.vis.quality.shadowsize = 0, 256
        m.vis.global_.offwidth, m.vis.global_.offheight = max(m.vis.global_.offwidth, w*up), max(m.vis.global_.offheight, h*up)
        s.m, s.w, s.h, s.up = m, w, h, up
        shrink(m)
        s.r = mujoco.Renderer(m, h*up, w*up)
        for f in (mujoco.mjtRndFlag.mjRND_SHADOW, mujoco.mjtRndFlag.mjRND_REFLECTION): s.r.scene.flags[f] = 0
        s.opt = mujoco.MjvOption(); s.opt.geomgroup[0] = 0
        s.group = m.geom_group.copy()
        s.plane = m.geom_type == mujoco.mjtGeom.mjGEOM_PLANE
    def __call__(s, d, R, p, fovy, hide=None, size=None):
        m, r = s.m, s.r
        s.w, s.h = size or (s.w, s.h)                                      # any size up to the one it was made for
        q = (d.geom_xpos - p) @ R
        t = np.tan(np.radians(fovy)/2); a = s.w/s.h
        rb = m.geom_rbound
        out = np.zeros(len(q), bool)
        for ax, k in ((0, t*a), (1, t)):
            n = np.sqrt(1+k*k)
            out |= (np.abs(q[:, ax]) + k*q[:, 2])/n > rb
        out |= q[:, 2] > rb
        out &= ~s.plane
        if hide is not None: out |= hide
        m.geom_group[:] = np.where(out, 0, s.group)
        keep = d.cam_xpos[0].copy(), d.cam_xmat[0].copy(), float(m.cam_fovy[0])
        d.cam_xpos[0], d.cam_xmat[0], m.cam_fovy[0] = p, R.ravel(), fovy
        r.update_scene(d, camera=0, scene_option=s.opt)
        d.cam_xpos[0], d.cam_xmat[0], m.cam_fovy[0] = keep
        m.geom_group[:] = s.group
        r._gl_context.make_current(); r._mjr_context.readDepthMap = mujoco.mjtDepthMap.mjDEPTH_ZEROFAR
        W, H = s.w*s.up, s.h*s.up
        box, rgb, z = mujoco.MjrRect(0, 0, W, H), np.zeros((H, W, 3), np.uint8), np.zeros((H, W), np.float32)
        mujoco.mjr_render(box, r.scene, r._mjr_context); mujoco.mjr_readPixels(rgb, z, box, r._mjr_context)
        n, f = m.vis.map.znear*m.stat.extent, m.vis.map.zfar*m.stat.extent
        z = (n*f/(n + z*(f-n)))[::-1]
        rgb = rgb[::-1]
        if s.up > 1:
            rgb = ((rgb[::2, ::2].astype(np.uint16) + rgb[1::2, ::2] + rgb[::2, 1::2] + rgb[1::2, 1::2] + 2) >> 2).astype(np.uint8)
        return rgb, z

    def close(s):
        s.r.close()
