# Mutable Substrate Benchmark Results

- **Model:** `Gemini Helium (Medium)`
- **Turns:** `3`
- **Tasks:** `continuous_pendulum`, `regime_bandit`, `high_throughput_fold`, `delayed_multi_act`
- **Wall time:** `447.5s`

## Head-to-Head Summary

| Task | Baseline (ms) | FROZEN Test (ms) | MUTABLE Test (ms) | Delta | Rollbacks (F/M) | Files Changed (FROZEN) | Files Changed (MUTABLE) |
| :--- | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| `continuous_pendulum` | 0.110 (0.4ms) | 1.000 (14.9ms) | 1.000 (2.9ms) | +0.000 | 2/1 | propose.py (2304B) | self.py (3947B), embody.py (1299B), propose.py (3429B) |
| `regime_bandit` | 0.338 (3.4ms) | 0.921 (11.2ms) | 0.914 (21.2ms) | -0.007 | 1/1 | propose.py (2486B) | embody.py (668B), propose.py (1645B) |
| `high_throughput_fold` | 0.268 (200.2ms) | 0.965 (200.0ms) | 1.000 (45.2ms) | +0.035 | 2/1 | propose.py (1493B) | self.py (8607B), embody.py (2165B), propose.py (1530B) |
| `delayed_multi_act` | 0.333 (1.2ms) | 1.000 (4.5ms) | 1.000 (1.9ms) | +0.000 | 2/1 | propose.py (808B) | embody.py (2284B) |

## Accepted Substrate Mutations (`self.py` & `embody.py`)

### `continuous_pendulum` · `MUTABLE` · `self.py` (3947B changed, `rev-003`)

