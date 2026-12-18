import json


def initial():
    return {'prior': {}, 'own': {}}


def _apply_step(mem, step, bucket):
    state = step['state']
    sub, x = state['subject'], state['x']
    d = mem[bucket].setdefault(sub, {'tried': {}, 'pending': None})
    if d['pending'] is not None:
        act, base, rem = d['pending']
        rem -= 1
        if rem == 0:
            d['tried'][act] = x - base
            d['pending'] = None
        else:
            d['pending'] = (act, base, rem)
    if step['bet']:
        d['pending'] = (step['bet']['act'], x, 2)


def update(mem, event):
    if event['name'] == 'account.received':
        for rec in event['payload'].get('record', []):
            if rec.get('name') in ('embody.step', 'embody.wake'):
                _apply_step(mem, rec['payload'], 'prior')
    elif event['name'] in ('embody.step', 'embody.wake'):
        _apply_step(mem, event['payload'], 'own')
    return mem


def answer(mem, args):
    st = json.loads(args[0])
    if st['done']:
        return None
    sub, x = st['subject'], st['x']
    d = mem['own'].get(sub, {'tried': {}, 'pending': None})
    own = dict(d['tried'])
    if d['pending'] is not None and d['pending'][2] == 1:
        own[d['pending'][0]] = x - d['pending'][1]
    prior = mem['prior'].get(sub, {}).get('tried', {})
    # Prefer an actuator already proven +1 in OUR OWN experience.
    for a, dx in own.items():
        if dx == 1:
            return {f'{sub}:{a}': {'act': a, 'expect': {'x': x + 1}, 'within': 2, 'want': 1.0}}
    # Next, test any untried actuator that worked (+1) in ancestor testimony.
    for a, dx in prior.items():
        if dx == 1 and a not in own:
            return {f'{sub}:{a}': {'act': a, 'expect': {'x': x + 1}, 'within': 2, 'want': 1.0}}
    # Otherwise explore remaining untried actuators.
    for a in ('a', 'b', 'c', 'd'):
        if a not in own:
            return {f'{sub}:{a}': {'act': a, 'expect': {'x': x + 1}, 'within': 2, 'want': 1.0}}
    return {}
