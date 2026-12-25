# Coffee miss, kitchen 28

Start 06:21:15, first cause found 06:27:13, second cause found and patch final 06:31:44 (UTC, 25 Dec). Last check done 06:36:09.

**Cause.** During the first view `Works.spot` hides everything more than 0.50 m to the side, so the real buttons (13 votes, about 0.5 m aside) were filtered out, a ghost with 2 votes 25 cm beside the machine was taken, and the walk then locks onto what was taken.
With that mended, the first dab stopped 4 to 5 cm before the button: the force zero was read while the arm was still settling, and the end of that pull counted as a touch.

**Visits** (45 s cap unless noted)
- 28 coffee, untouched body: missed
- 28 coffee, 12 s, temporary eye logging (removed): missed, diagnosis only
- 28 coffee, works.py mended: missed, right machine, first dab stopped short
- 28 coffee, both mended: held at 11.9 s
- 25 coffee: held at 11.7 s
- 34 faucet: held at 14.2 s

**Limits.** One seed each. The view change also reaches the faucet (kitchen 34 only checked); microwave, doors and drawers keep their old rule. The saved log has no eye candidates, so the same ghost choice there is inferred.

```diff
diff -ru -x __pycache__ body.orig/coffee.py body/coffee.py
--- body.orig/coffee.py	2026-12-25 04:02:00.572558501 +0000
+++ body/coffee.py	2026-12-25 06:31:44.734662674 +0000
@@ -84,9 +84,9 @@
         self._go(self.at(dx, y, dz), R, speed=0.45)
         yield from self._arrive(2.5, 0.012)
         yield from self._wait(0.08)
-        zero = self.force()[1]
+        zero = min(self.force()[1], 0.0)                     # still settling, the arm may read a pull: its end is not a touch
         self._go(self.at(dx, self.DEEP, dz), R, speed=self.SPEED)
         hit = yield from self._guarded(lambda: self.force()[1] - zero < -self.PRESSED, ticks=8)
         p = self.here()
-        self.say("touch", hit=hit, here=p.round(3).tolist(), push=self.force().round(1).tolist())
+        self.say("touch", hit=hit, here=p.round(3).tolist(), push=self.force().round(1).tolist(), zero=zero)
         return hit, min(p[1], 0.02) - 0.03
diff -ru -x __pycache__ body.orig/works.py body/works.py
--- body.orig/works.py	2026-12-25 04:02:00.576638024 +0000
+++ body/works.py	2026-12-25 06:27:13.930050614 +0000
@@ -99,7 +99,8 @@
                 continue
             d = p[:2] - self.start
             ahead, side = d @ (c, n), abs(d @ (-n, c))
-            near = 0.2 < math.hypot(ahead, side) < 1.8 if k.lean else 0.2 < ahead < 1.8 and side < (WIDE if self.phase == "look" and looks < 1 else WIDER)
+            wide = WIDE if k.corner and self.phase == "look" and looks < 1 else WIDER      # neighbours are for later; where there is only one, hiding it leaves a ghost to be found
+            near = 0.2 < math.hypot(ahead, side) < 1.8 if k.lean else 0.2 < ahead < 1.8 and side < wide
             if not (near and doubt < (SURE if early else 2 * SURE)):
                 continue
             if k.kind == "drawer" and p[2] < LOW and early:               # the top one hides under the chin at first: do not settle for one below it
```
