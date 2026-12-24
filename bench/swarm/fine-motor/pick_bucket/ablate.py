"""The frozen body with one part taken out, chosen by the ABLATE variable. Used as: ABLATE=no_curl python stress.py ablate.py 1"""
import os

import body

CUT = os.environ.get('ABLATE', '')
if CUT == 'no_curl':
    body.CURL = body.HOOK
if CUT == 'no_nudges':
    body.NUDGES = body.NUDGES * 0


class Body(body.Body):
    def gripped(self):
        return CUT != 'no_contact' and super().gripped()          # without: wait a fixed 35 ticks

    def leaning(self, finger):
        return CUT != 'no_contact' and super().leaning(finger)    # without: lean a fixed, larger distance

    def steady(self, name, value, jump):
        return value if CUT == 'no_averaging' else super().steady(name, value, jump)

    def see(self, obs):
        if CUT == 'no_delay_match':
            self.trail = []
        super().see(obs)

    def propose(self, s):
        out = super().propose(s)
        if CUT == 'no_second_way' and out:
            out = dict(list(out.items())[:1])
        return out


assert CUT in ('', 'no_curl', 'no_nudges', 'no_contact', 'no_averaging', 'no_delay_match', 'no_second_way'), CUT
