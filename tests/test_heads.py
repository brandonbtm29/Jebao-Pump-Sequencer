"""Per-head motor runs: dispensing on several heads at once, pause, resume, cancel."""

import asyncio

import pytest

import jebao_gui


@pytest.fixture
def pumps(window, monkeypatch):
    """Two online pumps and one offline, with fake cloud commands."""
    window.cloud_devices = [
        {"did": "A", "dev_alias": "JP 1", "is_online": True},
        {"did": "B", "dev_alias": "JP 2", "is_online": True},
        {"did": "C", "dev_alias": "JP 3", "is_online": False},
    ]
    sent = []

    async def fake_send(did, attrs):
        sent.append((did, dict(attrs)))
        return True

    monkeypatch.setattr(window, "send_cloud_command", fake_send)
    return window, sent


def dispense_and_wait(loop, window, *args):
    """Call dispense() on the running event loop (as the app does) and wait for it to finish."""

    async def go():
        tasks = window.dispense(*args)
        await asyncio.gather(*tasks)
        return tasks

    return loop.run_until_complete(go())


def test_dispense_by_time_on_two_pumps(pumps, qt_loop):
    window, sent = pumps
    _, loop = qt_loop
    tasks = dispense_and_wait(loop, window, [("A", 1), ("A", 3), ("B", 2)], 0.2, "time")
    assert len(tasks) == 2  # one job per pump
    assert ("A", {"channe1": True, "channe3": True}) in sent  # both heads of a pump start together
    assert ("B", {"channe2": True}) in sent
    for off in [("A", {"channe1": False}), ("A", {"channe3": False}), ("B", {"channe2": False})]:
        assert off in sent
    assert window.head_runs == {} and window._motor_jobs == 0


def test_volume_uses_each_heads_rate(pumps):
    window, _ = pumps
    window.config.get_pump("A")["calibration"][1] = 2.0
    assert window.dispense_seconds("A", 2, 10.0, "volume") == pytest.approx(300.0)
    assert window.dispense_seconds("A", 2, 45, "time") == 45.0
    window.config.get_pump("A")["calibration"][2] = 0
    with pytest.raises(ValueError):
        window.dispense_seconds("A", 3, 1.0, "volume")


def test_offline_running_and_uncalibrated_heads_are_skipped(pumps, caplog):
    window, sent = pumps
    window.config.get_pump("B")["calibration"][3] = 0
    window.head_runs[("A", 1)] = jebao_gui.HeadRun("A", 1, 10, "sequence", remaining=5)
    with caplog.at_level("WARNING", logger="JebaoGUI"):
        tasks = window.dispense([("A", 1), ("B", 4), ("C", 1)], 5, "volume")
    assert tasks == [] and sent == []
    text = caplog.text
    assert "already running" in text and "offline" in text and "no flow rate" in text
    window.head_runs.clear()


def test_pause_resume_and_progress(pumps, qt_loop):
    window, sent = pumps
    _, loop = qt_loop

    async def scenario():
        tasks = window.dispense([("A", 2)], 0.6, "time")
        await asyncio.sleep(0.25)
        state, progress, left = window.run_state("A", 2)
        assert state == "running" and 0 < progress < 1 and 0 < left < 0.6
        window.pause_heads([("A", 2)])
        await asyncio.sleep(0.3)
        assert window.run_state("A", 2)[0] == "paused"
        frozen = window.head_runs[("A", 2)].remaining
        await asyncio.sleep(0.2)
        assert window.head_runs[("A", 2)].remaining == pytest.approx(frozen)
        window.resume_heads([("A", 2)])
        await asyncio.gather(*tasks)

    loop.run_until_complete(scenario())
    offs = [a for d, a in sent if a == {"channe2": False}]
    ons = [a for d, a in sent if a == {"channe2": True}]
    assert len(ons) == 2 and len(offs) == 2  # paused = off, resumed = on, then off at the end
    assert window.run_state("A", 2) is None


