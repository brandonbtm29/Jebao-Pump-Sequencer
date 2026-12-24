"""A local stand-in for the Gizwits cloud, so the pumps can be run with no internet (no Qt).

The Jebao pumps normally sign in to the Gizwits cloud and take their commands from it. With
the lab router's DNS pointing ``usapi.gizwits.com`` and ``usm2m.gizwits.com`` at the computer
that runs this, the pumps sign in here instead, and the app controls them through it.

What the pumps do (checked on the lab's pumps, 2026-12-20):

- **Sign-in lookup:** each pump asks ``GET /dev/<product_key>/device?did=<64 hex>`` on port 80
  for the address of its MQTT server (the newer firmware, GAgent 4.1.4, adds ``lan_prot_ver``;
  the older one is 4.1.2). Both only take the real cloud's reply, which is encrypted. That reply
  is never decrypted or made here: it is fetched once from the real cloud (this computer's own
  internet) and replayed as is. It names ``usm2m.gizwits.com``, which the router sends here.
  An older pump answered in plain text (``host=…&port=…``, all it got until 2.17.1) keeps asking
  and never connects. A pump that was only cut off briefly skips this step and goes straight back
  to the MQTT server it used last, which hid that until 2026-12-21.
- **MQTT:** the pumps connect (MQTT 3.1, client id = their device id), subscribe to
  ``app2dev/<did>/#`` and push their status (cmd 0x91) to ``dev2app/<did>``. A command is the
  same binary frame as on the local network (cmd 0x93: sequence number, action 01, which
  datapoints are written, the values), published to ``app2dev/<did>/<client>``; the pump answers
  cmd 0x94 with the sequence number, then pushes its new status.
- The older firmware only drives its motors while it is signed in to a cloud; signed in here
  is enough. The newer firmware runs either way.

``LocalCloud`` runs its servers in a thread of its own (its own event loop), so a busy window
never delays the pumps. Its coroutines can be awaited from the app's loop.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import socket
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import parse_qsl

log = logging.getLogger(__name__)

MAGIC = b"\x00\x00\x00\x03"
CLIENT = "jebaoseq"  # the subtopic this app publishes on (app2dev/<did>/<CLIENT>)
REAL_API = "http://usapi.gizwits.com"
HTTP_PORT, MQTT_PORT = 80, 1883
# A pump that asks for its sign-in again this soon after a replay, without connecting to
# MQTT, didn't take the saved reply: fetch a fresh one (at most every REFETCH_MIN_S per pump).
RETRY_STALE_S = 45
REFETCH_MIN_S = 600
DEFAULT_KEEPALIVE_S = 120
# The real cloud's answer to a pump's firmware check when there is no update for it (seen
# 2026-12-20). The newer firmware checks every few seconds after signing in and stops reconnecting
# until the check gets an answer; this one says "no update", so no firmware is ever offered.
NO_UPDATE = (
    "400 Bad Request",
    b'{"error_message":"Don\'t have a push rule id on device","error_code":9500,"detail_message":null}',
)


@dataclass(frozen=True)
class Layout:
    """How a product packs its datapoints. Heads 1-4 are the bools with ids 1-4 in both."""

    name: str
    flag_bytes: int  # bytes saying which datapoints a command writes
    bool_bytes: int  # packed bools at the start of the data
    writable_bytes: int  # the writable part of the data (bools first)
    heads: int = 4

    @property
    def status_bytes(self):
        return self.writable_bytes + 3  # + time1, OpenCircuit, Fault_UART


LAYOUTS = {
    "5b3c136fd4b74f3fb2a366a254c76c9a": Layout("Doser 2.4 (GAgent 4.1.2)", 3, 2, 391),
    "1aa33c38ba9d4b78a9e7796705b2fad7": Layout("Doser 2.4 WiFi+BLE (GAgent 4.1.4)", 5, 3, 789),
}
_BY_STATUS = {layout.status_bytes: pk for pk, layout in LAYOUTS.items()}


# --- Gizwits frames -------------------------------------------------------------------------


def varint(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def frame(cmd: int, payload: bytes = b"") -> bytes:
    body = b"\x00" + cmd.to_bytes(2, "big") + payload
    return MAGIC + varint(len(body)) + body


def parse_frame(data: bytes):
    """(cmd, payload) of one frame, or None if it isn't one."""
    if data[:4] != MAGIC:
        return None
    n = shift = 0
    i = 4
    while i < len(data) and shift < 28:
        b = data[i]
        n |= (b & 0x7F) << shift
        shift += 7
        i += 1
        if not b & 0x80:
            break
    else:
        return None
    body = data[i : i + n]
    if len(body) < 3 or len(body) < n:
        return None
    return int.from_bytes(body[1:3], "big"), body[3:]


