"""Copy the export's model folder with every mesh cut to an eighth of its faces, so that software rendering is quick.

    python thin_meshes.py path/to/model ~/g1_film        # needs: pip install trimesh fast-simplification
"""
import shutil
import sys
from pathlib import Path

import trimesh

src, dst = map(Path, sys.argv[1:])
(dst / "meshes").mkdir(parents=True, exist_ok=True)
shutil.copy(src / "g1_raw.xml", dst)
for f in (src / "meshes").iterdir():
    m = trimesh.load(f, force="mesh")
    m.merge_vertices()
    if len(m.faces) > 3000:
        m = m.simplify_quadric_decimation(face_count=max(2500, len(m.faces) // 8))
    m.export(dst / "meshes" / f.name)
