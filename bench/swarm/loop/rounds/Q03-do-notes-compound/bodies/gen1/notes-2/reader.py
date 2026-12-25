import numpy as np

NAMES = [a + b for a in ('l_', 'r_') for b in ('hip_yaw', 'hip_roll', 'hip_pitch', 'knee', 'ankle_pitch', 'ankle_roll')]


def read(s):
    try:
        if 'x' in s:
            return dict(t=s['t'] / 500., p=np.array([s['x'], s['y'], s['z']], float), v=np.array([s['vx'], s['vy'], s['vz']], float),
                        rpy=(s['roll'], s['pitch'], s['yaw']), w=np.array([s['wx'], s['wy'], s['wz']], float),
                        q=np.array(s['q'], float), dq=np.array(s['dq'], float), contact=[int(c) for c in s['contact']],
                        goal=np.array(s['goal'], float), down=s['status'] != 'ok')
        if 'base' in s:
            b, j, f = s['base'], s['joints'], s['feet']
            return dict(t=s['seq'] / 500., p=np.array(b['pos'], float), v=np.array(b['vel'], float), rpy=tuple(b['rpy']),
                        w=np.array(b['gyro'], float), q=np.array(j['pos'], float), dq=np.array(j['vel'], float),
                        contact=[int(f['L']), int(f['R'])], goal=np.array(s['nav']['goal'], float),
                        down=str(s['state']).lower() == 'down')
        i, o, j = s['imu'], s['odom'], s['joints']
        r = np.pi / 180
        return dict(t=s['seq'] / 500., p=np.array([o['x_m'], o['y_m'], o['z_m']], float), v=np.array(o['v_mps'], float),
                    rpy=(i['roll_deg'] * r, i['pitch_deg'] * r, i['yaw_deg'] * r), w=np.array(i['gyro_dps'], float) * r,
                    q=np.array([j[n]['pos_deg'] for n in NAMES]) * r, dq=np.array([j[n]['vel_dps'] for n in NAMES]) * r,
                    contact=[int(s['feet']['left']), int(s['feet']['right'])], goal=np.array(s['nav']['waypoint'], float),
                    down=str(s['state']).lower() == 'down')
    except (KeyError, TypeError):
        return None
