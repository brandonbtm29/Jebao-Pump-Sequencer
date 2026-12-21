"""Local mode in the app: this computer runs the pumps' cloud (local_cloud.py, faked here)."""

import asyncio
import json
import os

import pytest

import jebao_gui


@pytest.fixture(autouse=True)
def _local_mode_off_afterwards():
    """Some tests save local mode on; later tests (other files too) must start without it."""
    yield
    cfg = jebao_gui.ConfigManager()
    if cfg.data.pop("local_cloud", None) is not None:
        cfg.save()


def settle(loop):
    """Let the window's startup timers fire first (start_local_cloud at 50 ms would otherwise stop
    a fake set in place before it ran, since local mode is off in the test settings)."""
    loop.run_until_complete(asyncio.sleep(0.15))


class FakeLocal:
    """Stands in for local_cloud.LocalCloud."""

    def __init__(self, online=(), reports=None, ok=True, host=jebao_gui.LOCAL_CLOUD_HOST):
        self.host = host
        self.running = True
        self._online = set(online)
        self.reports = reports or {}
        self.ok = ok
        self.commands = []
        self.products = {}
        self.stopped = False

    def online(self, did):
        return did in self._online

    def pumps(self):
        return [
            {"did": d, "ip": "192.168.8.2", "product_key": "", "heads_on": [], "status_at": 0}
            for d in self._online
        ]

    async def command(self, did, attrs):
        self.commands.append((did, attrs))
        return self.ok

    async def report(self, did, fresh=True):
        return self.reports.get(did)

    def stop(self):
        self.stopped = True
        self.running = False


class FakeResponse:
    def __init__(self, data):
        self.status_code = 200
        self._data = data
        self.text = json.dumps(data)

    def json(self):
        return self._data


def test_settings_are_per_computer(window):
    cfg = window.config
    jebao_gui.set_local_cloud_settings(cfg, True, "192.168.8.10", computer="LAB-PC")
    assert jebao_gui.local_cloud_settings(cfg, "LAB-PC") == {"enabled": True, "host": "192.168.8.10"}
    assert jebao_gui.local_cloud_settings(cfg, "LAPTOP") == {
        "enabled": False,
        "host": jebao_gui.LOCAL_CLOUD_HOST,
    }


def test_pump_list_is_saved_without_passcodes(tmp_path):
    devices = [
        {
            "did": "d1",
            "dev_alias": "JP 1",
            "passcode": "SECRETPASS",
            "mac": "m1",
            "product_key": "pk",
            "is_online": True,
        },
        {"dev_alias": "no did"},
    ]
    jebao_gui.save_pump_list(devices, str(tmp_path))
    text = (tmp_path / jebao_gui.PUMP_LIST_FILE).read_text()
    assert "SECRETPASS" not in text and "is_online" not in text
    assert jebao_gui.load_pump_list(str(tmp_path)) == [
        {"did": "d1", "dev_alias": "JP 1", "product_key": "pk", "mac": "m1"}
    ]
    assert jebao_gui.load_pump_list(str(tmp_path / "missing")) == []


def test_commands_and_reports_go_to_the_local_cloud(window, qt_loop):
    """The network is blocked by the fixture, so reaching the Jebao cloud would fail the test."""
    _, loop = qt_loop
    settle(loop)
    report = {"attr": {"channe1": 1, "channe2": 0, "channe3": 0, "channe4": 0}, "updated_at": 5}
    window.local = FakeLocal(online={"d1"}, reports={"d1": report})
    assert loop.run_until_complete(window.send_cloud_command("d1", {"channe1": True})) is True
    assert window.local.commands == [("d1", {"channe1": True})]
    assert loop.run_until_complete(window._read_pump("d1")) == report
    window.local.ok = False
    assert loop.run_until_complete(window._post_control("d1", {"channe1": False})) is False
    window.local = None


def test_local_mode_that_stopped_fails_safe(window, qt_loop):
    _, loop = qt_loop
    settle(loop)
    window.local = FakeLocal(online={"d1"})
    window.local.running = False
    assert loop.run_until_complete(window._post_control("d1", {"channe1": True})) is False
    assert loop.run_until_complete(window._read_pump("d1")) is None
    assert window.local.commands == []
    window.local = None


def test_refresh_local_lists_known_and_connected_pumps(window, qt_loop):
    _, loop = qt_loop
    settle(loop)
    saved_pumps, saved_rack = window.config.data.get("pumps"), window.config.data.get("rack")
    window.config.data["pumps"] = {}
    window.config.get_pump("d1")  # full entries, as the app makes them
    window.config.get_pump("d2")
    window.config.data["rack"] = jebao_gui.rack.default_layout(["d1", "d2"])
    window.cloud_devices = []
    window.local = FakeLocal(online={"d1", "d3"})
    loop.run_until_complete(window.refresh_local())
    online = {d["did"]: d["is_online"] for d in window.cloud_devices}
    assert online == {"d1": True, "d2": False, "d3": True}
    assert window.pumps_button.text() == "Pumps: 2/3 online (local)"
    window.local._online = {"d1", "d2", "d3"}
    loop.run_until_complete(window.refresh_local(quiet=True))
    assert window.pumps_button.text() == "Pumps: 3/3 online (local)"
    window.local = None
    window.config.data["pumps"], window.config.data["rack"] = saved_pumps or {}, saved_rack
    if saved_rack is None:
        window.config.data.pop("rack", None)
    window.config.save()