def control_payload(layout: Layout, heads: dict) -> bytes:
    """Action 01 (write) setting only the given heads ({head: on})."""
    flags = values = 0
    for head, on in heads.items():
        if not 1 <= head <= layout.heads:
            raise ValueError(f"head {head} out of range")
        flags |= 1 << head
        if on:
            values |= 1 << head
    return (
        b"\x01"
        + flags.to_bytes(layout.flag_bytes, "big")
        + values.to_bytes(layout.bool_bytes, "big")
        + bytes(layout.writable_bytes - layout.bool_bytes)
    )


def heads_on(layout: Layout, data: bytes) -> set:
    bools = int.from_bytes(data[: layout.bool_bytes], "big")
    return {h for h in range(1, layout.heads + 1) if bools >> h & 1}


def heads_from_attrs(attrs: dict) -> dict:
    """{"channe2": True, ...} -> {2: True, ...}; other attributes are refused."""
    heads = {}
    for name, value in attrs.items():
        if not (name.startswith("channe") and name[6:].isdigit()):
            raise ValueError(f"local mode can't send {name!r}")
        heads[int(name[6:])] = bool(value)
    return heads


# --- MQTT (the small part of 3.1/3.1.1 the pumps use) ---------------------------------------


def _mqtt_str(data: bytes, i: int):
    n = int.from_bytes(data[i : i + 2], "big")
    return data[i + 2 : i + 2 + n], i + 2 + n


def mqtt_packet(first: int, body: bytes) -> bytes:
    return bytes([first]) + varint(len(body)) + body


def mqtt_publish(topic: str, payload: bytes) -> bytes:
    t = topic.encode()
    return mqtt_packet(0x30, len(t).to_bytes(2, "big") + t + payload)


async def _read_packet(reader):
    first = (await reader.readexactly(1))[0]
    n = shift = 0
    for _ in range(4):
        b = (await reader.readexactly(1))[0]
        n |= (b & 0x7F) << shift
        shift += 7
        if not b & 0x80:
            break
    else:
        raise ValueError("bad MQTT length")
    return first, (await reader.readexactly(n)) if n else b""


# --- the real cloud's sign-in reply, fetched once and replayed ------------------------------


def fetch_real_signin(path: str, timeout: float = 10.0):
    """The real cloud's (encrypted) answer to a pump's sign-in lookup, or None. Uses this
    computer's own internet; refuses if usapi.gizwits.com resolves to the pumps' network (the
    router's redirect), which would only ask ourselves."""
    import requests  # the app's own dependency; imported here so the module loads without it

    if not path.startswith("/dev/") or "@" in path or "//" in path:
        return None
    try:
        addr = socket.gethostbyname("usapi.gizwits.com")
    except OSError:
        return None
    if addr.startswith(("127.", "192.168.8.")):
        return None
    try:
        resp = requests.get(
            REAL_API + path,
            headers={"Cache-Control": "no-cache", "Content-Type": "application/x-www-form-urlencoded"},
            timeout=timeout,
        )
    except Exception:  # noqa: BLE001
        return None
    body = resp.text.strip() if resp.status_code == 200 else ""
    return body if body and all(c in "0123456789abcdef" for c in body) else None


