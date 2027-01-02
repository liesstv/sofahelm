"""Exercise startup display selection without opening a GTK session."""
import ast
import os
import pathlib
import subprocess
from unittest.mock import Mock, patch

source = pathlib.Path(__file__).resolve().parents[1] / "deploy" / "endpoint.py"
block, = [node for node in ast.parse(source.read_text()).body
          if isinstance(node, ast.If) and "SOFAHELM_MIRROR" in ast.unparse(node.test)]
startup = compile(ast.Module([block], type_ignores=[]), str(source), "exec")

for states, mirror, expected in [
    (["connected"], "0", "HDMI-1"),
    (["disconnected", "connected"], "0", "HDMI-2"),
    (["disconnected"], "0", None),
    (["connected"], "1", None),
]:
    files = {pathlib.Path(f"card1-HDMI-A-{n}/status"): state for n, state in enumerate(states, 1)}
    run = Mock(return_value=subprocess.CompletedProcess([], 0))
    with patch.dict(os.environ, SOFAHELM_MIRROR=mirror), \
         patch.object(pathlib.Path, "glob", return_value=list(files)), \
         patch.object(pathlib.Path, "read_text", lambda p: files[p]), \
         patch.object(subprocess, "run", run):
        exec(startup)
    if expected:
        assert run.call_count == 1 and run.call_args.args[0][-1] == expected
    else:
        run.assert_not_called()
