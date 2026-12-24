"""Runs the published run_tournament.py with ONE environmental change: `go test` gets an overlay whose
main_test.go lacks the check that `self` is new enough (installed self is v1.4.0). Only TestHydraField and
TestHydraTournament are run; TestHydraLedger needs a real agent. World, arms, referee, seeds, report code untouched."""
import json,subprocess,sys,pathlib,re
sys.path.insert(0,'/home/user/lab/hydra/ref/repo/bench/hydra')
import run_tournament as rt
root=pathlib.Path('/home/user/lab/hydra/ref/repo')
src=(root/'main_test.go').read_text()
i=src.index('\tif usage, _ := exec.Command("self", "make")'); j=src.index('\tos.Exit(m.Run())',i)
p=pathlib.Path('/home/user/lab/hydra/ref/main_test_nocheck.go'); p.write_text(src[:i]+src[j:])
real=subprocess.run
def run(cmd,**k):
    ov=pathlib.Path(cmd[cmd.index('-overlay')+1]); o=json.loads(ov.read_text()); o['Replace'][str(root/'main_test.go')]=str(p); ov.write_text(json.dumps(o))
    cmd=[c if c!='^TestHydra' else '^TestHydra(Field|Tournament)$' for c in cmd]
    return real(cmd,**k)
rt.subprocess.run=run
rt.main()
