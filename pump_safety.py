"""Pump safety limits: how long each pump may run before it rests (2.15.2).

One window lists every pump with its own limit ("run 30 min, then rest 10 min"), no limit, or
the default, and holds that default. It opens from Settings → Pump safety and from the Rack tab.

How it is stored (so older versions still read it): the default is ``config['guard']``
(``enabled``, ``on_min``, ``window_min``); a pump's own run time is per head in
``config['pumps'][did]['limits']`` (minutes, "off" or None, the same for all four heads when set
here) and its rest is ``config['pumps'][did]['rest_min']``. The rolling budget behind it is in
pumpguard (``window_for``, ``nonstop_rest_s``).
"""

import math

from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

import pumpguard

DEFAULT, OFF, OWN = "default", "off", "own"
RUN_MAX, REST_MAX = 600, 600  # minutes
NEW_RUN, NEW_REST = 30, 10  # what a pump gets when it's first given its own limit


def _number(x):
    """A whole number of minutes as an int (so older versions' int() reads it the same)."""
    x = round(float(x), 3)
    return int(x) if x == int(x) else x


def default_setting(config):
    """(enabled, run_min, rest_min) of the default in ``config['guard']``."""
    g = config.data.get("guard", {})
    run = float(g.get("on_min", 30))
    window = max(run, float(g.get("window_min", 60)))
    rest = pumpguard.nonstop_rest_s(pumpguard.Limit(run * 60, window * 60)) / 60
    return bool(g.get("enabled", True)), run, rest


def set_default(config, enabled, run_min, rest_min):
    g = config.data.setdefault("guard", {})
    g["enabled"] = bool(enabled)
    g["on_min"] = _number(run_min)
    g["window_min"] = _number(pumpguard.window_for(run_min * 60, rest_min * 60) / 60)


def pump_setting(config, did):
    """(mode, run_min, rest_min, mixed) of a pump. ``mixed``: its heads were set apart (the Rack
    tab before 2.15.2); then the first head with its own limit speaks for the pump."""
    pump = config.data.get("pumps", {}).get(did, {})
    limits = (list(pump.get("limits") or []) + [None] * 4)[:4]
    mixed = len({repr(x) for x in limits}) > 1
    runs = [x for x in limits if isinstance(x, (int, float)) and not isinstance(x, bool) and x > 0]
    _on, d_run, d_rest = default_setting(config)
    if runs:
        run = float(runs[0])
        rest = pump.get("rest_min")
        if not isinstance(rest, (int, float)) or isinstance(rest, bool) or rest < 0:
            g = config.data.get("guard", {})  # before 2.15.2: the default's window set the rest
            window = max(run, float(g.get("window_min", 60)))
            rest = pumpguard.nonstop_rest_s(pumpguard.Limit(run * 60, window * 60)) / 60
        return OWN, run, max(float(rest), pumpguard.min_rest_s(run * 60) / 60), mixed
    if "off" in limits:
        return OFF, d_run, d_rest, mixed
    return DEFAULT, d_run, d_rest, mixed


def set_pump(config, did, mode, run_min=NEW_RUN, rest_min=NEW_REST):
    """Give all four heads of a pump the same limit."""
    pump = config.get_pump(did)
    if mode == OWN:
        pump["limits"] = [_number(run_min)] * 4
        pump["rest_min"] = _number(max(rest_min, pumpguard.min_rest_s(run_min * 60) / 60))
    else:
        pump["limits"] = ["off" if mode == OFF else None] * 4
        pump.pop("rest_min", None)


def describe(config, did):
    """One line about a pump's limit, for the Rack tab."""
    mode, run, rest, mixed = pump_setting(config, did)
    on, d_run, d_rest = default_setting(config)
    if mode == OWN:
        text = (
            f"Runs at most {pumpguard.minutes(run * 60)} min, then rests {pumpguard.minutes(rest * 60)} min."
        )
    elif mode == OFF:
        text = "No limit: it can run nonstop."
    elif on:
        text = (
            f"Default: runs at most {pumpguard.minutes(d_run * 60)} min, "
            f"then rests {pumpguard.minutes(d_rest * 60)} min."
        )
    else:
        text = "Default (no limit): it can run nonstop."
    return text + (" Its heads were set apart; saving the pump sets all four." if mixed else "")


def overview(config, dids, name_of):
    """A line for Settings and the log, e.g. "Default: no limit. JP4, JP5: 30 min on, then 10 min
    rest. No limit: JP2."."""
    on, d_run, d_rest = default_setting(config)
    lines = [
        "Default: "
        + (
            f"{pumpguard.minutes(d_run * 60)} min on, then {pumpguard.minutes(d_rest * 60)} min rest."
            if on
            else "no limit."
        )
    ]
    groups = {}  # text -> [names]
    for did in dids:
        mode, run, rest, _mixed = pump_setting(config, did)
        if mode == OWN:
            text = f"{pumpguard.minutes(run * 60)} min on, then {pumpguard.minutes(rest * 60)} min rest"
        elif mode == OFF and on:
            text = "no limit"
        else:
            continue
        groups.setdefault(text, []).append(name_of(did))
    lines += [f"{', '.join(names)}: {text}." for text, names in groups.items()]
    return " ".join(lines)


