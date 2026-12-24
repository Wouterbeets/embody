"""hh world: execs the static Go server so the unchanged hydra world talks to hh over stdio."""
import os
a = os.environ
os.execv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "hydra-serve"), ["hydra-serve",
    "-organs", a.get("HYDRA_ORGANS", "16"), "-seed", a.get("HYDRA_SEED", "31"), "-ticks", a.get("HYDRA_TICKS", "3200"),
    "-batch=" + a.get("HYDRA_BATCH", "false"), "-tier2=" + a.get("HYDRA_TIER2", "false")])
