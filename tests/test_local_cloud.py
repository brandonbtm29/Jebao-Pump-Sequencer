"""local_cloud: the stand-in for the Gizwits cloud, tested against fake pumps on 127.0.0.1."""

import asyncio
import json
import socket
import time

import pytest

import local_cloud as lc

OLD, NEW = "5b3c136fd4b74f3fb2a366a254c76c9a", "1aa33c38ba9d4b78a9e7796705b2fad7"
HEX = "ab" * 32  # a pump's encrypted id in its sign-in lookup


def mstr(b):
    return len(b).to_bytes(2, "big") + b


class FakePump:
    """Connects to the broker like a pump: CONNECT, SUBSCRIBE, pushes its status, answers
    0x93 with 0x94 + new status, and 0x90 02 with status (unless told not to)."""

    def __init__(self, did, pk=OLD, ack=True, answer_status=True, push_on_connect=True):
        self.did, self.layout = did, lc.LAYOUTS[pk]
        self.ack, self.answer_status, self.push_on_connect = ack, answer_status, push_on_connect
        self.bools = 1  # switch on, every head off
        self.got = []  # commands received
        self.reader = self.writer = None
        self.task = None

    def status(self, action):
        data = self.bools.to_bytes(self.layout.bool_bytes, "big") + bytes(
            self.layout.status_bytes - self.layout.bool_bytes
        )
        return lc.frame(0x91, bytes([action]) + data)

    def pub(self, topic, payload):
        self.writer.write(lc.mqtt_publish(topic, payload))

    async def connect(self, port, keepalive=60):
        self.reader, self.writer = await asyncio.open_connection("127.0.0.1", port)
        d = self.did.encode()
        body = (
            mstr(b"MQIsdp")
            + bytes([3, 0xC2])
            + keepalive.to_bytes(2, "big")
            + mstr(d)
            + mstr(d)
            + mstr(b"PW")
        )
        self.writer.write(lc.mqtt_packet(0x10, body))
        first, rest = await lc._read_packet(self.reader)
        assert first == 0x20 and rest == b"\x00\x00"
        sub = b"\x00\x01" + mstr(f"app2dev/{self.did}/#".encode()) + b"\x00"
        self.writer.write(lc.mqtt_packet(0x82, sub))
        first, _ = await lc._read_packet(self.reader)
        assert first == 0x90
        if self.push_on_connect:
            self.pub(f"dev2app/{self.did}", self.status(4))
        self.task = asyncio.ensure_future(self._loop())

    async def _loop(self):
        try:
            while True:
                first, body = await lc._read_packet(self.reader)
                if first >> 4 != 3:
                    continue
                topic, i = lc._mqtt_str(body, 0)
                cmd, payload = lc.parse_frame(body[i:])
                self.got.append((topic.decode(), cmd, payload))
                sub = topic.decode().split("/", 2)[2]
                if cmd == 0x93:
                    seq, rest = payload[:4], payload[4:]
                    assert (
                        rest[0] == 1 and len(rest) == 1 + self.layout.flag_bytes + self.layout.writable_bytes
                    )
                    flags = int.from_bytes(rest[1 : 1 + self.layout.flag_bytes], "big")
                    vals = int.from_bytes(rest[1 + self.layout.flag_bytes :][: self.layout.bool_bytes], "big")
                    self.bools = self.bools & ~flags | vals & flags
                    if self.ack:
                        self.pub(f"dev2app/{self.did}/{sub}", lc.frame(0x94, seq))
                        self.pub(f"dev2app/{self.did}", self.status(4))
                elif cmd == 0x90 and self.answer_status:
                    self.pub(f"dev2app/{self.did}/{sub}", self.status(3))
        except (asyncio.IncompleteReadError, ConnectionError):
            pass

    async def close(self):
        self.writer.close()
        if self.task:
            self.task.cancel()


def run(coro):
    """Run on a private loop: asyncio.run would reset the event loop the Qt tests share."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


def http_get(port, path):
    with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
        s.sendall(f"GET {path} HTTP/1.1\r\nHost: usapi.gizwits.com\r\n\r\n".encode())
        data = b""
        while chunk := s.recv(4096):
            data += chunk
    head, _, body = data.partition(b"\r\n\r\n")
    return head.split(b"\r\n")[0].decode(), body.decode()


@pytest.fixture
def cloud(tmp_path):
    changes = []
    c = lc.LocalCloud(
        "192.168.8.10",
        http_port=0,
        mqtt_port=0,
        bind="127.0.0.1",
        signin_cache=tmp_path / "signin.json",
        fetch_signin=None,
        on_change=lambda: changes.append(time.monotonic()),
    )
    c.changes = changes
    assert c.start() == ""
    yield c
    c.stop()


async def until(cond, timeout=3.0):
    """Wait (without blocking the loop the fake pumps run on) until cond() is true."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        await asyncio.sleep(0.02)
    return False


