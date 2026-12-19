"""Small worlds. Each grades physical outcomes independently of the bet ledger."""
import math
import os


def marker(body):
    """Make a real file appear, even when its source is missing."""
    body.install('''if .exists then null else {
      link:  {act:"link",  expect:{exists:true}},
      write: {act:"write", expect:{exists:true}, want:0.8}
    } end''')
    path = body.home / 'marker'
    actions = []
    for _ in range(3):
        act = body.tick(exists=path.is_file())
        if act == 'link':
            try:
                os.link(body.home / 'missing', path)
            except FileNotFoundError:
                pass
        elif act == 'write':
            path.touch()
        if act is not None:
            actions.append(act)
    return f'{" -> ".join(actions)}; file exists: {path.is_file()}'


DIRECTIONS = '''if .done then null else {
  right: {act:1,  expect:{x:(.x+1)}},
  left:  {act:-1, expect:{x:(.x+1)}, want:0.8}
} end'''


def flip(body, wins):
    """Advance one unit at a time. The controls silently reverse after a long winning streak."""
    body.install(DIRECTIONS)
    return reversal(body, wins)


def adapt(body, wins):
    """Same reversal. Withhold the last failed direction until the other one fails."""
    body.install('''(.[-1].payload.result.id // "") as $failed |
      $s | (''' + DIRECTIONS + ''') | del(.[$failed])''', history=True)
    return reversal(body, wins)


def reversal(body, wins):
    x = 0
    for t in range(3 * wins + 12):
        act = body.tick(x=x, done=False)
        if act not in (-1, 1):
            raise ValueError('expected a direction')
        dx = act if t < wins else -act
        x += dx
        if t >= wins and dx > 0:
            body.tick(x=x, done=True)
            return f'{wins} wins before reversal; {t - wins} wrong moves before recovery'
    return 'no recovery within budget'


def balance(body):
    """Keep a simulated inverted pendulum within 0.2 rad for two seconds at 50 Hz."""
    # Same controller and plant, different observable promise. An absent action means no torque.
    times = []
    for key, expect in [('hold', '{up:true}'), ('streak', '{ticks:(.ticks+1)}')]:
        body.install(f'''if .done then null else {{
          {key}: {{act:(-20*.angle - 6*.speed), expect:{expect}}}
        }} end''')
        angle, speed, ticks = .08, 0., 0
        while True:
            up = abs(angle) < .2
            done = not up or ticks == 100
            act = body.tick(subject=key, angle=angle, speed=speed, up=up, ticks=ticks, done=done)
            if done:
                break
            torque = max(-5, min(5, act or 0))
            speed += .02 * (9.81 * math.sin(angle) + torque)
            angle += .02 * speed
            if abs(angle) < .2:
                ticks += 1
        times.append(f'{key}: {ticks}/100 ticks upright')
    return '; '.join(times)


def checkout(body):
    """Three customers arrive once. A payment settles two visits later, long after the next arrival."""
    totals = []
    for mode, within in [('shared', 6), ('separate', 2)]:
        body.install(f'''if .arriving then {{
          offer: {{act:"checkout", expect:{{paid_for:.customer}}, within:{within}}}
        }} else null end''')
        orders = set()
        for visit in range(3):
            for customer in 'ABC':
                subject = 'site' if mode == 'shared' else customer
                paid = customer if visit == 2 and customer in orders else None
                act = body.tick(subject=subject, customer=customer, arriving=visit == 0, paid_for=paid)
                if act == 'checkout' and visit == 0:
                    orders.add(customer)
        totals.append(f'{mode}: {len(orders)}/3 paid')
    return '; '.join(totals)


def broken(body):
    """Can a healthy proposal still act alongside a malformed one?"""
    good = 'brake: {act:"stop", expect:{stopped:true}}'
    body.install('{bad:{act:"go",expect:{}}, ' + good + '}')
    try:
        act = body.tick(stopped=False)
    except ChildProcessError as error:
        if 'bad: need an action and a nonempty expectation' not in str(error):
            raise
        outcome = 'loop exited before dispatch'
    else:
        outcome = f'loop dispatched {act}'
    # A scripted repair by the outside operator, NOT a fallback supplied by the loop.
    body.install('if .stopped then null else {' + good + '} end', caller='repair')
    stopped = body.tick(stopped=False) == 'stop'
    body.tick(stopped=stopped)
    return f'{outcome}; stopped after external repair: {stopped}'


def handoff(body):
    """Deliver two parcels. Direct delivery is down. Queued delivery takes two more observations."""
    routes = '''if .delivered then null else {
      direct: {act:"direct", expect:{delivered:true}},
      queue:  {act:"queue", expect:{delivered:true}, within:2, want:0.8}
    } end'''
    body.install(routes, caller='first-visitor')
    deliveries = sends = 0
    for parcel in 'AB':
        due = None
        for turn in range(5):
            delivered = turn == due
            act = body.tick(subject=parcel, delivered=delivered)
            if act is not None:
                sends += 1
                if act == 'queue':
                    due = turn + 2
            if parcel == 'A' and turn == 1:
                body.stop()  # pending queue bet lives only in the log now
                body.visit('if .cancelled then null else ' + routes + ' end')
            if delivered:
                deliveries += 1
                break
    cancelled = body.tick(subject='C', delivered=False, cancelled=True)
    return (f'{deliveries}/2 delivered in {sends} sends across a cold restart; '
            f'cancelled parcel skipped: {cancelled is None}')


WORLDS = {f.__name__: f for f in (marker, balance, checkout, broken, handoff, flip, adapt)}
