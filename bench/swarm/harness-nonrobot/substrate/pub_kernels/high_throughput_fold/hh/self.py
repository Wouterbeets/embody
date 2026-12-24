"""One append-only history is the self. Views fold it; commands append to it."""

from collections import OrderedDict
from itertools import islice
import json
import re

EVENT_NAME = re.compile(r'^[a-z][a-z0-9_]*(\.[a-z0-9_]+)+$')
EMPTY = {'events': 0, 'commands': {}, 'views': {}, 'intents': {}}

_EVENT_KIND = {'command': 'commands', 'view': 'views', 'intent': 'intents'}
_ADD_EVENTS = frozenset(('view.made', 'command.made', 'intent.declared'))
_RET_EVENTS = frozenset(('view.retired', 'command.retired', 'intent.closed'))

_MAX_HISTORIES = 64
_MAX_FOLDS_PER_HISTORY = 8
_MIRROR_CACHE = OrderedDict()  # id(history) -> (history, mirror_list)
_FOLD_CACHE = OrderedDict()    # id(history) -> [history, OrderedDict[fn_key -> entry], last_entry]
_LAST_HID = None
_LAST_HREC = None


def _clone_json(value):
    t = type(value)
    if t is str or t is int or t is float or t is bool or value is None:
        return value
    if t is dict:
        out = {}
        for k, v in value.items():
            if type(k) is not str:
                return json.loads(json.dumps(value))
            vt = type(v)
            if vt is str or vt is int or vt is float or vt is bool or v is None:
                out[k] = v
            else:
                out[k] = _clone_json(v)
        return out
    if t is list:
        out = []
        for item in value:
            it = type(item)
            if it is str or it is int or it is float or it is bool or item is None:
                out.append(item)
            else:
                out.append(_clone_json(item))
        return out
    return json.loads(json.dumps(value))


def _fn_key(fn):
    code = getattr(fn, '__code__', None)
    if code is None:
        return ('id', id(fn))
    closure = getattr(fn, '__closure__', None)
    if closure:
        try:
            cells = tuple(c.cell_contents for c in closure)
        except Exception:
            return ('id', id(fn))
    else:
        cells = ()
    defaults = getattr(fn, '__defaults__', None)
    kwdefaults = getattr(fn, '__kwdefaults__', None)
    try:
        hash(defaults)
        if kwdefaults:
            kw = tuple(sorted(kwdefaults.items()))
            hash(kw)
        else:
            kw = ()
    except TypeError:
        return ('id', id(fn))
    return ('code', code.co_code, code.co_consts, code.co_names, defaults, kw, cells)


def _register_mirror(history):
    hid = id(history)
    mirror = list(history)
    _MIRROR_CACHE[hid] = (history, mirror)
    _MIRROR_CACHE.move_to_end(hid)
    while len(_MIRROR_CACHE) > _MAX_HISTORIES:
        _MIRROR_CACHE.popitem(last=False)
    return mirror


def _get_source(history):
    t = type(history)
    if t is list or t is tuple:
        return history
    if isinstance(history, (list, tuple)):
        return history
    if hasattr(history, '__getitem__') and hasattr(history, '__len__'):
        return history
    hid = id(history)
    rec = _MIRROR_CACHE.get(hid)
    if rec is not None and rec[0] is history:
        mirror = rec[1]
        if hasattr(history, '__len__'):
            n = len(history)
            m = len(mirror)
            if n == m:
                return mirror
            if n > m:
                mirror.extend(islice(history, m, None))
                return mirror
            mirror[:] = list(history)
            return mirror
        return None
    return None