class PumpSafetyDialog(QDialog):
    """``host``: the main window (``config``, ``cloud_devices``, ``get_device_name``)."""

    def __init__(self, host, parent=None, focus=None):
        super().__init__(parent)
        self.host = host
        self.setWindowTitle("Pump safety limits")
        self.setMinimumWidth(560)
        cfg = host.config
        lay = QVBoxLayout(self)
        about = QLabel(
            "A pump with a limit runs at most its run time, then rests, then carries on by itself, so the "
            "full volume still goes in, just later. A dose with 2 min or less left when it gets there "
            "finishes first. Time spent pumping counts across doses, so a pause between steps counts "
            "toward the rest. Use it for pumps whose circuits can overheat."
        )
        about.setWordWrap(True)
        about.setStyleSheet("color: grey;")
        lay.addWidget(about)

        box = QGroupBox("Default: for pumps left on Default")
        bl = QHBoxLayout(box)
        on, run, rest = default_setting(cfg)
        self.chk_default = QCheckBox("Limit them:")
        self.chk_default.setChecked(on)
        self.default_run, self.default_rest = self._spins(run, rest)
        bl.addWidget(self.chk_default)
        bl.addWidget(self.default_run)
        bl.addWidget(QLabel("then"))
        bl.addWidget(self.default_rest)
        bl.addStretch(1)
        self.chk_default.toggled.connect(self._default_changed)
        self.default_run.valueChanged.connect(self._default_changed)
        self.default_rest.valueChanged.connect(self._default_changed)
        lay.addWidget(box)

        pumps = QGroupBox("Each pump")
        pl = QVBoxLayout(pumps)
        grid_host = QWidget()
        grid = QGridLayout(grid_host)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setColumnStretch(0, 1)
        self.rows = {}  # did -> (combo, run spin, rest spin)
        dids = [d.get("did") for d in host.cloud_devices if d.get("did")]
        if not dids:
            grid.addWidget(QLabel("No pumps yet: log in (Refresh) first."), 0, 0)
        for r, did in enumerate(dids):
            mode, p_run, p_rest, mixed = pump_setting(cfg, did)
            name = QLabel(host.get_device_name(did))
            combo = QComboBox()
            combo.addItem("Default", DEFAULT)
            combo.addItem("No limit", OFF)
            combo.addItem("Run, then rest", OWN)
            combo.setCurrentIndex(combo.findData(mode))
            if mixed:
                combo.setToolTip("Its heads were set apart in the Rack tab; saving sets all four the same.")
            run_spin, rest_spin = self._spins(
                p_run if mode == OWN else NEW_RUN, p_rest if mode == OWN else NEW_REST
            )
            grid.addWidget(name, r, 0)
            grid.addWidget(combo, r, 1)
            grid.addWidget(run_spin, r, 2)
            grid.addWidget(rest_spin, r, 3)
            self.rows[did] = (combo, run_spin, rest_spin)
            combo.currentIndexChanged.connect(lambda _i, did=did: self._row_changed(did))
            self._row_changed(did)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(grid_host)
        scroll.setMinimumHeight(min(420, 34 * max(1, len(dids)) + 10))
        pl.addWidget(scroll)
        hint = QLabel(
            "Run and rest are in minutes. A rest can't be shorter than a sixth of the run time (at least 1 min)."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("color: grey;")
        pl.addWidget(hint)
        lay.addWidget(pumps, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self._default_changed()
        if focus in self.rows:
            self.rows[focus][0].setFocus()

    def _spins(self, run, rest):
        run_spin = QSpinBox()
        run_spin.setRange(1, RUN_MAX)
        run_spin.setPrefix("run ")
        run_spin.setSuffix(" min")
        run_spin.setValue(int(round(run)))
        rest_spin = QSpinBox()
        rest_spin.setRange(1, REST_MAX)
        rest_spin.setPrefix("rest ")
        rest_spin.setSuffix(" min")
        rest_spin.setToolTip("At least a sixth of the run time (at least 1 min).")

        def floor_rest():
            rest_spin.setMinimum(math.ceil(pumpguard.min_rest_s(run_spin.value() * 60) / 60 - 1e-9))

        run_spin.valueChanged.connect(floor_rest)
        floor_rest()
        rest_spin.setValue(int(round(rest)))
        return run_spin, rest_spin

    def _default_text(self):
        if not self.chk_default.isChecked():
            return "Default (no limit)"
        return f"Default ({self.default_run.value()} on · {self.default_rest.value()} rest)"

    def _default_changed(self, *_):
        on = self.chk_default.isChecked()
        self.default_run.setEnabled(on)
        self.default_rest.setEnabled(on)
        for combo, _run, _rest in self.rows.values():
            combo.setItemText(0, self._default_text())

    def _row_changed(self, did):
        combo, run_spin, rest_spin = self.rows[did]
        own = combo.currentData() == OWN
        run_spin.setEnabled(own)
        rest_spin.setEnabled(own)

    def choices(self):
        """{did: (mode, run, rest)} as set in the window."""
        return {did: (c.currentData(), r.value(), s.value()) for did, (c, r, s) in self.rows.items()}

    def accept(self):
        cfg = self.host.config
        set_default(cfg, self.chk_default.isChecked(), self.default_run.value(), self.default_rest.value())
        for did, (mode, run, rest) in self.choices().items():
            set_pump(cfg, did, mode, run, rest)  # as shown, so what you see is what applies
        cfg.save()
        super().accept()