class SigninCache:
    """Saved sign-in replies: {did_hex: {"body", "path", "fetched"}} in a JSON file."""

    def __init__(self, path=None):
        self.path = Path(path) if path else None
        self.data = {}
        if self.path and self.path.exists():
            try:
                self.data = json.loads(self.path.read_text(encoding="utf-8")) or {}
            except (OSError, ValueError):
                self.data = {}

    def get(self, did_hex):
        entry = self.data.get(did_hex)
        return entry.get("body") if isinstance(entry, dict) else None

    def put(self, did_hex, body, path):
        self.data[did_hex] = {"body": body, "path": path, "fetched": time.strftime("%Y-%m-%d %H:%M:%S")}
        if self.path:
            tmp = self.path.with_suffix(self.path.suffix + ".tmp")
            try:
                tmp.write_text(json.dumps(self.data, indent=1), encoding="utf-8")
                os.replace(tmp, self.path)
            except OSError as e:
                log.warning(f"Couldn't save the pumps' sign-in replies: {e}")


# --- the server ----------------------------------------------------------------------------


@dataclass
class _Pump:
    did: str
    ip: str
    writer: object
    keepalive: float
    connected_at: float
    last_rx: float
    subscribed: bool = False
    product_key: str = ""
    data: bytes = b""  # the latest status data
    status_at: float = 0.0  # when it arrived (epoch s)
    acks: dict = field(default_factory=dict)  # seq -> Future
    status_waiters: list = field(default_factory=list)


