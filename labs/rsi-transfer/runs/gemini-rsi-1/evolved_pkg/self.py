"""One append-only history is the self. Views fold it; commands append to it."""

import json
import re

try:
    from tools import IncrementalFoldCache as _IncrementalFoldCache
except ImportError:  # pragma: no cover - standalone fallback
    _IncrementalFoldCache = None

EVENT_NAME = re.compile(r'^[a-z][a-z0-9_]*(\.[a-z0-9_]+)+$')
EMPTY = {'events': 0, 'commands': {}, 'views': {}, 'intents': {}}

_FOLD_CACHE = _IncrementalFoldCache(max_entries=32) if _IncrementalFoldCache is not None else None


class _SlowClone(Exception):
    __slots__ = ()


_SCALARS = frozenset((type(None), bool, int, float, str))
_ADD_NAMES = {
    'view.made': 'views',
    'command.made': 'commands',
    'intent.declared': 'intents',
}
_DEL_NAMES = {
    'view.retired': 'views',
    'command.retired': 'commands',
    'intent.closed': 'intents',
}
_META_NAMES = frozenset(_ADD_NAMES) | frozenset(_DEL_NAMES)
_VALID_EVENT_NAMES = set()
_MAX_CACHED_NAMES = 1024
_EVENT_MATCH = EVENT_NAME.match


def _clone_json(obj, _dict=dict, _list=list, _str=str, _type=type, _scalars=_SCALARS):
    """Fast deep-clone for standard JSON values with 1-level dict unroll."""
    t = _type(obj)
    if t is _dict:
        out = {}
        for k, v in obj.items():
            if _type(k) is not _str:
                raise _SlowClone()
            tv = _type(v)
            if tv in _scalars:
                out[k] = v
            elif tv is _dict:
                sub = {}
                for k2, v2 in v.items():
                    if _type(k2) is not _str:
                        raise _SlowClone()
                    tv2 = _type(v2)
                    if tv2 in _scalars:
                        sub[k2] = v2
                    elif tv2 is _dict or tv2 is _list:
                        sub[k2] = _clone_json(v2)
                    else:
                        raise _SlowClone()
                out[k] = sub
            elif tv is _list:
                out[k] = [x if _type(x) in _scalars else _clone_json(x) for x in v]
            else:
                raise _SlowClone()
        return out
    if t is _list:
        return [x if _type(x) in _scalars else _clone_json(x) for x in obj]
    if t in _scalars:
        return obj
    raise _SlowClone()


def _empty_state():
    return EMPTY


def _default_answer(knowledge, _=()):
    return knowledge


def _project_uncached(history, initial, update, answer=_default_answer, args=()):
    """To know something, describe how each event changes what you know."""
    knowledge = initial()
    for event in history:
        knowledge = update(knowledge, event)
    return answer(knowledge, args)


project = _FOLD_CACHE.project if _FOLD_CACHE is not None else _project_uncached


def reset_project_cache():
    """Clear the incremental fold cache (useful for tests or memory bounds)."""
    if _FOLD_CACHE is not None:
        _FOLD_CACHE.clear()


def canonical(event, by, via):
    if type(event) is dict:
        if 'payload' not in event:
            raise ValueError('need name and payload')
    elif not isinstance(event, dict) or 'payload' not in event:
        raise ValueError('need name and payload')
    name = event.get('name')
    if type(name) is not str:
        raise ValueError(f'bad event name: {name!r}')
    if name not in _VALID_EVENT_NAMES:
        if not _EVENT_MATCH(name):
            raise ValueError(f'bad event name: {name!r}')
        if len(_VALID_EVENT_NAMES) < _MAX_CACHED_NAMES:
            _VALID_EVENT_NAMES.add(name)
    payload = event['payload']
    try:
        cloned = _clone_json(payload)
    except (_SlowClone, RecursionError):
        cloned = json.loads(json.dumps(payload))
    return {'by': by, 'via': via, 'name': name, 'payload': cloned}


def evolve(state, event):
    """Self is itself an incremental fold of its own history."""
    name = event['name']
    if name not in _META_NAMES:
        return {
            'events': state['events'] + 1,
            'commands': state['commands'],
            'views': state['views'],
            'intents': state['intents'],
        }
    next_state = {
        'events': state['events'] + 1,
        'commands': state['commands'],
        'views': state['views'],
        'intents': state['intents'],
    }
    p = event['payload']
    if event.get('via') == 'account' or type(p) is not dict or 'name' not in p:
        return next_state
    kind = _ADD_NAMES.get(name)
    if kind is not None:
        next_state[kind] = {**state[kind], p['name']: p}
        return next_state
    kind = _DEL_NAMES[name]
    target = p['name']
    next_state[kind] = {k: v for k, v in state[kind].items() if k != target}
    return next_state


class Self:
    commands = property(lambda self: self.state['commands'])
    views = property(lambda self: self.state['views'])
    intents = property(lambda self: self.state['intents'])

    def __init__(self, history, execute=None, by='mind'):
        self.history, self.execute, self.by = history, execute, by
        self.state = project(history, _empty_state, evolve)

    def hear(self, *events, via='hear'):
        if not events:
            return []
        by = self.by
        if len(events) == 1:
            batch = [canonical(events[0], by, via)]
            committed = self.history.append(batch)
            if len(committed) == 1:
                ev = committed[0]
                if ev['name'] not in _META_NAMES:
                    state = self.state
                    self.state = {
                        'events': state['events'] + 1,
                        'commands': state['commands'],
                        'views': state['views'],
                        'intents': state['intents'],
                    }
                    return committed
                self.state = evolve(self.state, ev)
                return committed
        else:
            batch = [canonical(e, by, via) for e in events]
            committed = self.history.append(batch)
        state = self.state
        for event in committed:
            state = evolve(state, event)
        self.state = state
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
        spec = self.state['views'].get(name)
        if spec is None:
            if name == 'log':
                return list(self.history)
            raise KeyError(name)
        return self.execute.read(spec, self.history, args)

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
