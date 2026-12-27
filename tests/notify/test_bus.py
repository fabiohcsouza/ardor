"""`notify` on Linux, end to end on a private bus without the `gdbus` program. Nothing reaches the real desktop."""

import asyncio
import os
import shutil
import sys
from pathlib import Path

import pytest

RUN_SESSION, DAEMON = shutil.which("dbus-run-session"), shutil.which("dbus-daemon")
pytestmark = pytest.mark.skipif(
    sys.platform != "linux" or not (RUN_SESSION and DAEMON), reason="needs Linux and dbus-run-session"
)
# no service directory: nothing installed on the machine can be started by a call on this bus
CONFIG = """<busconfig><type>session</type><listen>unix:tmpdir=/tmp</listen>
<policy context="default"><allow send_destination="*"/><allow eavesdrop="true"/><allow own="*"/></policy>
</busconfig>"""
CASES = (
    "buttons",
    "replace",
    "replace_expired",
    "dismiss",
    "stay",
    "quitting",
    "quitting_stuck",
    "text",
    "markup",
    "no_service",
    "stuck",
    "stuck_notify",
    "no_libgio",
    "made_in_a_worker",
    "bus_gone",
)


async def run(command: list[str], env: dict[str, str]) -> str:
    """Everything the command printed."""
    pipe = asyncio.subprocess.PIPE
    process = await asyncio.create_subprocess_exec(*command, env=env, stdout=pipe, stderr=asyncio.subprocess.STDOUT)
    output, _ = await asyncio.wait_for(process.communicate(), 60)
    return output.decode(errors="replace")


@pytest.mark.parametrize("case", CASES)
def test_notify_on_a_private_bus(case: str, tmp_path: Path):
    config = tmp_path / "bus.conf"
    config.write_text(CONFIG)
    env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS")}
    env |= {"QT_QPA_PLATFORM": "offscreen", "PATH": str(tmp_path), "XDG_RUNTIME_DIR": str(tmp_path)}
    scenario = str(Path(__file__).with_name("scenario.py"))
    command = [str(RUN_SESSION), f"--config-file={config}", f"--dbus-daemon={DAEMON}", "--"]
    output = asyncio.run(run([*command, sys.executable, scenario, case], env))
    assert "\npassed\n" in f"\n{output}", output
