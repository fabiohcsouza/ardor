"""The notification service (`org.freedesktop.Notifications`) over libgio, through `ctypes`.

PySide6 cannot put a D-Bus `u` or `a{sv}` in a call. libgio can, and it is installed with GLib itself (no program and
no Python package needed). One connection sends the calls and hears the answers: GNOME sends `ActionInvoked` and
`NotificationClosed` only to the connection that called `Notify`. The signals are delivered by `dispatch`, on the
thread that calls it.
"""

from __future__ import annotations

import ctypes
import re
from collections.abc import Callable
from ctypes import c_char_p, c_int, c_size_t, c_uint, c_uint32, c_void_p
from functools import cache

from ...desktop import log

LIBRARY: str = "libgio-2.0.so.0"
SERVICE = "org.freedesktop.Notifications"
PATH = "/org/freedesktop/Notifications"
CALL_TIMEOUT_MS = 1000  # a stuck notification daemon must not freeze the window
SERVER_TIMEOUT = -1  # the server decides how long it stays
NO_TIMEOUT = 0  # it stays until answered
URGENT = "{'urgency': <byte 2>}"  # servers keep only a critical one on screen
BUS_SESSION = 2  # G_BUS_TYPE_SESSION
NO_AUTO_START = 1  # G_DBUS_CALL_FLAGS_NO_AUTO_START: a service that is not running is not started
SIGNALS = {b"ActionInvoked": b"(us)", b"NotificationClosed": b"(uu)"}  # the types each one carries
type OnSignal = Callable[[int, str | None], None]  # the notification's id, and the action (None: it closed)

_CALLBACK = ctypes.CFUNCTYPE(None, c_void_p, c_char_p, c_char_p, c_char_p, c_char_p, c_void_p, c_void_p)
_FUNCTIONS: dict[str, tuple[type | None, tuple[type, ...]]] = {  # name: (restype, argtypes)
    "g_bus_get_sync": (c_void_p, (c_int, c_void_p, c_void_p)),
    "g_dbus_connection_set_exit_on_close": (None, (c_void_p, c_int)),
    "g_dbus_connection_call_sync": (
        c_void_p,
        (c_void_p, c_char_p, c_char_p, c_char_p, c_char_p, c_void_p, c_char_p, c_int, c_int, c_void_p, c_void_p),
    ),
    "g_dbus_connection_signal_subscribe": (
        c_uint,
        (c_void_p, c_char_p, c_char_p, c_char_p, c_char_p, c_char_p, c_int, _CALLBACK, c_void_p, c_void_p),
    ),
    "g_variant_parse": (c_void_p, (c_char_p, c_char_p, c_void_p, c_void_p, c_void_p)),
    "g_variant_print": (c_void_p, (c_void_p, c_int)),
    "g_variant_get_type_string": (c_char_p, (c_void_p,)),
    "g_variant_get_child_value": (c_void_p, (c_void_p, c_size_t)),
    "g_variant_get_uint32": (c_uint32, (c_void_p,)),
    "g_variant_get_string": (c_char_p, (c_void_p, c_void_p)),
    "g_variant_unref": (None, (c_void_p,)),
    "g_free": (None, (c_void_p,)),
    "g_main_context_new": (c_void_p, ()),
    "g_main_context_push_thread_default": (None, (c_void_p,)),
    "g_main_context_pop_thread_default": (None, (c_void_p,)),
    "g_main_context_iteration": (c_int, (c_void_p, c_int)),
}


@cache
def _gio() -> ctypes.CDLL | None:
    """libgio with its functions declared, or None (said once a process)."""
    try:
        gio = ctypes.CDLL(LIBRARY)
    except OSError:
        log.warning(
            "notify: the library `%s` is missing (package `libglib2.0-0` on Debian and Ubuntu); notifications go to "
            "the tray icon or to a toast, without buttons",
            LIBRARY,
        )
        return None
    for name, (restype, argtypes) in _FUNCTIONS.items():
        function = getattr(gio, name)
        function.restype, function.argtypes = restype, argtypes
    return gio


def gvariant(text: str) -> str:
    """`text` as a GVariant string literal."""
    return "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"


