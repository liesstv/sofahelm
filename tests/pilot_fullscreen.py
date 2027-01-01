"""Test the GTK launcher's Nebula toggle without starting a desktop session."""
import ast
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.parse import urlsplit

tree=ast.parse(Path("deploy/endpoint.py").read_text())
function=next(n for n in tree.body if getattr(n,"name","")=="nebula_fullscreen")
exec(compile(ast.Module(body=[function],type_ignores=[]),"endpoint","exec"))
Atspi=SimpleNamespace(CoordType=SimpleNamespace(WINDOW=1),StateType=SimpleNamespace(SHOWING=1))

def node(role,w,h):
    n=Mock()
    n.get_role_name.return_value=role
    n.get_extents.return_value=SimpleNamespace(x=0,y=0,width=w,height=h)
    return n

doc=node("document web",1920,1080)
doc.get_document_attributes.return_value={"URI":"https://nebula.tv/videos/example"}
video=node("video",1920,1080)
button=node("button",48,72)
button.get_name.return_value="Full screen"
button.do_action.return_value=True
recent=SimpleNamespace(descendants=lambda n,b: [video,button] if n is doc else [doc])
assert nebula_fullscreen(True,"/videos/example")
button.do_action.assert_not_called()
video=node("video",1280,720)
assert not nebula_fullscreen(True,"/videos/other")
button.do_action.assert_not_called()
assert nebula_fullscreen(True,"/videos/example")
button.do_action.assert_called_once_with(0)