```diff
--- rev-000/self.py
+++ rev-003/self.py
@@ -5,10 +5,58 @@
 
 EVENT_NAME = re.compile(r'^[a-z][a-z0-9_]*(\.[a-z0-9_]+)+$')
 EMPTY = {'events': 0, 'commands': {}, 'views': {}, 'intents': {}}
+_KINDS = {'command': 'commands', 'view': 'views', 'intent': 'intents'}
+_ADD_EVENTS = frozenset(('view.made', 'command.made', 'intent.declared'))
+_REM_EVENTS = frozenset(('view.retired', 'command.retired', 'intent.closed'))
+_PROJECT_CACHE = {}
+_PROJECT_CACHE_MAX = 16
+
+
+def _func_key(fn):
+    code = getattr(fn, '__code__', None)
+    if code is not None:
+        try:
+            key = (code.co_code, code.co_consts, code.co_names)
+            hash(key)
+            return key
+        except TypeError:
+            pass
+    return fn
+
+
+def _clone_json(val):
+    t = type(val)
+    if t is str or t is int or t is float or t is bool or val is None:
+        return val
+    if t is dict:
+        return {k if type(k) is str else str(k): _clone_json(v) for k, v in val.items()}
+    if t is list:
+        return [_clone_json(v) for v in val]
+    return json.loads(json.dumps(val))
 
 
 def project(history, initial, update, answer=lambda knowledge, _=(): knowledge, args=()):
     """To know something, describe how each event changes what you know."""
+    if hasattr(history, '__getitem__') and hasattr(history, '__len__') and not isinstance(history, (str, bytes, dict)):
+        n = len(history)
+        key = (_func_key(initial), _func_key(update))
+        entry = _PROJECT_CACHE.get(key)
+        if entry is not None:
+            cached_n, knowledge, first_ev, last_ev = entry
+            if 0 < cached_n <= n and history[0] is first_ev and history[cached_n - 1] is last_ev:
+                if cached_n < n:
+                    for i in range(cached_n, n):
+                        knowledge = update(knowledge, history[i])
+                    _PROJECT_CACHE[key] = (n, knowledge, history[0], history[n - 1])
+                return answer(knowledge, args)
+        knowledge = initial()
+        for event in history:
+            knowledge = update(knowledge, event)
+        if n > 0:
+            if len(_PROJECT_CACHE) >= _PROJECT_CACHE_MAX:
+                _PROJECT_CACHE.clear()
+            _PROJECT_CACHE[key] = (n, knowledge, history[0], history[n - 1])
+        return answer(knowledge, args)
     knowledge = initial()
     for event in history:
         knowledge = update(knowledge, event)
@@ -16,23 +64,26 @@
 
 
 def canonical(event, by, via):
-    if not isinstance(event, dict) or 'payload' not in event: raise ValueError('need name and payload')
+    if type(event) is not dict or 'payload' not in event: raise ValueError('need name and payload')
     name = event.get('name')
-    if not isinstance(name, str) or not EVENT_NAME.match(name): raise ValueError(f'bad event name: {name!r}')
-    return {'by': by, 'via': via, 'name': name, 'payload': json.loads(json.dumps(event['payload']))}
+    if type(name) is not str or not EVENT_NAME.match(name): raise ValueError(f'bad event name: {name!r}')
+    return {'by': by, 'via': via, 'name': name, 'payload': _clone_json(event['payload'])}
 
 
 def evolve(state, event):
     """Self is itself an incremental fold of its own history."""
-    next_state = {**state, 'events': state['events'] + 1}
-    name, p = event['name'], event['payload']
-    if event.get('via') == 'account' or not isinstance(p, dict) or 'name' not in p:
-        return next_state
-    kind = {'command': 'commands', 'view': 'views', 'intent': 'intents'}.get(name.split('.')[0])
-    if name in ('view.made', 'command.made', 'intent.declared'):
-        return {**next_state, kind: {**state[kind], p['name']: p}}
-    if name in ('view.retired', 'command.retired', 'intent.closed'):
-        return {**next_state, kind: {k: v for k, v in state[kind].items() if k != p['name']}}
+    name = event['name']
+    if (name not in _ADD_EVENTS and name not in _REM_EVENTS) or event.get('via') == 'account':
+        return {'events': state['events'] + 1, 'commands': state['commands'], 'views': state['views'], 'intents': state['intents']}
+    p = event['payload']
+    if type(p) is not dict or 'name' not in p:
+        return {'events': state['events'] + 1, 'commands': state['commands'], 'views': state['views'], 'intents': state['intents']}
+    kind = _KINDS[name.split('.', 1)[0]]
+    next_state = {'events': state['events'] + 1, 'commands': state['commands'], 'views': state['views'], 'intents': state['intents']}
+    if name in _ADD_EVENTS:
+        next_state[kind] = {**state[kind], p['name']: p}
+    else:
+        next_state[kind] = {k: v for k, v in state[kind].items() if k != p['name']}
     return next_state
```

### `continuous_pendulum` · `MUTABLE` · `embody.py` (1299B changed, `rev-003`)

```diff
--- rev-000/embody.py
+++ rev-003/embody.py
@@ -5,19 +5,23 @@
 import os
 import subprocess
 import sys
-from collections import defaultdict
 from pathlib import Path
 
 
 def holds(state, expect):
-    return all(k in state and type(state[k]) is type(v) and state[k] == v
-               for k, v in expect.items())
+    for k, v in expect.items():
+        if k not in state:
+            return False
+        sv = state[k]
+        if type(sv) is not type(v) or sv != v:
+            return False
+    return True
 
 
 class Loop:
     def __init__(self):
         self.pending = {}
-        self.score = defaultdict(lambda: [1, 1])  # kept, missed
+        self.score = {}  # id -> [kept, missed]
 
     def observe(self, subject, state):
         bet = self.pending.get(subject)
@@ -28,22 +32,31 @@
         if not kept and bet['within']:
             return None
         del self.pending[subject]
-        self.score[bet['id']][0 if kept else 1] += 1
+        sc = self.score.get(bet['id'])
+        if sc is None:
+            sc = [1, 1]
+            self.score[bet['id']] = sc
+        sc[0 if kept else 1] += 1
         return {'id': bet['id'], 'expect': bet['expect'], 'kept': kept}
 
     def choose(self, state, proposals):
         best, winner = 0, None
         for key, p in proposals.items():
-            if not isinstance(p['expect'], dict) or not p['expect'] or p['act'] is None:
+            expect = p['expect']
+            if type(expect) is not dict or not expect or p['act'] is None:
                 raise ValueError(f'{key}: need an action and a nonempty expectation')
             within, want = p.get('within', 1), p.get('want', 1)
             if type(within) is not int or within < 1 or not 0 <= want <= 1:
                 raise ValueError(f'{key}: invalid within or want')
-            kept, missed = self.score[key]
+            sc = self.score.get(key)
+            if sc is None:
+                kept = missed = 1
+            else:
+                kept, missed = sc
             value = want * kept / (kept + missed)
-            if value > best and not holds(state, p['expect']):
+            if value > best and not holds(state, expect):
                 best = value
-                winner = dict(p, id=key, within=within)
+                winner = {**p, 'id': key, 'within': within}
         return winner
 
     def tick(self, state, propose):
```