def project(history, initial, update, answer=lambda knowledge, _=(): knowledge, args=()):
    """To know something, describe how each event changes what you know."""
    global _LAST_HID, _LAST_HREC

    t = type(history)
    if t is list or t is tuple:
        source = history
    else:
        source = _get_source(history)
        if source is None:
            knowledge = initial()
            for event in history:
                knowledge = update(knowledge, event)
            return answer(knowledge, args)

    hid = id(history)
    n = len(source)
    if hid == _LAST_HID and _LAST_HREC is not None and _LAST_HREC[0] is history:
        hrec = _LAST_HREC
        folds = hrec[1]
    else:
        hrec = _FOLD_CACHE.get(hid)
        if hrec is None or hrec[0] is not history:
            folds = OrderedDict()
            hrec = [history, folds, None]
            _FOLD_CACHE[hid] = hrec
            _FOLD_CACHE.move_to_end(hid)
            while len(_FOLD_CACHE) > _MAX_HISTORIES:
                _FOLD_CACHE.popitem(last=False)
        else:
            folds = hrec[1]
            _FOLD_CACHE.move_to_end(hid)
        _LAST_HID = hid
        _LAST_HREC = hrec

    # Fastest path: check the last-used fold entry for this history.
    entry = hrec[2]
    if entry is None or entry['initial'] is not initial or entry['update'] is not update:
        entry = None
        for candidate in folds.values():
            if candidate['initial'] is initial and candidate['update'] is update:
                entry = candidate
                break

        if entry is None:
            fkey = (_fn_key(initial), _fn_key(update))
            entry = folds.get(fkey)
            if entry is None:
                entry = {
                    'initial': initial,
                    'update': update,
                    'knowledge': initial(),
                    'offset': 0,
                    'first': None,
                    'last': None,
                }
                folds[fkey] = entry
                while len(folds) > _MAX_FOLDS_PER_HISTORY:
                    folds.popitem(last=False)
            else:
                entry['initial'] = initial
                entry['update'] = update
                folds.move_to_end(fkey)
        hrec[2] = entry

    offset = entry['offset']
    if (n < offset
            or (offset > 0 and (source[0] is not entry['first']
                                or source[offset - 1] is not entry['last']))):
        knowledge = initial()
        offset = 0
        entry['first'] = None
        entry['last'] = None
    else:
        knowledge = entry['knowledge']

    if offset < n:
        for i in range(offset, n):
            knowledge = update(knowledge, source[i])
        if offset == 0:
            entry['first'] = source[0]
        entry['last'] = source[n - 1]
        entry['offset'] = n
        entry['knowledge'] = knowledge

    return answer(knowledge, args)


def canonical(event, by, via):
    if type(event) is not dict and not isinstance(event, dict):
        raise ValueError('need name and payload')
    if 'payload' not in event:
        raise ValueError('need name and payload')
    name = event.get('name')
    if type(name) is not str or not EVENT_NAME.match(name):
        raise ValueError(f'bad event name: {name!r}')
    return {'by': by, 'via': via, 'name': name, 'payload': _clone_json(event['payload'])}


def evolve(state, event):
    """Self is itself an incremental fold of its own history."""
    name = event['name']
    if name == 'embody.step' or name == 'embody.wake':
        return {**state, 'events': state['events'] + 1}
    next_state = {**state, 'events': state['events'] + 1}
    p = event['payload']
    if event.get('via') == 'account' or not isinstance(p, dict) or 'name' not in p:
        return next_state
    kind = _EVENT_KIND.get(name.split('.', 1)[0])
    if name in _ADD_EVENTS:
        return {**next_state, kind: {**state[kind], p['name']: p}}
    if name in _RET_EVENTS:
        return {**next_state, kind: {k: v for k, v in state[kind].items() if k != p['name']}}
    return next_state


class Self:
    commands = property(lambda self: self.state['commands'])
    views = property(lambda self: self.state['views'])
    intents = property(lambda self: self.state['intents'])

    def __init__(self, history, execute=None, by='mind'):
        self.history, self.execute, self.by = history, execute, by
        self._mirror = _register_mirror(history)
        self.state = project(history, lambda: EMPTY, evolve)

    def hear(self, *events, via='hear'):
        if not events:
            return []
        batch = [canonical(e, self.by, via) for e in events]
        committed = self.history.append(batch)
        if committed:
            self._mirror.extend(committed)
            state = self.state
            for event in committed:
                state = evolve(state, event)
            self.state = state
        return committed

    def make(self, kind, name, summary, source, brief=False):
        if kind not in ('view', 'command'):
            raise ValueError(kind)
        p = {'name': name, 'summary': summary, 'source': source, **({'brief': True} if brief else {})}
        return self.hear({'name': f'{kind}.made', 'payload': p})

    def retire(self, kind, name):
        if kind not in ('view', 'command'):
            raise ValueError(kind)
        return self.hear({'name': f'{kind}.retired', 'payload': {'name': name}})

    def want(self, name, summary, detail=''):
        return self.hear({'name': 'intent.declared', 'payload': {'name': name, 'summary': summary, 'detail': detail}})

    def close(self, name, outcome, reason=''):
        return self.hear({'name': 'intent.closed', 'payload': {'name': name, 'outcome': outcome, 'reason': reason}})

    def view(self, name, *args):
        if name == 'log' and name not in self.views:
            return list(self.history)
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
            if hit is None:
                raise KeyError(name)
            return hit
        projected = {}
        for v, spec in self.views.items():
            if spec.get('brief'):
                try:
                    projected[v] = self.view(v)
                except Exception as err:
                    projected[v] = f'(unavailable: {err})'
        return {
            'events': self.state['events'],
            **{f'{k}s': {n: s.get('summary', '') for n, s in st.items()} for k, st in stores.items()},
            'projected': projected,
        }