def notify_args(
    name: str, *, replaces: int, icon: str, title: str, text: str, actions: list[str], stay: bool
) -> list[str]:
    """The arguments of `Notify(susssasa{sv}i)` in GVariant text, every string quoted."""
    listed = "[" + ", ".join(gvariant(a) for a in actions) + "]"
    return [
        gvariant(name),
        str(replaces),
        gvariant(icon),
        gvariant(title),
        gvariant(text),
        listed,
        URGENT if stay else "{}",
        str(NO_TIMEOUT if stay else SERVER_TIMEOUT),
    ]


class Bus:
    """A connection to the session bus that calls the service and listens to it."""

    def __init__(self, gio: ctypes.CDLL, connection: int, on_signal: OnSignal) -> None:
        self.gio, self.connection, self.on_signal = gio, connection, on_signal
        self.callback = _CALLBACK(self._signal)  # kept: C holds only the pointer
        self.context = gio.g_main_context_new()
        gio.g_main_context_push_thread_default(self.context)  # the signals queue here, for `dispatch`
        try:
            gio.g_dbus_connection_signal_subscribe(
                connection, SERVICE.encode(), SERVICE.encode(), None, PATH.encode(), None, 0, self.callback, None, None
            )
        finally:
            gio.g_main_context_pop_thread_default(self.context)

    def capabilities(self) -> str:
        """What the service says it can do, as printed; "" when it does not answer."""
        return self._call("GetCapabilities", "()", [])

    def notify(self, args: list[str]) -> int:
        """Call `Notify`: the id the service returns, or 0."""
        found = re.search(r"uint32 (\d+)", self._call("Notify", "(susssasa{sv}i)", args))
        return int(found[1]) if found else 0

    def close(self, nid: int) -> bool:
        return bool(self._call("CloseNotification", "(u)", [str(nid)]))

    def dispatch(self) -> None:
        """Deliver the signals that arrived, without waiting for more."""
        while self.gio.g_main_context_iteration(self.context, 0):
            pass

    def _call(self, method: str, signature: str, args: list[str]) -> str:
        """The service's answer as GVariant text, or "" when the call fails."""
        text = f"({', '.join(args)}{',' if len(args) == 1 else ''})"
        parameters = self.gio.g_variant_parse(signature.encode(), text.encode(), None, None, None)
        if not parameters:
            return ""
        try:
            reply = self.gio.g_dbus_connection_call_sync(
                self.connection,
                SERVICE.encode(),
                PATH.encode(),
                SERVICE.encode(),
                method.encode(),
                parameters,
                None,
                NO_AUTO_START,
                CALL_TIMEOUT_MS,
                None,
                None,
            )
        finally:
            self.gio.g_variant_unref(parameters)
        return self._take_text(reply) if reply else ""

    def _take_text(self, reply: int) -> str:
        """`reply` as GVariant text; frees it."""
        printed = self.gio.g_variant_print(reply, 1)
        try:
            return ctypes.string_at(printed).decode(errors="replace")
        finally:
            self.gio.g_free(printed)
            self.gio.g_variant_unref(reply)

    def _signal(
        self,
        _connection: int,
        _sender: bytes,
        _path: bytes,
        _interface: bytes,
        name: bytes,
        parameters: int,
        _data: int,
    ) -> None:
        if self.gio.g_variant_get_type_string(parameters) != SIGNALS.get(name):
            return
        first, second = (self.gio.g_variant_get_child_value(parameters, n) for n in (0, 1))
        try:
            action = None
            if name == b"ActionInvoked":
                action = self.gio.g_variant_get_string(second, None).decode(errors="replace")
            self.on_signal(self.gio.g_variant_get_uint32(first), action)
        finally:
            self.gio.g_variant_unref(first)
            self.gio.g_variant_unref(second)


def connect(on_signal: OnSignal) -> Bus | None:
    """A `Bus` on the session bus, or None without libgio or without a bus."""
    if (gio := _gio()) is None:
        return None
    connection = gio.g_bus_get_sync(BUS_SESSION, None, None)
    if not connection:
        return None
    gio.g_dbus_connection_set_exit_on_close(connection, 0)  # the default ends the app when the bus goes away
    return Bus(gio, connection, on_signal)