def test_cancel_stops_only_that_head(pumps, qt_loop, caplog):
    window, sent = pumps
    _, loop = qt_loop

    async def scenario():
        tasks = window.dispense([("A", 1), ("A", 2)], 0.5, "time")
        await asyncio.sleep(0.15)
        window.cancel_heads([("A", 1)])
        await asyncio.gather(*tasks)

    with caplog.at_level("INFO", logger="JebaoGUI"):
        loop.run_until_complete(scenario())
    assert "JP 1 · CH1: dispensing cancelled" in caplog.text
    assert "JP 1 · CH2: done" in caplog.text


def test_failed_start_dispenses_nothing(pumps, qt_loop, monkeypatch, caplog):
    window, sent = pumps
    _, loop = qt_loop

    async def refuse(did, attrs):
        return False

    monkeypatch.setattr(window, "send_cloud_command", refuse)
    with caplog.at_level("ERROR", logger="JebaoGUI"):
        dispense_and_wait(loop, window, [("A", 1)], 5, "time")
    assert "Couldn't start JP 1" in caplog.text and window.head_runs == {}


def test_head_names_show_in_labels(pumps):
    window, _ = pumps
    window.config.set_head_name("A", 3, "EtOH → Col 3")
    assert window.head_label("A", 3) == "JP 1 · CH3 (EtOH → Col 3)"
    assert window.head_label("A", 1) == "JP 1 · CH1"
    window.config.get_pump("A")["display_name"] = "Ethanol pump"
    assert window.get_device_name("A") == "Ethanol pump"


def test_a_sequence_dose_shows_as_a_head_run(pumps, qt_loop):
    window, sent = pumps
    _, loop = qt_loop
    window.config.get_pump("A")["calibration"][1] = 60.0  # 1 mL per second
    steps = [{"pump_did": "A", "channel": [2], "action": "Dose", "val1": 0.4, "val2": 0, "val3": 0}]
    seen = []

    async def watch():
        task = asyncio.ensure_future(window._async_run_sequence("test", steps))
        while not task.done():
            if window.run_state("A", 2):
                seen.append(window.run_state("A", 2)[0])
            await asyncio.sleep(0.05)

    loop.run_until_complete(watch())
    assert "running" in seen
    assert ("A", {"channe2": True}) in sent and ("A", {"channe2": False}) in sent
    assert window.head_runs == {}


# --- Staccato (bursts with pauses) from the Manual tab ------------------------------------


def test_burst_pattern_adds_up_and_never_ends_on_a_pause():
    import sequence

    two_s_per_ml = lambda amount: amount * 2  # noqa: E731
    assert sequence.burst_pattern(10, 3, 5, two_s_per_ml) == [
        ("pump", 6),
        ("gap", 5.0),
        ("pump", 6),
        ("gap", 5.0),
        ("pump", 6),
        ("gap", 5.0),
        ("pump", pytest.approx(2)),  # the last, smaller burst takes what's left
    ]
    assert sequence.burst_pattern(9, 3, 5, two_s_per_ml)[-1] == ("pump", 6)
    assert sequence.burst_pattern(2, 5, 5, two_s_per_ml) == [("pump", 4)]  # burst ≥ dose: one go
    assert sequence.burst_pattern(0, 1, 5, two_s_per_ml) == []
    assert [sequence.burst_total(t, b) for t, b in ((10, 3), (9, 3), (2, 5))] == [4, 3, 1]


def test_staccato_turns_each_head_on_and_off_per_burst(pumps, qt_loop, caplog):
    window, sent = pumps
    _, loop = qt_loop
    start = loop.time()
    with caplog.at_level("INFO", logger="JebaoGUI"):
        dispense_and_wait(loop, window, [("A", 1), ("A", 2)], 0.3, "time", 0.1, 0.15)
    assert loop.time() - start >= 0.3 + 2 * 0.15  # three bursts, two pauses
    assert sent[0] == ("A", {"channe1": True, "channe2": True})  # the first burst starts together
    for ch in (1, 2):
        assert sent.count(("A", {f"channe{ch}": True})) == 2  # bursts 2 and 3, one head at a time
        assert sent.count(("A", {f"channe{ch}": False})) == 3  # after each burst
    assert "3 bursts" in caplog.text and "in bursts of 0.1 s, 0.15 s apart" in caplog.text
    assert window.head_runs == {} and window.head_gaps == {} and window._motor_jobs == 0