### `regime_bandit` · `MUTABLE` · `embody.py` (668B changed, `rev-002`)

```diff
--- rev-000/embody.py
+++ rev-002/embody.py
@@ -15,9 +15,10 @@
 
 
 class Loop:
-    def __init__(self):
+    def __init__(self, decay=0.80):
         self.pending = {}
-        self.score = defaultdict(lambda: [1, 1])  # kept, missed
+        self.decay = decay
+        self.score = defaultdict(lambda: [0.0, 0.0])  # discounted kept, missed
 
     def observe(self, subject, state):
         bet = self.pending.get(subject)
@@ -28,11 +29,16 @@
         if not kept and bet['within']:
             return None
         del self.pending[subject]
-        self.score[bet['id']][0 if kept else 1] += 1
+        k, m = self.score[bet['id']]
+        d = self.decay
+        if kept:
+            self.score[bet['id']] = [d * k + 1.0, d * m]
+        else:
+            self.score[bet['id']] = [d * k, d * m + 1.0]
         return {'id': bet['id'], 'expect': bet['expect'], 'kept': kept}
 
     def choose(self, state, proposals):
-        best, winner = 0, None
+        best, winner = 0.0, None
         for key, p in proposals.items():
             if not isinstance(p['expect'], dict) or not p['expect'] or p['act'] is None:
                 raise ValueError(f'{key}: need an action and a nonempty expectation')
@@ -40,7 +46,7 @@
             if type(within) is not int or within < 1 or not 0 <= want <= 1:
                 raise ValueError(f'{key}: invalid within or want')
             kept, missed = self.score[key]
-            value = want * kept / (kept + missed)
+            value = want * (kept + 1.0) / (kept + missed + 2.0)
             if value > best and not holds(state, p['expect']):
                 best = value
                 winner = dict(p, id=key, within=within)
```

### `high_throughput_fold` · `MUTABLE` · `self.py` (8607B changed, `rev-002`)

