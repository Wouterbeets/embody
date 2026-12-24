"""One append-only history is the self. Views fold it; commands append to it."""

import json
import re

EVENT_NAME = re.compile(r'^[a-z][a-z0-9_]*(\.[a-z0-9_]+)+$')
EMPTY = {'events': 0, 'commands': {}, 'views': {}, 'intents': {}}
_KINDS = {'command': 'commands', 'view': 'views', 'intent': 'intents'}
_ADD_EVENTS = frozenset(('view.made', 'command.made', 'intent.declared'))
_REM_EVENTS = frozenset(('view.retired', 'command.retired', 'intent.closed'))
_PROJECT_CACHE = {}
_PROJECT_CACHE_MAX = 16


def _func_key(fn):
    code = getattr(fn, '__code__', None)
    if code is not None:
        try:
            key = (code.co_code, code.co_consts, code.co_names)
            hash(key)
            return key
        except TypeError:
            pass
    return fn


def _clone_json(val):
    t = type(val)
    if t is str or t is int or t is float or t is bool or val is None:
        return val
    if t is dict:
        return {k if type(k) is str else str(k): _clone_json(v) for k, v in val.items()}
    if t is list:
        return [_clone_json(v) for v in val]
    return json.loads(json.dumps(val))


def project(history, initial, update, answer=lambda knowledge, _=(): knowledge, args=()):
    """To know something, describe how each event changes what you know."""
    if hasattr(history, '__getitem__') and hasattr(history, '__len__') and not isinstance(history, (str, bytes, dict)):
        n = len(history)
        key = (_func_key(initial), _func_key(update))
        entry = _PROJECT_CACHE.get(key)
        if entry is not None:
            cached_n, knowledge, first_ev, last_ev = entry
            if 0 < cached_n <= n and history[0] is first_ev and history[cached_n - 1] is last_ev:
                if cached_n < n:
                    for i in range(cached_n, n):
                        knowledge = update(knowledge, history[i])
                    _PROJECT_CACHE[key] = (n, knowledge, history[0], history[n - 1])
                return answer(knowledge, args)
        knowledge = initial()
        for event in history:
            knowledge = update(knowledge, event)
        if n > 0:
            if len(_PROJECT_CACHE) >= _PROJECT_CACHE_MAX:
                _PROJECT_CACHE.clear()
            _PROJECT_CACHE[key] = (n, knowledge, history[0], history[n - 1])
        return answer(knowledge, args)
    knowledge = initial()
    for event in history:
        knowledge = update(knowledge, event)
    return answer(knowledge, args)


def canonical(event, by, via):
    if type(event) is not dict or 'payload' not in event: raise ValueError('need name and payload')
    name = event.get('name')
    if type(name) is not str or not EVENT_NAME.match(name): raise ValueError(f'bad event name: {name!r}')
    return {'by': by, 'via': via, 'name': name, 'payload': _clone_json(event['payload'])}


def evolve(state, event):
    """Self is itself an incremental fold of its own history."""
    name = event['name']
    if (name not in _ADD_EVENTS and name not in _REM_EVENTS) or event.get('via') == 'account':
        return {'events': state['events'] + 1, 'commands': state['commands'], 'views': state['views'], 'intents': state['intents']}
    p = event['payload']
    if type(p) is not dict or 'name' not in p:
        return {'events': state['events'] + 1, 'commands': state['commands'], 'views': state['views'], 'intents': state['intents']}
    kind = _KINDS[name.split('.', 1)[0]]
    next_state = {'events': state['events'] + 1, 'commands': state['commands'], 'views': state['views'], 'intents': state['intents']}
    if name in _ADD_EVENTS:
        next_state[kind] = {**state[kind], p['name']: p}
    else:
        next_state[kind] = {k: v for k, v in state[kind].items() if k != p['name']}
    return next_state


class Self:
    commands = property(lambda self: self.state['commands'])
    views = property(lambda self: self.state['views'])
    intents = property(lambda self: self.state['intents'])

    def __init__(self, history, execute=None, by='mind'):
        self.history, self.execute, self.by = history, execute, by
        self.state = project(history, lambda: EMPTY, evolve)

    def hear(self, *events, via='hear'):
        batch = [canonical(e, self.by, via) for e in events]
        committed = self.history.append(batch) if batch else []
        for event in committed:
            self.state = evolve(self.state, event)
        return committed

    def make(self, kind, name, summary, source, brief=False):
        if kind not in ('view', 'command'): raise ValueError(kind)
        p = {'name': name, 'summary': summary, 'source': source, **({'brief': True} if brief else {})}
        return self.hear({'name': f'{kind}.made', 'payload': p})
    def retire(self, kind, name):
        if kind not in ('view', 'command'): raise ValueError(kind)
        return self.hear({'name': f'{kind}.retired', 'payload': {'name': name}})
    def want(self, name, summary, detail=''):
        return self.hear({'name': 'intent.declared', 'payload': {'name': name, 'summary': summary, 'detail': detail}})
    def close(self, name, outcome, reason=''):
        return self.hear({'name': 'intent.closed', 'payload': {'name': name, 'outcome': outcome, 'reason': reason}})

    def view(self, name, *args):
        if name == 'log' and name not in self.views: return list(self.history)
        return self.execute.read(self.views[name], self.history, args)

    def run(self, name, *args):
        answer, events = self.execute.act(self.commands[name], self.history, args)
        self.hear(*events, via=f'command/{name}')
        return answer

    def give(self, intent, select=lambda _: True):
        return {'intent': intent, 'from': self.by, 'record': [e for e in self.history if select(e)]}

    def learn(self, account):
        return self.hear({'name': 'account.received', 'payload': account}, via='account')

    def brief(self, name=None):
        stores = {'command': self.commands, 'view': self.views, 'intent': self.intents}
        if name:
            kind, _, key = name.partition('/')
            hit = stores.get(kind, {}).get(key) or next((s[name] for s in stores.values() if name in s), None)
            if hit is None: raise KeyError(name)
            return hit
        projected = {}
        for v, spec in self.views.items():
            if spec.get('brief'):
                try: projected[v] = self.view(v)
                except Exception as err: projected[v] = f'(unavailable: {err})'
        return {
            'events': self.state['events'],
            **{f'{k}s': {n: s.get('summary', '') for n, s in st.items()} for k, st in stores.items()},
            'projected': projected,
        }
