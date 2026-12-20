"""One append-only history is the self. Views fold it; commands append to it."""

import json
import re

EVENT_NAME = re.compile(r'^[a-z][a-z0-9_]*(\.[a-z0-9_]+)+$')
EMPTY = {'events': 0, 'commands': {}, 'views': {}, 'intents': {}}


def project(history, initial, update, answer=lambda knowledge, _=(): knowledge, args=()):
    """To know something, describe how each event changes what you know."""
    knowledge = initial()
    for event in history:
        knowledge = update(knowledge, event)
    return answer(knowledge, args)


def project_incremental(history, state, update, cursor=0, answer=None, args=()):
    """Fold only events appended after byte/index cursor without re-reading from 0."""
    iter_from = getattr(history, 'iter_from', None)
    if iter_from is not None:
        new_cursor = cursor
        for event, off in iter_from(cursor):
            state = update(state, event)
            new_cursor = off
    else:
        events = history if isinstance(history, (list, tuple)) else list(history)
        idx = int(cursor or 0)
        n = len(events)
        for i in range(idx, n):
            state = update(state, events[i])
        new_cursor = n
    if answer is not None:
        return answer(state, args), new_cursor
    return state, new_cursor


def canonical(event, by, via):
    if not isinstance(event, dict) or 'payload' not in event: raise ValueError('need name and payload')
    name = event.get('name')
    if not isinstance(name, str) or not EVENT_NAME.match(name): raise ValueError(f'bad event name: {name!r}')
    return {'by': by, 'via': via, 'name': name, 'payload': json.loads(json.dumps(event['payload']))}


def evolve(state, event):
    """Self is itself an incremental fold of its own history."""
    next_state = {**state, 'events': state['events'] + 1}
    name, p = event['name'], event['payload']
    if event.get('via') == 'account' or not isinstance(p, dict) or 'name' not in p:
        return next_state
    kind = {'command': 'commands', 'view': 'views', 'intent': 'intents'}.get(name.split('.')[0])
    if name in ('view.made', 'command.made', 'intent.declared'):
        return {**next_state, kind: {**state[kind], p['name']: p}}
    if name in ('view.retired', 'command.retired', 'intent.closed'):
        return {**next_state, kind: {k: v for k, v in state[kind].items() if k != p['name']}}
    return next_state


_META_ADD = {'view.made': 'views', 'command.made': 'commands', 'intent.declared': 'intents'}
_META_DEL = {'view.retired': 'views', 'command.retired': 'commands', 'intent.closed': 'intents'}


def _fold_initial_state(history):
    """Fast single-pass meta fold avoiding per-event dict copies on domain events."""
    count = 0
    commands = {}
    views = {}
    intents = {}
    stores = {'commands': commands, 'views': views, 'intents': intents}
    cursor = 0
    iter_from = getattr(history, 'iter_from', None)
    if iter_from is not None:
        for event, off in iter_from(0):
            count += 1
            cursor = off
            name = event['name']
            if name in _META_ADD or name in _META_DEL:
                if event.get('via') != 'account':
                    p = event.get('payload')
                    if isinstance(p, dict) and 'name' in p:
                        k = _META_ADD.get(name)
                        if k:
                            stores[k][p['name']] = p
                        else:
                            stores[_META_DEL[name]].pop(p['name'], None)
    else:
        for event in history:
            count += 1
            cursor += 1
            name = event['name']
            if name in _META_ADD or name in _META_DEL:
                if event.get('via') != 'account':
                    p = event.get('payload')
                    if isinstance(p, dict) and 'name' in p:
                        k = _META_ADD.get(name)
                        if k:
                            stores[k][p['name']] = p
                        else:
                            stores[_META_DEL[name]].pop(p['name'], None)
    return {'events': count, 'commands': commands, 'views': views, 'intents': intents}, cursor


class Self:
    commands = property(lambda self: self.state['commands'])
    views = property(lambda self: self.state['views'])
    intents = property(lambda self: self.state['intents'])

    def __init__(self, history, execute=None, by='mind', _precomputed_state=None, _cursor=None):
        self.history, self.execute, self.by = history, execute, by
        self._indexes = {}
        if _precomputed_state is not None:
            self.state = _precomputed_state
            self._cursor = _cursor if _cursor is not None else getattr(history, 'byte_offset', len(history))
        else:
            self.state, self._cursor = _fold_initial_state(history)

    def attach_index(self, name, index):
        """Register a pluggable secondary index notified on every appended event."""
        self._indexes[name] = index
        return index

    def sync(self):
        """Incrementally fold any events appended externally since self._cursor."""
        def _upd(st, ev):
            st = evolve(st, ev)
            for idx in self._indexes.values():
                idx.apply(ev)
            return st
        self.state, self._cursor = project_incremental(self.history, self.state, _upd, cursor=self._cursor)
        return self.state

    def hear(self, *events, via='hear'):
        batch = [canonical(e, self.by, via) for e in events]
        committed = self.history.append(batch) if batch else []
        if committed:
            st = self.state
            ev_count = st['events'] + len(committed)
            meta_touched = False
            for event in committed:
                name = event['name']
                if name in _META_ADD or name in _META_DEL:
                    st = evolve(st, event)
                    meta_touched = True
                if self._indexes:
                    for idx in self._indexes.values():
                        idx.apply(event)
            if not meta_touched or st['events'] != ev_count:
                st = {**st, 'events': ev_count}
            self.state = st
            self._cursor = getattr(self.history, 'byte_offset', self._cursor + len(committed))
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