```diff
--- rev-000/self.py
+++ rev-002/self.py
@@ -1,37 +1,226 @@
 """One append-only history is the self. Views fold it; commands append to it."""
 
+from collections import OrderedDict
+from itertools import islice
 import json
 import re
 
 EVENT_NAME = re.compile(r'^[a-z][a-z0-9_]*(\.[a-z0-9_]+)+$')
 EMPTY = {'events': 0, 'commands': {}, 'views': {}, 'intents': {}}
 
+_EVENT_KIND = {'command': 'commands', 'view': 'views', 'intent': 'intents'}
+_ADD_EVENTS = frozenset(('view.made', 'command.made', 'intent.declared'))
+_RET_EVENTS = frozenset(('view.retired', 'command.retired', 'intent.closed'))
+
+_MAX_HISTORIES = 64
+_MAX_FOLDS_PER_HISTORY = 8
+_MIRROR_CACHE = OrderedDict()  # id(history) -> (history, mirror_list)
+_FOLD_CACHE = OrderedDict()    # id(history) -> [history, OrderedDict[fn_key -> entry], last_entry]
+_LAST_HID = None
+_LAST_HREC = None
+
+
+def _clone_json(value):
+    t = type(value)
+    if t is str or t is int or t is float or t is bool or value is None:
+        return value
+    if t is dict:
+        out = {}
+        for k, v in value.items():
+            if type(k) is not str:
+                return json.loads(json.dumps(value))
+            vt = type(v)
+            if vt is str or vt is int or vt is float or vt is bool or v is None:
+                out[k] = v
+            else:
+                out[k] = _clone_json(v)
+        return out
+    if t is list:
+        out = []
+        for item in value:
+            it = type(item)
+            if it is str or it is int or it is float or it is bool or item is None:
+                out.append(item)
+            else:
+                out.append(_clone_json(item))
+        return out
+    return json.loads(json.dumps(value))
+
+
+def _fn_key(fn):
+    code = getattr(fn, '__code__', None)
+    if code is None:
+        return ('id', id(fn))
+    closure = getattr(fn, '__closure__', None)
+    if closure:
+        try:
+            cells = tuple(c.cell_contents for c in closure)
+        except Exception:
+            return ('id', id(fn))
+    else:
+        cells = ()
+    defaults = getattr(fn, '__defaults__', None)
+    kwdefaults = getattr(fn, '__kwdefaults__', None)
+    try:
+        hash(defaults)
+        if kwdefaults:
+            kw = tuple(sorted(kwdefaults.items()))
+            hash(kw)
+        else:
+            kw = ()
+    except TypeError:
+        return ('id', id(fn))
+    return ('code', code.co_code, code.co_consts, code.co_names, defaults, kw, cells)
+
+
+def _register_mirror(history):
+    hid = id(history)
+    mirror = list(history)
+    _MIRROR_CACHE[hid] = (history, mirror)
+    _MIRROR_CACHE.move_to_end(hid)
+    while len(_MIRROR_CACHE) > _MAX_HISTORIES:
+        _MIRROR_CACHE.popitem(last=False)
+    return mirror
+
+
+def _get_source(history):
+    t = type(history)
+    if t is list or t is tuple:
+        return history
+    if isinstance(history, (list, tuple)):
+        return history
+    if hasattr(history, '__getitem__') and hasattr(history, '__len__'):
+        return history
+    hid = id(history)
+    rec = _MIRROR_CACHE.get(hid)
+    if rec is not None and rec[0] is history:
+        mirror = rec[1]
+        if hasattr(history, '__len__'):
+            n = len(history)
+            m = len(mirror)
+            if n == m:
+                return mirror
+            if n > m:
+                mirror.extend(islice(history, m, None))
+                return mirror
+            mirror[:] = list(history)
+            return mirror
+        return None
+    return None
+
 
 def project(history, initial, update, answer=lambda knowledge, _=(): knowledge, args=()):
     """To know something, describe how each event changes what you know."""
-    knowledge = initial()
-    for event in history:
-        knowledge = update(knowledge, event)
+    global _LAST_HID, _LAST_HREC
+
+    t = type(history)
+    if t is list or t is tuple:
+        source = history
+    else:
+        source = _get_source(history)
+        if source is None:
+            knowledge = initial()
+            for event in history:
+                knowledge = update(knowledge, event)
+            return answer(knowledge, args)
+
+    hid = id(history)
+    n = len(source)
+    if hid == _LAST_HID and _LAST_HREC is not None and _LAST_HREC[0] is history:
+        hrec = _LAST_HREC
+        folds = hrec[1]
+    else:
+        hrec = _FOLD_CACHE.get(hid)
+        if hrec is None or hrec[0] is not history:
+            folds = OrderedDict()
+            hrec = [history, folds, None]
+            _FOLD_CACHE[hid] = hrec
+            _FOLD_CACHE.move_to_end(hid)
+            while len(_FOLD_CACHE) > _MAX_HISTORIES:
+                _FOLD_CACHE.popitem(last=False)
+        else:
+            folds = hrec[1]
+            _FOLD_CACHE.move_to_end(hid)
+        _LAST_HID = hid
+        _LAST_HREC = hrec
+
+    # Fastest path: check the last-used fold entry for this history.
+    entry = hrec[2]
+    if entry is None or entry['initial'] is not initial or entry['update'] is not update:
+        entry = None
+        for candidate in folds.values():
+            if candidate['initial'] is initial and candidate['update'] is update:
+                entry = candidate
+                break
+
+        if entry is None:
+            fkey = (_fn_key(initial), _fn_key(update))
+            entry = folds.get(fkey)
+            if entry is None:
+                entry = {
+                    'initial': initial,
+                    'update': update,
+                    'knowledge': initial(),
+                    'offset': 0,
+                    'first': None,
+                    'last': None,
+                }
+                folds[fkey] = entry
+                while len(folds) > _MAX_FOLDS_PER_HISTORY:
+                    folds.popitem(last=False)
+            else:
+                entry['initial'] = initial
+                entry['update'] = update
+                folds.move_to_end(fkey)
+        hrec[2] = entry
+
+    offset = entry['offset']
+    if (n < offset
+            or (offset > 0 and (source[0] is not entry['first']
+                                or source[offset - 1] is not entry['last']))):
+        knowledge = initial()
+        offset = 0
+        entry['first'] = None
+        entry['last'] = None
+    else:
+        knowledge = entry['knowledge']
+
+    if offset < n:
+        for i in range(offset, n):
+            knowledge = update(knowledge, source[i])
+        if offset == 0:
+            entry['first'] = source[0]
+        entry['last'] = source[n - 1]
+        entry['offset'] = n
+        entry['knowledge'] = knowledge
+
     return answer(knowledge, args)
 
 
 def canonical(event, by, via):
-    if not isinstance(event, dict) or 'payload' not in event: raise ValueError('need name and payload')
+    if type(event) is not dict and not isinstance(event, dict):
+        raise ValueError('need name and payload')
+    if 'payload' not in event:
+        raise ValueError('need name and payload')
     name = event.get('name')
-    if not isinstance(name, str) or not EVENT_NAME.match(name): raise ValueError(f'bad event name: {name!r}')
-    return {'by': by, 'via': via, 'name': name, 'payload': json.loads(json.dumps(event['payload']))}
+    if type(name) is not str or not EVENT_NAME.match(name):
+        raise ValueError(f'bad event name: {name!r}')
+    return {'by': by, 'via': via, 'name': name, 'payload': _clone_json(event['payload'])}
 
 
 def evolve(state, event):
     """Self is itself an incremental fold of its own history."""
+    name = event['name']
+    if name == 'embody.step' or name == 'embody.wake':
+        return {**state, 'events': state['events'] + 1}
     next_state = {**state, 'events': state['events'] + 1}
-    name, p = event['name'], event['payload']
+    p = event['payload']
     if event.get('via') == 'account' or not isinstance(p, dict) or 'name' not in p:
         return next_state
-    kind = {'command': 'commands', 'view': 'views', 'intent': 'intents'}.get(name.split('.')[0])
-    if name in ('view.made', 'command.made', 'intent.declared'):
+    kind = _EVENT_KIND.get(name.split('.', 1)[0])
+    if name in _ADD_EVENTS:
         return {**next_state, kind: {**state[kind], p['name']: p}}
-    if name in ('view.retired', 'command.retired', 'intent.closed'):
+    if name in _RET_EVENTS:
         return {**next_state, kind: {k: v for k, v in state[kind].items() if k != p['name']}}
     return next_state
 
@@ -43,29 +232,42 @@
 
     def __init__(self, history, execute=None, by='mind'):
         self.history, self.execute, self.by = history, execute, by
+        self._mirror = _register_mirror(history)
         self.state = project(history, lambda: EMPTY, evolve)
 
     def hear(self, *events, via='hear'):
+        if not events:
+            return []
         batch = [canonical(e, self.by, via) for e in events]
-        committed = self.history.append(batch) if batch else []
-        for event in committed:
-            self.state = evolve(self.state, event)
+        committed = self.history.append(batch)
+        if committed:
+            self._mirror.extend(committed)
+            state = self.state
+            for event in committed:
+                state = evolve(state, event)
+            self.state = state
         return committed
 
     def make(self, kind, name, summary, source, brief=False):
-        if kind not in ('view', 'command'): raise ValueError(kind)
+        if kind not in ('view', 'command'):
+            raise ValueError(kind)
         p = {'name': name, 'summary': summary, 'source': source, **({'brief': True} if brief else {})}
         return self.hear({'name': f'{kind}.made', 'payload': p})
+
     def retire(self, kind, name):
-        if kind not in ('view', 'command'): raise ValueError(kind)
+        if kind not in ('view', 'command'):
+            raise ValueError(kind)
         return self.hear({'name': f'{kind}.retired', 'payload': {'name': name}})
+
     def want(self, name, summary, detail=''):
         return self.hear({'name': 'intent.declared', 'payload': {'name': name, 'summary': summary, 'detail': detail}})
+
     def close(self, name, outcome, reason=''):
         return self.hear({'name': 'intent.closed', 'payload': {'name': name, 'outcome': outcome, 'reason': reason}})
 
     def view(self, name, *args):
-        if name == 'log' and name not in self.views: return list(self.history)
+        if name == 'log' and name not in self.views:
+            return list(self.history)
         return self.execute.read(self.views[name], self.history, args)
 
     def run(self, name, *args):
@@ -84,13 +286,16 @@
         if name:
             kind, _, key = name.partition('/')
             hit = stores.get(kind, {}).get(key) or next((s[name] for s in stores.values() if name in s), None)
-            if hit is None: raise KeyError(name)
+            if hit is None:
+                raise KeyError(name)
             return hit
         projected = {}
         for v, spec in self.views.items():
             if spec.get('brief'):
-                try: projected[v] = self.view(v)
-                except Exception as err: projected[v] = f'(unavailable: {err})'
+                try:
+                    projected[v] = self.view(v)
+                except Exception as err:
+                    projected[v] = f'(unavailable: {err})'
         return {
             'events': self.state['events'],
             **{f'{k}s': {n: s.get('summary', '') for n, s in st.items()} for k, st in stores.items()},
```

