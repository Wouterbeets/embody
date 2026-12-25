"""Scenes without their pictures, for bodies that never look: every texture becomes one grey dot. Nothing that can be touched changes."""
import re


def undress(xml):
    def grey(m):
        keep = dict(re.findall(r'(name|type)="([^"]*)"', m[0]))
        return f'<texture name="{keep["name"]}" type="{keep.get("type", "cube")}" builtin="flat" rgb1=".5 .5 .5" width="2" height="{12 if keep.get("type", "cube") != "2d" else 2}"/>'
    return re.sub(r'<texture [^>]*?file[a-z]*="[^>]*?/>', grey, xml)


def without_textures():
    import mujoco
    from robosuite.utils import binding_utils
    real = binding_utils.MjSim.from_xml_string.__func__
    binding_utils.MjSim.from_xml_string = classmethod(lambda cls, xml, *a, **k: real(cls, undress(xml), *a, **k))