def test_without_a_cloud_list_only_rack_pumps_are_listed(window, qt_loop):
    """The settings keep long-gone pumps; before the cloud's list is known, the Rack decides."""
    _, loop = qt_loop
    settle(loop)
    saved_pumps, saved_rack = window.config.data.get("pumps"), window.config.data.get("rack")
    window.config.data["pumps"] = {}
    for did in ("d1", "d2", "gone"):
        window.config.get_pump(did)
    window.config.data["rack"] = jebao_gui.rack.default_layout(["d1", "d2"])
    window.cloud_devices = []
    window.local = FakeLocal(online={"d1"})
    loop.run_until_complete(window.refresh_local())
    assert {d["did"] for d in window.cloud_devices} == {"d1", "d2"}
    assert loop.run_until_complete(window._post_control("d2", {"channe1": False})) is False  # not signed in
    assert window.local.commands == []
    window.local = None
    window.config.data["pumps"], window.config.data["rack"] = saved_pumps or {}, saved_rack
    if saved_rack is None:
        window.config.data.pop("rack", None)
    window.config.save()


def test_cloud_list_in_local_mode(window, qt_loop, monkeypatch):
    """The cloud still gives names (saved for later); online comes from the local cloud."""
    _, loop = qt_loop
    settle(loop)
    devices = [
        {"did": "d1", "dev_alias": "JP 1", "is_online": False, "passcode": "PASS1", "product_key": "pk1"},
        {"did": "d2", "dev_alias": "JP 2", "is_online": True, "passcode": "PASS2", "product_key": "pk2"},
    ]
    monkeypatch.setattr(jebao_gui.requests, "get", lambda *a, **k: FakeResponse({"devices": devices}))
    window.cloud_token = "token"  # noqa: S105 (fake)
    window.local = FakeLocal(online={"d1"})
    loop.run_until_complete(window.fetch_devices())
    assert {d["did"]: d["is_online"] for d in window.cloud_devices} == {"d1": True, "d2": False}
    saved = open(os.path.join(jebao_gui.CONFIG_DIR, jebao_gui.PUMP_LIST_FILE), encoding="utf-8").read()
    assert "PASS1" not in saved and "JP 2" in saved
    assert window._known_products() == {"d1": "pk1", "d2": "pk2"}
    window.local = None
    window.cloud_token = None


def test_start_and_stop_follow_the_settings(window, monkeypatch):
    made = []

    class FakeServer(FakeLocal):
        def __init__(self, host, signin_cache=None, on_change=None):
            super().__init__(host=host)
            self.running = False
            self.signin_cache = signin_cache
            made.append(self)

        def start(self):
            self.running = True
            return ""

    monkeypatch.setattr(jebao_gui.local_cloud, "LocalCloud", FakeServer)
    window._watching = True  # no background watcher left running after the test
    jebao_gui.set_local_cloud_settings(window.config, True, "192.168.8.10")
    window.start_local_cloud()
    assert window.local is made[0] and window.local_mode()
    assert made[0].signin_cache.endswith(jebao_gui.SIGNIN_FILE)
    assert "signed in" in window.local_status_text()
    window.start_local_cloud()  # already running at that address: nothing new
    assert len(made) == 1
    jebao_gui.set_local_cloud_settings(window.config, False, "192.168.8.10")
    window.start_local_cloud()
    assert window.local is None and made[0].stopped


def test_a_start_error_is_shown(window, monkeypatch):
    class Busy(FakeLocal):
        def __init__(self, host, signin_cache=None, on_change=None):
            super().__init__(host=host)
            self.running = False

        def start(self):
            return "Can't listen on 192.168.8.10:80 (address in use)"

    monkeypatch.setattr(jebao_gui.local_cloud, "LocalCloud", Busy)
    jebao_gui.set_local_cloud_settings(window.config, True, "192.168.8.10")
    window.start_local_cloud()
    assert window.local is None and "address in use" in window.local_error
    assert window.pumps_button.text() == "Pumps: local cloud not running"
    assert "address in use" in window.local_status_text()
    jebao_gui.set_local_cloud_settings(window.config, False, "192.168.8.10")
    window.start_local_cloud()
    assert window.local_error == ""


def test_settings_dialog_sets_local_mode_for_this_computer(window, monkeypatch):
    dlg = jebao_gui.SettingsDialog(window.secrets, window.config, window)
    dlg.chk_local.setChecked(True)
    dlg.local_host.setText("192.168.8.10")
    dlg.accept()
    assert jebao_gui.local_cloud_settings(window.config) == {"enabled": True, "host": "192.168.8.10"}

    warned = []
    monkeypatch.setattr(jebao_gui.QMessageBox, "warning", lambda *a, **k: warned.append(a))
    dlg = jebao_gui.SettingsDialog(window.secrets, window.config, window)
    dlg.local_host.setText("not an address")
    dlg.accept()
    assert warned and jebao_gui.local_cloud_settings(window.config)["host"] == "192.168.8.10"
    jebao_gui.set_local_cloud_settings(window.config, False, "192.168.8.10")


def test_closing_stops_the_local_cloud(window):
    fake = FakeLocal()
    window.local = fake
    window._closing = True
    window.close()
    assert fake.stopped and window.local is None


def test_diagnostics_say_which_connection(window):
    assert window.diagnostics_extra()["Pump connection"] == "Jebao cloud"
    window.local = FakeLocal(online={"d1"})
    assert window.diagnostics_extra()["Pump connection"] == "local mode (1 signed in here)"
    window.local = None
