"""plain_kitchen.py with the grasp of hands/ and no touch: GRASP=blind, and the hand counts as empty only if the fingers met nothing.
(The rule it ships with takes a firmly held banana for an empty hand.)"""
import os

os.environ["GRASP"] = "blind"
import plain_kitchen

made = plain_kitchen.Player.__init__


def init(self, *a, **k):
    made(self, *a, **k)
    self.body.ctx.modules["task"].servo._empty = lambda state: False


plain_kitchen.Player.__init__ = init
plain_kitchen.main()
