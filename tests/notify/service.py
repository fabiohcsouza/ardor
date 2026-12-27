"""A fake `org.freedesktop.Notifications` for a private bus (libgio, like the code under test).

Run as a script: `service.py MODE [CAPABILITY ...]`. MODE is `ok`, `stuck` (answers nothing), `stuck-notify`
(answers only `GetCapabilities`) or `stuck-close` (answers all but `CloseNotification`). It prints "ready", then one
JSON line per call. It reads from stdin `SIGNAL ID VALUE DESTINATION`: DESTINATION `caller` sends to whoever called
`Notify` last (as GNOME does), `all` broadcasts.
"""

from __future__ import annotations

import ctypes
import io
import json
import select
import sys
from ctypes import c_char_p, c_int, c_size_t, c_uint32, c_void_p
from itertools import count

NAME = b"org.freedesktop.Notifications"
PATH = b"/org/freedesktop/Notifications"
XML = b"""<node><interface name="org.freedesktop.Notifications">
<method name="GetCapabilities"><arg type="as" direction="out"/></method>
<method name="Notify">
<arg type="s" direction="in"/><arg type="u" direction="in"/><arg type="s" direction="in"/>
<arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="as" direction="in"/>
<arg type="a{sv}" direction="in"/><arg type="i" direction="in"/><arg type="u" direction="out"/>
</method>
<method name="CloseNotification"><arg type="u" direction="in"/></method>
</interface></node>"""

ALL = (b"GetCapabilities", b"Notify", b"CloseNotification")
ANSWERED = {"ok": ALL, "stuck": (), "stuck-notify": ALL[:1], "stuck-close": ALL[:2]}
METHOD = ctypes.CFUNCTYPE(None, c_void_p, c_char_p, c_char_p, c_char_p, c_char_p, c_void_p, c_void_p, c_void_p)


class VTable(ctypes.Structure):
    _fields_ = (("method_call", METHOD), ("get", c_void_p), ("set", c_void_p), ("padding", c_void_p * 8))


gio = ctypes.CDLL("libgio-2.0.so.0")
for function, restype, argtypes in (
    ("g_bus_get_sync", c_void_p, (c_int, c_void_p, c_void_p)),
    ("g_dbus_node_info_new_for_xml", c_void_p, (c_char_p, c_void_p)),
    ("g_dbus_node_info_lookup_interface", c_void_p, (c_void_p, c_char_p)),
    ("g_dbus_connection_register_object", c_uint32, (c_void_p, c_char_p, c_void_p, c_void_p) + (c_void_p,) * 3),
    (
        "g_dbus_connection_call_sync",
        c_void_p,
        (c_void_p,) + (c_char_p,) * 4 + (c_void_p,) * 2 + (c_int,) * 2 + (c_void_p,) * 2,
    ),
    ("g_dbus_connection_emit_signal", c_int, (c_void_p,) + (c_char_p,) * 4 + (c_void_p,) * 2),
    ("g_dbus_method_invocation_return_value", None, (c_void_p, c_void_p)),
    ("g_variant_parse", c_void_p, (c_char_p, c_char_p, c_void_p, c_void_p, c_void_p)),
    ("g_variant_n_children", c_size_t, (c_void_p,)),
    ("g_variant_get_child_value", c_void_p, (c_void_p, c_size_t)),
    ("g_variant_get_string", c_char_p, (c_void_p, c_void_p)),
    ("g_variant_get_uint32", c_uint32, (c_void_p,)),
    ("g_variant_print", c_char_p, (c_void_p, c_int)),
    ("g_main_context_iteration", c_int, (c_void_p, c_int)),
):
    getattr(gio, function).restype, getattr(gio, function).argtypes = restype, argtypes


def variant(signature: str, text: str) -> int:
    return gio.g_variant_parse(signature.encode(), text.encode(), None, None, None)


def child(value: int, n: int) -> int:
    return gio.g_variant_get_child_value(value, n)


def string(value: int) -> str:
    return gio.g_variant_get_string(value, None).decode()


def say(line: str) -> None:
    print(line, flush=True)


def serve(mode: str, capabilities: list[str]) -> None:
    ids = count(1)
    callers: list[bytes] = []

    def call(_conn, sender, _path, _iface, method, params, invocation, _data) -> None:
        record: dict = {"method": method.decode()}
        if method == b"Notify":
            replaces = gio.g_variant_get_uint32(child(params, 1))
            nid = replaces or next(ids)
            actions = child(params, 5)
            record |= {
                "name": string(child(params, 0)),
                "replaces": replaces,
                "icon": string(child(params, 2)),
                "title": string(child(params, 3)),
                "text": string(child(params, 4)),
                "actions": [string(child(actions, n)) for n in range(gio.g_variant_n_children(actions))],
                "hints": gio.g_variant_print(child(params, 6), 1).decode(),
                "timeout": gio.g_variant_print(child(params, 7), 0).decode(),
                "id": nid,
            }
            callers.append(sender)
            answer = variant("(u)", f"({nid},)")
        elif method == b"CloseNotification":
            record["id"] = gio.g_variant_get_uint32(child(params, 0))
            answer = variant("()", "()")
        else:
            answer = variant("(as)", f"({json.dumps(capabilities)},)" if capabilities else "(@as [],)")
        say(json.dumps(record))
        if method in ANSWERED[mode]:
            gio.g_dbus_method_invocation_return_value(invocation, answer)

    bus = gio.g_bus_get_sync(2, None, None)
    node = gio.g_dbus_node_info_new_for_xml(XML, None)
    vtable = VTable(METHOD(call))
    interface = gio.g_dbus_node_info_lookup_interface(node, NAME)
    assert gio.g_dbus_connection_register_object(bus, PATH, interface, ctypes.byref(vtable), None, None, None)
    assert gio.g_dbus_connection_call_sync(
        bus,
        b"org.freedesktop.DBus",
        b"/org/freedesktop/DBus",
        b"org.freedesktop.DBus",
        b"RequestName",
        variant("(su)", f"('{NAME.decode()}', 0)"),
        None,
        0,
        5000,
        None,
        None,
    )
    commands = io.FileIO(0, closefd=False)  # unbuffered: `select` must see each waiting line
    say("ready")
    while True:
        gio.g_main_context_iteration(None, 0)
        if not select.select([commands], [], [], 0.005)[0]:
            continue
        line = commands.readline().decode()
        if not line:
            return
        signal, nid, value, destination = line.split()
        parameters = variant("(us)", f"({nid}, '{value}')") if signal == "ActionInvoked" else None
        parameters = parameters or variant("(uu)", f"({nid}, {value})")
        to = callers[-1] if destination == "caller" else None
        assert gio.g_dbus_connection_emit_signal(bus, to, PATH, NAME, signal.encode(), parameters, None)


if __name__ == "__main__":
    serve(sys.argv[1], sys.argv[2:])
