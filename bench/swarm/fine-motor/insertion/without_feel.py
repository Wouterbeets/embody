"""The same body, but it ignores what the closed jaws say about the eyes' bias. Only for the comparison in REPORT.md."""
import body


class Numb(body.Sight):
    def correct(self, pos, rot):
        self.sure = True


class Body(body.Body):
    def reset(self, obs, world):
        super().reset(obs, world)
        self.eye = {s: Numb() for s in 'LR'}