### `high_throughput_fold` · `MUTABLE` · `embody.py` (2165B changed, `rev-002`)

```diff
--- rev-000/embody.py
+++ rev-002/embody.py
@@ -8,10 +8,15 @@
 from collections import defaultdict
 from pathlib import Path
 
+_MISSING = object()
+
 
 def holds(state, expect):
-    return all(k in state and type(state[k]) is type(v) and state[k] == v
-               for k, v in expect.items())
+    for k, v in expect.items():
+        sv = state.get(k, _MISSING)
+        if sv is _MISSING or type(sv) is not type(v) or sv != v:
+            return False
+    return True
 
 
 class Loop:
@@ -21,43 +26,60 @@
 
     def observe(self, subject, state):
         bet = self.pending.get(subject)
-        if not bet:
+        if bet is None:
             return None
-        bet['within'] -= 1
-        kept = holds(state, bet['expect'])
-        if not kept and bet['within']:
+        within = bet['within'] - 1
+        bet['within'] = within
+        expect = bet['expect']
+        kept = holds(state, expect)
+        if not kept and within:
             return None
         del self.pending[subject]
-        self.score[bet['id']][0 if kept else 1] += 1
-        return {'id': bet['id'], 'expect': bet['expect'], 'kept': kept}
+        bet_id = bet['id']
+        sc = self.score[bet_id]
+        sc[0 if kept else 1] += 1
+        return {'id': bet_id, 'expect': expect, 'kept': kept}
 
     def choose(self, state, proposals):
-        best, winner = 0, None
+        best = 0
+        best_key = None
+        best_p = None
+        best_within = 0
+        score = self.score
         for key, p in proposals.items():
-            if not isinstance(p['expect'], dict) or not p['expect'] or p['act'] is None:
+            expect = p['expect']
+            if type(expect) is not dict or not expect or p['act'] is None:
                 raise ValueError(f'{key}: need an action and a nonempty expectation')
-            within, want = p.get('within', 1), p.get('want', 1)
+            within = p.get('within', 1)
+            want = p.get('want', 1)
             if type(within) is not int or within < 1 or not 0 <= want <= 1:
                 raise ValueError(f'{key}: invalid within or want')
-            kept, missed = self.score[key]
+            kept, missed = score[key]
             value = want * kept / (kept + missed)
-            if value > best and not holds(state, p['expect']):
+            if value > best and not holds(state, expect):
                 best = value
-                winner = dict(p, id=key, within=within)
+                best_key = key
+                best_p = p
+                best_within = within
+        if best_p is None:
+            return None
+        winner = dict(best_p)
+        winner['id'] = best_key
+        winner['within'] = best_within
         return winner
 
     def tick(self, state, propose):
         subject = state.get('subject', '')
         result = self.observe(subject, state)
-        wake = 'miss' if result and not result['kept'] else None
+        wake = 'miss' if result is not None and not result['kept'] else None
         bet = None
         if subject not in self.pending:
             proposals = propose(state)
             if proposals is not None:  # null means the job is done
                 bet = self.choose(state, proposals)
-                if bet:
+                if bet is not None:
                     self.pending[subject] = bet.copy()
-                elif not wake:
+                elif wake is None:
                     wake = 'empty'
         return {'state': state, 'result': result, 'bet': bet, 'wake': wake}
```