def test_a_staccato_by_volume_uses_the_heads_rate(pumps):
    window, _ = pumps
    window.config.get_pump("A")["calibration"][0] = 6.0  # mL/min: 10 s per mL
    pattern = window.dispense_pattern("A", 1, 2.5, "volume", 1.0, 30)
    assert pattern == [
        ("pump", pytest.approx(10)),
        ("gap", 30.0),
        ("pump", pytest.approx(10)),
        ("gap", 30.0),
        ("pump", pytest.approx(5)),
    ]
    assert window.dispense_pattern("A", 1, 2.5, "volume") == [("pump", pytest.approx(25))]


async def until(check, limit=3.0):
    """Wait (on the event loop) until ``check()`` is true; fail after ``limit`` seconds."""
    loop = asyncio.get_running_loop()
    end = loop.time() + limit
    while not check():
        assert loop.time() < end, "timed out waiting"
        await asyncio.sleep(0.02)


def state_of(window, key):
    return (window.run_state(*key) or ("",))[0]


def test_pause_stops_the_clock_between_bursts_and_cancel_ends_the_dose(pumps, qt_loop, caplog):
    window, sent = pumps
    _, loop = qt_loop
    key = ("A", 3)

    async def scenario():
        tasks = window.dispense([key], 0.2, "time", burst=0.1, gap=1.0)
        await until(lambda: state_of(window, key) == "between")  # first burst done, waits for the next
        assert key not in window.head_runs and window.head_busy(key) and window.busy_reason()
        _state, progress, left = window.run_state(*key)
        assert progress == pytest.approx(0.5) and 0 < left <= 1.0
        window.pause_heads([key])
        assert state_of(window, key) == "paused"
        await asyncio.sleep(0.15)  # the clock ticks in steps of 0.1 s: let the last one land
        frozen = window.head_gaps[key].remaining
        await asyncio.sleep(0.3)
        assert window.head_gaps[key].remaining == pytest.approx(frozen) and frozen > 0
        window.resume_heads([key])
        assert state_of(window, key) == "between"
        window.cancel_heads([key])
        await asyncio.gather(*tasks)

    with caplog.at_level("INFO", logger="JebaoGUI"):
        loop.run_until_complete(scenario())
    assert "JP 1 · CH3: dispensing cancelled" in caplog.text
    assert sent.count(("A", {"channe3": True})) == 1  # the second burst never started
    assert sent[-1] == ("A", {"channe3": False})
    assert window.head_gaps == {} and window.run_state(*key) is None


def test_a_head_between_bursts_keeps_its_channel(pumps, qt_loop, monkeypatch, caplog):
    window, sent = pumps
    _, loop = qt_loop
    monkeypatch.setitem(window.config.data, "guard", {"one_per_channel": True})

    async def scenario():
        tasks = window.dispense([("A", 1)], 0.2, "time", burst=0.1, gap=2.0)
        await until(lambda: state_of(window, ("A", 1)) == "between")
        with caplog.at_level("WARNING", logger="JebaoGUI"):
            assert window.dispense([("A", 1)], 1, "time") == []  # busy: still mid-dose
            assert window.dispense([("B", 1)], 1, "time") == []  # B's CH1 is the same channel
        assert window.channel_problems([("B", 1)])
        window.pause_heads([("A", 1)])  # a paused head lets the channel go, as a paused run does
        assert not window.channel_problems([("B", 1)])
        window.cancel_heads([("A", 1)])
        await asyncio.gather(*tasks)

    loop.run_until_complete(scenario())
    assert "already running" in caplog.text and "already pumping into CH1" in caplog.text
    assert not any(d == "B" for d, _a in sent)


def test_too_many_bursts_starts_nothing(pumps, caplog):
    window, sent = pumps
    with caplog.at_level("ERROR", logger="JebaoGUI"):
        assert window.dispense([("A", 1)], 100, "time", burst=0.001, gap=0) == []
    assert "too many" in caplog.text and sent == []