class LocalCloud:
    """See the module docstring. ``host`` is this computer's address on the pumps' network (what
    the sign-in lookup hands out); the servers listen on ``bind`` (default: ``host``).
    ``on_change()`` is called from the server's thread when a pump connects, drops, or reports
    different heads on. ``products`` maps a did to its product key when the app knows it."""

    def __init__(
        self,
        host,
        http_port=HTTP_PORT,
        mqtt_port=MQTT_PORT,
        bind=None,
        signin_cache=None,
        fetch_signin=fetch_real_signin,
        on_change=None,
        clock=time.time,
    ):
        self.host = host
        self.bind = bind or host
        self.http_port, self.mqtt_port = http_port, mqtt_port
        self.cache = signin_cache if isinstance(signin_cache, SigninCache) else SigninCache(signin_cache)
        self.fetch_signin = fetch_signin
        self.on_change = on_change
        self.clock = clock
        self.products = {}  # did -> product key (from the app's pump list)
        self.error = ""
        self.loop = None
        self._pumps = {}  # did -> _Pump (connected now)
        self._lock = threading.Lock()
        self._seq = 0
        self._replied = {}  # did_hex -> (when we answered its sign-in, from ip)
        self._fetched = {}  # did_hex -> when we last fetched it from the real cloud
        self._connected_ip_at = {}  # ip -> when a pump from it last connected to MQTT
        self._unknown_paths = set()  # requests logged once
        self._servers = []
        self._thread = None
        self._ready = threading.Event()
        self.started_at = 0.0

    # --- start / stop (from any thread) ---

    @property
    def running(self):
        return bool(self._servers) and self._thread is not None and self._thread.is_alive()

    def start(self, timeout=5.0):
        """Start listening. Returns "" or what went wrong (e.g. the port is taken)."""
        if self.running:
            return ""
        self.error = ""
        self._ready.clear()
        self._thread = threading.Thread(target=self._run, name="local-cloud", daemon=True)
        self._thread.start()
        if not self._ready.wait(timeout):
            self.error = self.error or "the local pump cloud didn't start in time"
        return self.error

    def stop(self, timeout=3.0):
        loop, thread = self.loop, self._thread
        if loop is None or thread is None:
            return
        if loop.is_running():
            loop.call_soon_threadsafe(lambda: asyncio.ensure_future(self._shutdown()))
        thread.join(timeout)
        self._servers = []

    def _run(self):
        loop = asyncio.new_event_loop()
        self.loop = loop
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._open())
        except Exception as e:  # noqa: BLE001
            self.error = self.error or f"the local pump cloud didn't start: {e}"
        self._ready.set()
        if self.error:
            loop.close()
            return
        watchdog = loop.create_task(self._watchdog())
        try:
            loop.run_forever()
        finally:
            watchdog.cancel()
            loop.run_until_complete(asyncio.sleep(0))
            loop.close()

    async def _open(self):
        for port, handler, attr in (
            (self.http_port, self._http_client, "http_port"),
            (self.mqtt_port, self._mqtt_client, "mqtt_port"),
        ):
            try:
                server = await asyncio.start_server(handler, self.bind, port)
            except OSError as e:
                self.error = f"Can't listen on {self.bind}:{port} ({e.strerror or e})"
                for s in self._servers:
                    s.close()
                self._servers = []
                return
            self._servers.append(server)
            setattr(self, attr, server.sockets[0].getsockname()[1])  # port 0 = any free port
        self.started_at = self.clock()

    async def _shutdown(self):
        for s in self._servers:
            s.close()
        for p in list(self._pumps.values()):
            p.writer.close()
        await asyncio.sleep(0.05)
        asyncio.get_running_loop().stop()

    # --- what the app reads (any thread) ---

    def online(self, did):
        with self._lock:
            return did in self._pumps

    def pumps(self):
        """Snapshot: one dict per connected pump."""
        with self._lock:
            pumps = list(self._pumps.values())
        out = []
        for p in pumps:
            layout = self._layout(p)
            out.append(
                {
                    "did": p.did,
                    "ip": p.ip,
                    "connected_at": p.connected_at,
                    "product_key": self._product(p),
                    "heads_on": sorted(heads_on(layout, p.data)) if layout and p.data else None,
                    "status_at": p.status_at,
                }
            )
        return out

    # --- what the app awaits (from its own loop) ---

    async def command(self, did, attrs, timeout=4.0):
        """Send head ON/OFF ({"channe2": True}); True once the pump acknowledged it."""
        heads = heads_from_attrs(attrs)
        return await self._call(self._command(did, heads, timeout), False)

    async def report(self, did, fresh=True, timeout=2.5):
        """The pump's latest status as the cloud gives it: {"attr": {"channe1": 0/1, …},
        "updated_at": epoch s}, or None if it isn't connected or hasn't reported."""
        return await self._call(self._report(did, fresh, timeout), None)

    async def _call(self, coro, default):
        if not self.running or self.loop is None:
            coro.close()
            return default
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is self.loop:
            return await coro
        return await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(coro, self.loop))

    # --- inside the server's loop ---

    def _product(self, p):
        if p.data and len(p.data) in _BY_STATUS:
            return _BY_STATUS[len(p.data)]
        return p.product_key or self.products.get(p.did, "")

    def _layout(self, p):
        return LAYOUTS.get(self._product(p))

    def _changed(self):
        if self.on_change:
            try:
                self.on_change()
            except Exception:  # noqa: BLE001
                log.debug("on_change failed", exc_info=True)

    def _send(self, p, topic, payload):
        try:
            p.writer.write(mqtt_publish(topic, payload))
        except Exception:  # noqa: BLE001
            p.writer.close()

    async def _command(self, did, heads, timeout):
        p = self._pumps.get(did)
        if p is None:
            return False
        layout = self._layout(p)
        if layout is None:
            await self._report(did, True, timeout)  # learn the product from its status
            layout = self._layout(p)
            if layout is None:
                log.warning(f"Local mode: don't know which kind of pump {did[:6]}… is")
                return False
        loop = asyncio.get_running_loop()
        for _attempt in range(2):
            if self._pumps.get(did) is not p:
                return False
            self._seq = self._seq % 0xFFFFFFFF + 1
            seq = self._seq
            fut = loop.create_future()
            p.acks[seq] = fut
            self._send(
                p,
                f"app2dev/{did}/{CLIENT}",
                frame(0x93, seq.to_bytes(4, "big") + control_payload(layout, heads)),
            )
            try:
                await asyncio.wait_for(fut, timeout)
                return True
            except (TimeoutError, ConnectionError):
                continue
            finally:
                p.acks.pop(seq, None)
        return False

    async def _report(self, did, fresh, timeout):
        p = self._pumps.get(did)
        if p is None:
            return None
        if fresh:
            fut = asyncio.get_running_loop().create_future()
            p.status_waiters.append(fut)
            self._send(p, f"app2dev/{did}/{CLIENT}", frame(0x90, b"\x02"))
            try:
                await asyncio.wait_for(fut, timeout)
            except (TimeoutError, ConnectionError):
                pass  # use the last status it pushed
            finally:
                if fut in p.status_waiters:
                    p.status_waiters.remove(fut)
            if self._pumps.get(did) is not p:
                return None
        layout = self._layout(p)
        if layout is None or not p.data:
            return None
        on = heads_on(layout, p.data)
        return {
            "attr": {f"channe{h}": int(h in on) for h in range(1, layout.heads + 1)},
            "updated_at": p.status_at,
        }

    async def _watchdog(self):
        while True:
            await asyncio.sleep(10)
            now = time.monotonic()
            for p in list(self._pumps.values()):
                if now - p.last_rx > max(p.keepalive * 1.5, 30):
                    log.info(f"Local mode: {p.ip} went quiet; dropping its connection.")
                    p.writer.close()

    # HTTP: the sign-in lookup

    async def _http_client(self, reader, writer):
        ip = (writer.get_extra_info("peername") or ("?",))[0]
        try:
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 10)
            lines = head.decode("latin1").split("\r\n")
            parts = (lines[0].split(" ") + ["", ""])[:2]
            method, full = parts
            length = next(
                (int(x.split(":", 1)[1]) for x in lines if x.lower().startswith("content-length:")), 0
            )
            if length:
                await asyncio.wait_for(reader.readexactly(min(length, 65536)), 10)
            status, body = await self._signin(method, full, ip)
            ctype = "application/json" if body.startswith(b"{") else "text/html; charset=utf-8"
            log.debug(
                "Local mode: %s asked %s %s -> %s (%d bytes)",
                ip,
                method,
                full.split("?")[0],
                status,
                len(body),
            )
            writer.write(
                f"HTTP/1.1 {status}\r\nContent-Type: {ctype}\r\n"
                f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode()
                + body
            )
            await writer.drain()
        except Exception:  # noqa: BLE001
            log.debug("Local mode: sign-in lookup from %s failed", ip, exc_info=True)
        finally:
            writer.close()

    async def _signin(self, method, full, ip):
        path, _, query = full.partition("?")
        q = dict(parse_qsl(query, keep_blank_values=True))
        seg = path.strip("/").split("/")
        if method == "POST" and seg[:2] == ["dev", "ota"]:
            return NO_UPDATE  # firmware check: never offer an update
        if method != "GET" or len(seg) != 3 or seg[0] != "dev" or seg[2] != "device":
            if path not in self._unknown_paths:
                self._unknown_paths.add(path)
                log.info(f"Local mode: a pump ({ip}) asked for {method} {path}, which isn't handled.")
            return "404 Not Found", b""
        body = await self._replay(q.get("did", ""), full, ip)
        if body:
            return "200 OK", body.encode()
        if "lan_prot_ver" not in q:
            # Older firmware and no real reply to be had: what it always got here before 2.17.1. It
            # doesn't sign in with this, but it keeps asking, and gets the real reply once there is one.
            return "200 OK", f"host={self.host}&port={self.mqtt_port}&server_ts={int(self.clock())}".encode()
        return "503 Service Unavailable", b""

    async def _replay(self, did_hex, full, ip):
        now = time.monotonic()
        saved = self.cache.get(did_hex)
        last = self._replied.get(did_hex)
        didnt_take = (
            saved is not None
            and last is not None
            and now - last[0] < RETRY_STALE_S
            and self._connected_ip_at.get(ip, 0) < last[0]
        )
        if (
            (saved is None or didnt_take)
            and self.fetch_signin
            and now - self._fetched.get(did_hex, -1e9) > REFETCH_MIN_S
        ):
            self._fetched[did_hex] = now
            fresh = await asyncio.get_running_loop().run_in_executor(None, self.fetch_signin, full)
            if fresh:
                self.cache.put(did_hex, fresh, full)
                saved = fresh
                log.info(f"Local mode: fetched a pump's sign-in reply from the Jebao cloud ({ip}).")
            elif saved is None:
                log.warning(
                    f"Local mode: a pump ({ip}) needs its sign-in reply from the Jebao cloud once, "
                    "and this computer couldn't get it. It will keep asking."
                )
        if saved:
            self._replied[did_hex] = (now, ip)
        return saved

    # MQTT: the pumps' connections

    async def _mqtt_client(self, reader, writer):
        ip = (writer.get_extra_info("peername") or ("?",))[0]
        p = None
        try:
            first, body = await asyncio.wait_for(_read_packet(reader), 15)
            if first >> 4 != 1:
                return
            _proto, i = _mqtt_str(body, 0)
            flags = body[i + 1]
            keepalive = int.from_bytes(body[i + 2 : i + 4], "big") or DEFAULT_KEEPALIVE_S
            cid, i = _mqtt_str(body, i + 4)
            user = b""
            if flags & 0x04:  # will topic + message
                _, i = _mqtt_str(body, i)
                _, i = _mqtt_str(body, i)
            if flags & 0x80:
                user, i = _mqtt_str(body, i)
            did = (cid or user).decode("latin1")
            log.debug("Local mode: CONNECT from %s flags %#x keepalive %ds", ip, flags, keepalive)
            if not did:
                writer.write(b"\x20\x02\x00\x02")  # identifier rejected
                return
            now = time.monotonic()
            p = _Pump(did, ip, writer, keepalive, self.clock(), now, product_key=self.products.get(did, ""))
            with self._lock:
                old = self._pumps.get(did)
                self._pumps[did] = p
            if old is not None:
                old.writer.close()
            self._connected_ip_at[ip] = now
            writer.write(b"\x20\x02\x00\x00")
            log.info(f"Local mode: pump {did[:6]}… connected from {ip}.")
            self._changed()
            while True:
                first, body = await asyncio.wait_for(_read_packet(reader), max(keepalive * 1.5, 30))
                p.last_rx = time.monotonic()
                kind = first >> 4
                log.debug("Local mode: %s sent MQTT type %d (%d bytes)", ip, kind, len(body))
                if kind == 3:
                    self._publish_from_pump(p, first, body)
                elif kind == 8:  # SUBSCRIBE
                    pid, j, granted = body[:2], 2, []
                    while j < len(body):
                        _topic, j = _mqtt_str(body, j)
                        granted.append(min(body[j], 1))
                        j += 1
                    p.subscribed = True
                    writer.write(mqtt_packet(0x90, pid + bytes(granted)))
                elif kind == 10:  # UNSUBSCRIBE
                    writer.write(mqtt_packet(0xB0, body[:2]))
                elif kind == 12:  # PINGREQ
                    writer.write(b"\xd0\x00")
                elif kind == 6:  # PUBREL (QoS 2)
                    writer.write(mqtt_packet(0x70, body[:2]))
                elif kind == 14:  # DISCONNECT
                    break
        except (
            asyncio.IncompleteReadError,
            ConnectionError,
            TimeoutError,
            ValueError,
            IndexError,
            OSError,
        ) as e:
            log.debug("Local mode: MQTT connection from %s ended: %s", ip, e.__class__.__name__)
        finally:
            writer.close()
            if p is not None:
                dropped = False
                with self._lock:
                    if self._pumps.get(p.did) is p:
                        del self._pumps[p.did]
                        dropped = True
                for fut in list(p.acks.values()) + p.status_waiters:
                    if not fut.done():
                        fut.set_exception(ConnectionError("pump disconnected"))
                if dropped:
                    log.info(f"Local mode: pump {p.did[:6]}… disconnected.")
                    self._changed()

    def _publish_from_pump(self, p, first, body):
        qos = first >> 1 & 3
        _topic, i = _mqtt_str(body, 0)
        if qos:
            pid = body[i : i + 2]
            i += 2
            p.writer.write(mqtt_packet(0x40 if qos == 1 else 0x50, pid))
        parsed = parse_frame(body[i:])
        if parsed is None:
            return
        cmd, payload = parsed
        if cmd == 0x94 and len(payload) >= 4:
            fut = p.acks.get(int.from_bytes(payload[:4], "big"))
            if fut and not fut.done():
                fut.set_result(True)
        elif cmd == 0x91 and payload[:1] in (b"\x03", b"\x04"):
            layout_before = self._layout(p)
            before = heads_on(layout_before, p.data) if layout_before and p.data else None
            p.data = bytes(payload[1:])
            p.status_at = self.clock()
            layout = self._layout(p)
            if layout is not None and not p.product_key:
                p.product_key = self._product(p)
            for fut in p.status_waiters:
                if not fut.done():
                    fut.set_result(True)
            if layout is not None and heads_on(layout, p.data) != before:
                self._changed()