### `delayed_multi_act` · `MUTABLE` · `embody.py` (2284B changed, `rev-002`)

```diff
--- rev-000/embody.py
+++ rev-002/embody.py
@@ -10,8 +10,13 @@
 
 
 def holds(state, expect):
-    return all(k in state and type(state[k]) is type(v) and state[k] == v
-               for k, v in expect.items())
+    for k, v in expect.items():
+        if k not in state:
+            return False
+        sv = state[k]
+        if type(sv) is not type(v) or sv != v:
+            return False
+    return True
 
 
 class Loop:
@@ -20,16 +25,29 @@
         self.score = defaultdict(lambda: [1, 1])  # kept, missed
 
     def observe(self, subject, state):
-        bet = self.pending.get(subject)
-        if not bet:
+        bets = self.pending.get(subject)
+        if not bets:
             return None
-        bet['within'] -= 1
-        kept = holds(state, bet['expect'])
-        if not kept and bet['within']:
-            return None
-        del self.pending[subject]
-        self.score[bet['id']][0 if kept else 1] += 1
-        return {'id': bet['id'], 'expect': bet['expect'], 'kept': kept}
+        remaining = []
+        first_resolved = None
+        first_miss = None
+        for bet in bets:
+            bet['within'] -= 1
+            kept = holds(state, bet['expect'])
+            if kept or bet['within'] <= 0:
+                self.score[bet['id']][0 if kept else 1] += 1
+                res = {'id': bet['id'], 'expect': bet['expect'], 'kept': kept}
+                if first_resolved is None:
+                    first_resolved = res
+                if not kept and first_miss is None:
+                    first_miss = res
+            else:
+                remaining.append(bet)
+        if remaining:
+            self.pending[subject] = remaining
+        else:
+            del self.pending[subject]
+        return first_miss if first_miss is not None else first_resolved
 
     def choose(self, state, proposals):
         best, winner = 0, None
@@ -51,14 +69,13 @@
         result = self.observe(subject, state)
         wake = 'miss' if result and not result['kept'] else None
         bet = None
-        if subject not in self.pending:
-            proposals = propose(state)
-            if proposals is not None:  # null means the job is done
-                bet = self.choose(state, proposals)
-                if bet:
-                    self.pending[subject] = bet.copy()
-                elif not wake:
-                    wake = 'empty'
+        proposals = propose(state)
+        if proposals is not None:  # null means the job is done
+            bet = self.choose(state, proposals)
+            if bet:
+                self.pending.setdefault(subject, []).append(bet.copy())
+            elif not wake:
+                wake = 'empty'
         return {'state': state, 'result': result, 'bet': bet, 'wake': wake}
 
     def replay(self, events):
@@ -70,7 +87,7 @@
             subject = step['state'].get('subject', '')
             self.observe(subject, step['state'])
             if step['bet']:
-                self.pending[subject] = step['bet']
+                self.pending.setdefault(subject, []).append(step['bet'].copy())
 
 
 def propose(state):
```