# --- frames ---


def test_frames_round_trip():
    big = lc.frame(0x93, bytes(800))
    assert big[4:6] == lc.varint(803)
    assert lc.parse_frame(big) == (0x93, bytes(800))
    assert lc.parse_frame(b"junk") is None
    assert lc.parse_frame(lc.MAGIC + b"\x05\x00\x00") is None  # shorter than it says


def test_control_payload_both_products():
    p = lc.control_payload(lc.LAYOUTS[OLD], {1: True})
    assert (
        len(p) == 1 + 3 + 391 and p[1:4] == (0b10).to_bytes(3, "big") and p[4:6] == (0b10).to_bytes(2, "big")
    )
    p = lc.control_payload(lc.LAYOUTS[NEW], {2: True, 3: False})
    assert (
        len(p) == 1 + 5 + 789
        and p[1:6] == (0b1100).to_bytes(5, "big")
        and p[6:9] == (0b100).to_bytes(3, "big")
    )
    with pytest.raises(ValueError):
        lc.control_payload(lc.LAYOUTS[OLD], {5: True})


def test_heads_from_attrs():
    assert lc.heads_from_attrs({"channe1": True, "channe4": 0}) == {1: True, 4: False}
    with pytest.raises(ValueError):
        lc.heads_from_attrs({"switch": True})


# --- sign-in lookup ---


# What each firmware sends: 4.1.2 only its id, 4.1.4 also lan_prot_ver.
LOOKUPS = {
    "older": f"/dev/{OLD}/device?did={HEX}",
    "newer": f"/dev/{NEW}/device?did={HEX}&lan_prot_ver=4.1.4&pp=01",
}
both_firmwares = pytest.mark.parametrize("path", LOOKUPS.values(), ids=LOOKUPS.keys())


def test_older_pump_gets_a_plain_answer_only_without_a_real_reply(cloud):
    status, body = http_get(cloud.http_port, LOOKUPS["older"])  # nothing saved, no fetching allowed
    assert status.endswith("200 OK")
    q = dict(kv.split("=") for kv in body.split("&"))
    assert q["host"] == "192.168.8.10" and q["port"] == str(cloud.mqtt_port) and int(q["server_ts"]) > 0
    assert http_get(cloud.http_port, "/app/login")[0].endswith("404 Not Found")


@both_firmwares
def test_pump_gets_the_saved_reply_replayed(cloud, path):
    cloud.cache.put(HEX, "deadbeef01", "/x")
    status, body = http_get(cloud.http_port, path)
    assert status.endswith("200 OK") and body == "deadbeef01"


def test_newer_pump_is_refused_without_a_real_reply(cloud):
    assert http_get(cloud.http_port, LOOKUPS["newer"])[0].endswith("503 Service Unavailable")


@both_firmwares
def test_pump_without_a_saved_reply_gets_it_fetched(cloud, tmp_path, path):
    asked = []
    cloud.fetch_signin = lambda p: asked.append(p) or "c0ffee"
    status, body = http_get(cloud.http_port, path)
    assert status.endswith("200 OK") and body == "c0ffee" and asked == [path]
    saved = json.loads((tmp_path / "signin.json").read_text())
    assert saved[HEX]["body"] == "c0ffee"
    # Asked again at once and it never connected: the saved reply may be stale, but fetches are rate-limited
    assert http_get(cloud.http_port, path)[1] == "c0ffee" and asked == [path]


@both_firmwares
def test_a_reply_the_pump_didnt_take_is_fetched_again(cloud, path):
    cloud.cache.put(HEX, "0ld0", "/x")
    asked = []
    cloud.fetch_signin = lambda p: asked.append(p) or "f7e5"
    assert http_get(cloud.http_port, path)[1] == "0ld0" and not asked  # replayed first
    assert http_get(cloud.http_port, path)[1] == "f7e5" and len(asked) == 1  # asked again, no MQTT: refetch


def test_firmware_check_is_told_there_is_no_update(cloud):
    with socket.create_connection(("127.0.0.1", cloud.http_port), timeout=5) as s:
        body = b"passcode=X&type=1&hard_version=a&soft_version=b"
        s.sendall(
            b"POST /dev/ota/v4.1/update_and_check/did1 HTTP/1.1\r\nHost: usapi.gizwits.com\r\n"
            b"Content-Type: application/x-www-form-urlencoded\r\nContent-Length: %d\r\n\r\n"
            % len(body)
            + body
        )
        data = b""
        while chunk := s.recv(4096):
            data += chunk
    head, _, answer = data.partition(b"\r\n\r\n")
    assert head.startswith(b"HTTP/1.1 400") and b"application/json" in head
    assert json.loads(answer)["error_code"] == 9500


def test_fetch_refuses_odd_paths_and_the_redirect(monkeypatch):
    assert lc.fetch_real_signin("http://evil/x") is None
    assert lc.fetch_real_signin("/dev/x@evil") is None
    monkeypatch.setattr(lc.socket, "gethostbyname", lambda h: "192.168.8.10")
    assert lc.fetch_real_signin(f"/dev/{NEW}/device?did=x") is None


# --- MQTT and commands ---


def test_pump_connects_and_takes_commands(cloud):
    async def go():
        pump = FakePump("did-old-1")
        await pump.connect(cloud.mqtt_port)
        assert await until(lambda: cloud.online("did-old-1"))
        await asyncio.sleep(0.1)
        assert await cloud.command("did-old-1", {"channe2": True}) is True
        rep = await cloud.report("did-old-1")
        assert rep["attr"] == {"channe1": 0, "channe2": 1, "channe3": 0, "channe4": 0}
        assert rep["updated_at"] >= time.time() - 5
        assert await cloud.command("did-old-1", {"channe2": False, "channe3": True}) is True
        assert (await cloud.report("did-old-1"))["attr"]["channe3"] == 1
        topic = pump.got[0][0]
        assert topic == f"app2dev/did-old-1/{lc.CLIENT}"
        snap = cloud.pumps()
        assert snap[0]["did"] == "did-old-1" and snap[0]["product_key"] == OLD and snap[0]["heads_on"] == [3]
        await pump.close()
        assert await until(lambda: not cloud.online("did-old-1"))

    run(go())
    assert len(cloud.changes) >= 3  # connected, heads changed, dropped


def test_newer_pump_layout(cloud):
    async def go():
        pump = FakePump("did-new-1", pk=NEW)
        await pump.connect(cloud.mqtt_port)
        await asyncio.sleep(0.1)
        assert await cloud.command("did-new-1", {"channe4": True})
        assert (await cloud.report("did-new-1"))["attr"]["channe4"] == 1
        await pump.close()

    run(go())


def test_unknown_product_is_learned_from_a_status_request(cloud):
    async def go():
        pump = FakePump("did-quiet", pk=NEW, push_on_connect=False)
        await pump.connect(cloud.mqtt_port)
        await asyncio.sleep(0.1)
        assert await cloud.command("did-quiet", {"channe1": True})
        assert pump.got[0][1] == 0x90 and pump.got[1][1] == 0x93
        await pump.close()

    run(go())


def test_no_ack_means_failed(cloud):
    async def go():
        pump = FakePump("did-mute", ack=False)
        await pump.connect(cloud.mqtt_port)
        await asyncio.sleep(0.1)
        assert await cloud.command("did-mute", {"channe1": True}, timeout=0.3) is False
        assert sum(1 for _t, cmd, _p in pump.got if cmd == 0x93) == 2  # tried twice
        await pump.close()

    run(go())


def test_report_falls_back_to_the_last_pushed_status(cloud):
    async def go():
        pump = FakePump("did-noreply", answer_status=False)
        await pump.connect(cloud.mqtt_port)
        await asyncio.sleep(0.1)
        rep = await cloud.report("did-noreply", timeout=0.3)
        assert rep["attr"]["channe1"] == 0
        await pump.close()

    run(go())


def test_offline_pump(cloud):
    async def go():
        assert await cloud.command("nobody", {"channe1": True}) is False
        assert await cloud.report("nobody") is None

    run(go())


def test_a_reconnect_replaces_the_old_connection(cloud):
    async def go():
        a = FakePump("did-twice")
        await a.connect(cloud.mqtt_port)
        b = FakePump("did-twice")
        await b.connect(cloud.mqtt_port)
        await asyncio.sleep(0.2)
        assert cloud.online("did-twice")
        assert await cloud.command("did-twice", {"channe1": True})
        assert b.got and not a.got
        await b.close()

    run(go())


def test_disconnect_fails_a_command_in_flight(cloud):
    async def go():
        pump = FakePump("did-gone", ack=False)
        await pump.connect(cloud.mqtt_port)
        await asyncio.sleep(0.1)
        task = asyncio.ensure_future(cloud.command("did-gone", {"channe1": True}, timeout=5))
        await asyncio.sleep(0.2)
        await pump.close()
        assert await asyncio.wait_for(task, 3) is False

    run(go())


def test_port_taken_is_reported(cloud):
    other = lc.LocalCloud(
        "192.168.8.10", http_port=cloud.http_port, mqtt_port=0, bind="127.0.0.1", fetch_signin=None
    )
    err = other.start()
    assert "Can't listen" in err and not other.running
    other.stop()


def test_not_running_gives_defaults():
    c = lc.LocalCloud("192.168.8.10", fetch_signin=None)

    async def go():
        assert await c.command("x", {"channe1": True}) is False
        assert await c.report("x") is None

    run(go())
    assert not c.online("x") and c.pumps() == []
