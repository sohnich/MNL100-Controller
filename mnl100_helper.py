import quick_tools as qt
from serial.tools import list_ports
from pathlib import Path
from datetime import datetime
from mnl100 import MNL100, MNL100Error, print_flags
from PyQt5.QtCore import QThread
import jsonpickle
import json
import os
import subprocess
import sys
import time


APPNAME = 'MNL100 Controller'
MAX_PULSE_FREQUENCY = 25


class Preferences:
    def __init__(self):
        # initialize all settings with default values
        self.serial_all_devices = None
        self.port = None
        self._config_serial()
        self.rep_rate = 10          # repetition rate while looking at the beam
        self.HV_percent = 100
        self.transmission = 100     # attenuator transmission (100 = fully open = max energy)

    def _config_serial(self):
        self.serial_all_devices = serialScan()
        if len(self.serial_all_devices) == 0:
            self.port = None
        else:
            self.port = self.serial_all_devices[0]

    def store(self):
        """Store values to app preferences file."""
        with open(qt.genPath('preferences.json', False), 'w') as file:
            file.write(jsonpickle.encode(self, indent=4))

    def pull(self):
        """Attempt to read saved settings, then overwrite this object."""
        try:
            with open(qt.genPath('preferences.json', False), 'r') as file:
                prefs_raw = file.read()
                try:
                    prefs = jsonpickle.decode(prefs_raw)
                    self.__dict__.update(prefs.__dict__)
                    self._config_serial()
                except json.decoder.JSONDecodeError:
                    # file is corrupted, make a new one
                    self.store()
        except FileNotFoundError:
            try:
                self.store()    # create a file
                print('new file loaded')
            except FileNotFoundError:
                Path(qt.genPath('', False)).mkdir(parents=True)    # create the directory, then the file
                self.store()
                print('new directory prepared for file')


# ##---------------------------------// MNL FUNCTIONS //---------------------------------## #

LOG, SPOTS = [], []


def _quiet(fn):
    """Run a status request without printing TX/RX (it is still in laser.log)."""
    v, qt.LaserContainer.laser.verbose = qt.LaserContainer.laser.verbose, False
    try:
        return fn()
    finally:
        qt.LaserContainer.laser.verbose = v


def _last_shot_uJ(s7):
    """Last single-shot energy from STATUS 7 (field zzzz, chars 20-23 of the reply)."""
    raw = s7["raw"]
    return round(int(raw[20:24], 16) * 250 / 64000, 2) if len(raw) >= 24 else None


def _record(kind, **info):
    LOG.append({"time": datetime.now(), "kind": kind, **info})


def fire_shots(n, laser, timeout_s=None):
    """Fire exactly n shots (burst mode). Laser must be in STANDBY."""
    s7 = _quiet(laser.status7)
    hz = s7["frequency_set"]
    shots0 = _quiet(laser.status8)["shot_counter"]
    laser.set_quantity(n)
    laser.start_burst()
    deadline = time.time() + n / hz + (timeout_s or 10)
    try:
        while (s7 := _quiet(laser.status7))["mode"] == "burst":
            if time.time() > deadline:
                raise RuntimeError("burst did not finish in time")
            time.sleep(0.2)
    finally:
        if _quiet(laser.status7)["mode"] != "off":
            laser.stop()
    s8 = _quiet(laser.status8)
    fired = s8["shot_counter"] - shots0
    _record("burst", shots_requested=n, shots_fired=fired, rep_hz=hz, hv_percent=s7["hv_percent"],
            energy_avg_uJ=s8["energy_avg_uJ"], energy_last_uJ=_last_shot_uJ(s7), temp1_C=s8["temp1_C"])
    print(f"   fired {fired}/{n} shots | energy: last {_last_shot_uJ(s7)} µJ, "
          f"20-shot avg {s8['energy_avg_uJ']} µJ | T1 {s8['temp1_C']} °C")


def fire_for(seconds, laser):
    """Fire continuously at the current rate for `seconds`, then STOP. Laser must be in STANDBY."""
    s7 = _quiet(laser.status7)
    shots0 = _quiet(laser.status8)["shot_counter"]
    laser.start_repetition()
    t0 = time.time()
    try:
        while (t := time.time() - t0) < seconds:
            s8 = _quiet(laser.status8)
            print(f"\r   t={t:5.1f}/{seconds} s  shots={s8['shot_counter'] - shots0:5d}  "
                  f"E_avg={s8['energy_avg_uJ']:6.1f} µJ  T1={s8['temp1_C']} °C ", end="")
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\n   interrupted")
    finally:
        laser.stop()
        print()
    s8 = _quiet(laser.status8)
    _record("repetition", seconds=round(time.time() - t0, 1), shots_fired=s8["shot_counter"] - shots0,
            rep_hz=s7["frequency_set"], hv_percent=s7["hv_percent"], energy_avg_uJ=s8["energy_avg_uJ"],
            temp1_C=s8["temp1_C"])


def attenuator(pct, timeout_s=20):
    """Set attenuator transmission (0.5 % steps), wait until the stepper has arrived, then read back."""
    nn = round(pct * 2)
    if not 0 <= nn <= 200:
        raise ValueError("transmission must be 0..100 %")
    qt.LaserContainer.laser.raw(f"O4{nn:02X}")
    t0 = time.time()
    while True:
        time.sleep(0.3)
        uv = _quiet(lambda: qt.LaserContainer.laser.raw("UV"))              # 'UV' aa bbbb(set pos) cccc(actual pos) dd
        mode, set_pos, act_pos = int(uv[2:4], 16), int(uv[4:8], 16), int(uv[8:12], 16)
        if act_pos == set_pos and not (mode & 0x02):      # arrived, and not in init/index search
            break
        if time.time() - t0 > timeout_s:
            raise RuntimeError(f"attenuator did not settle: at step {act_pos}, target {set_pos}")
    actual = int(uv[12:14], 16) / 2
    _record("attenuator", transmission_set_pct=nn / 2, transmission_actual_pct=actual,
            stepper_pos=act_pos, settle_s=round(time.time() - t0, 1))
    print(f"   attenuator: set {nn / 2:.1f} %, actual {actual:.1f} % "
          f"(stepper at {act_pos}, settled in {time.time() - t0:.1f} s)")

# ##-----------------------------// Modded MNL FUNCTIONS //-----------------------------## #


class Fire(QThread):
    """
    Laser needs a normal "on" function like other normal non-pythonified lasers. This implements it via a QThread to
    prevent the application from freezing in a while loop, and supporting interruption.
    """
    def __init__(self, laser, terminal: qt.Terminal = None):
        super().__init__()
        self.laser = laser
        self.stopped = False
        self.terminal = terminal

    def run(self):
        """
        Modded version of mnl100_helper.fire_for.

        Fire continuously at the current rate for `seconds`, then STOP. Laser must be in STANDBY.
        """
        s7 = _quiet(self.laser.status7)
        shots0 = _quiet(self.laser.status8)["shot_counter"]
        self.laser.start_repetition()
        t0 = time.time()
        while not self.stopped:
            s8 = _quiet(self.laser.status8)
            print(f"\r   shots={s8['shot_counter'] - shots0:5d}  "
                  f"E_avg={s8['energy_avg_uJ']:6.1f} µJ  T1={s8['temp1_C']} °C ", end="")
            if self.terminal:
                self.terminal.print(f"\r   shots={s8['shot_counter'] - shots0:5d}  "
                                    f"E_avg={s8['energy_avg_uJ']:6.1f} µJ  T1={s8['temp1_C']} °C ")
            time.sleep(0.5)
        s8 = _quiet(self.laser.status8)
        _record("repetition", seconds=round(time.time() - t0, 1), shots_fired=s8["shot_counter"] - shots0,
                rep_hz=s7["frequency_set"], hv_percent=s7["hv_percent"], energy_avg_uJ=s8["energy_avg_uJ"],
                temp1_C=s8["temp1_C"])

    def stop(self):
        self.stopped = True


class FireFor(QThread):
    """
    Modded version of fire_for() to support interruption.
    """
    def __init__(self, laser, seconds, terminal: qt.Terminal = None):
        super().__init__()
        self.laser = laser
        self.seconds = seconds
        self.terminal = terminal

    def run(self):
        """Fire continuously at the current rate for `seconds`, then STOP. Laser must be in STANDBY."""
        s7 = _quiet(self.laser.status7)
        shots0 = _quiet(self.laser.status8)["shot_counter"]
        self.laser.start_repetition()
        t0 = time.time()
        try:
            while (t := time.time() - t0) < self.seconds:
                if self.isInterruptionRequested():
                    break
                s8 = _quiet(self.laser.status8)
                if self.terminal:
                    self.terminal.print(f"\r   t={t:5.1f}/{self.seconds} s  shots={s8['shot_counter'] - shots0:5d}"
                                        f"  E_avg={s8['energy_avg_uJ']:6.1f} µJ  T1={s8['temp1_C']} °C ")
                print(f"\r   t={t:5.1f}/{self.seconds} s  shots={s8['shot_counter'] - shots0:5d}  "
                      f"E_avg={s8['energy_avg_uJ']:6.1f} µJ  T1={s8['temp1_C']} °C ", end="")
                time.sleep(0.5)
        except KeyboardInterrupt:
            print("\n   interrupted")
        finally:
            self.laser.stop()
            print()
        s8 = _quiet(self.laser.status8)
        _record("repetition", seconds=round(time.time() - t0, 1), shots_fired=s8["shot_counter"] - shots0,
                rep_hz=s7["frequency_set"], hv_percent=s7["hv_percent"], energy_avg_uJ=s8["energy_avg_uJ"],
                temp1_C=s8["temp1_C"])

    def stop(self):
        self.requestInterruption()


class FireShots(QThread):
    """
    Modded version of fire_shots() to support interruption.
    """
    def __init__(self, laser, pulses, timeout_s=None, terminal: qt.Terminal = None):
        super().__init__()
        self.laser = laser
        self.n = pulses
        self.timeout_s = timeout_s
        self.terminal = terminal

    def run(self):
        """Fire exactly n shots (burst mode). Laser must be in STANDBY."""
        s7 = _quiet(self.laser.status7)
        hz = s7["frequency_set"]
        shots0 = _quiet(self.laser.status8)["shot_counter"]
        self.laser.set_quantity(self.n)
        self.laser.start_burst()
        deadline = time.time() + self.n / hz + (self.timeout_s or 10)
        try:
            while (s7 := _quiet(self.laser.status7))["mode"] == "burst":
                if self.isInterruptionRequested():
                    break
                if time.time() > deadline:
                    raise RuntimeError("burst did not finish in time")
                time.sleep(0.2)
        finally:
            if _quiet(self.laser.status7)["mode"] != "off":
                self.laser.stop()
        s8 = _quiet(self.laser.status8)
        fired = s8["shot_counter"] - shots0
        _record("burst", shots_requested=self.n, shots_fired=fired, rep_hz=hz, hv_percent=s7["hv_percent"],
                energy_avg_uJ=s8["energy_avg_uJ"], energy_last_uJ=_last_shot_uJ(s7), temp1_C=s8["temp1_C"])
        print(f"   fired {fired}/{self.n} shots | energy: last {_last_shot_uJ(s7)} µJ, "
              f"20-shot avg {s8['energy_avg_uJ']} µJ | T1 {s8['temp1_C']} °C")
        if self.terminal:
            self.terminal.print(f"   fired {fired}/{self.n} shots | energy: last {_last_shot_uJ(s7)} µJ, "
                                f"20-shot avg {s8['energy_avg_uJ']} µJ | T1 {s8['temp1_C']} °C")

    def stop(self):
        self.requestInterruption()


# ##-----------------------------------// MNL CODE //-----------------------------------## #


def emergencyStop(terminal=None):
    if "laser" in globals():
        try:
            qt.LaserContainer.laser.stop()
        finally:
            qt.LaserContainer.laser.laser_off()
        if terminal:
            terminal.print("[HELPER_STOP]: STOP + HV OFF sent")
        else:
            print("STOP + HV OFF sent")
    else:
        if terminal:
            terminal.print("[HELPER_STOP]: not connected yet")
        else:
            print("not connected yet")


def serialScan(terminal=None):
    buffer = []

    for p in list_ports.comports():

        if "/dev/cu." in p.device or sys.platform != "darwin":
            if terminal:
                terminal.print(f"{p.device:<35} {p.description}")
            else:
                print(f"{p.device:<35} {p.description}")
            buffer.append(p.device)

    if sys.platform == "darwin":
        caffeinate = subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
        if terminal:
            terminal.print("[HELPER_SCAN]: caffeinate running - Mac will not idle-sleep while this notebook is open")
        else:
            print("caffeinate running - Mac will not idle-sleep while this notebook is open")

    return buffer


def connect(terminal=None, port=None):
    """
    These checks only read from the laser; nothing fires. They confirm that:
        - the cable and port work;
        - the laser reports **READY**;
        - no error or interlock flags are set.
    """
    # Re-running cell before closing the previous laser connection can leave the laser in a state where it is still
    # running or has high voltage on.

    # if "laser" in globals():
    #     try:
    #         laser.close()
    #     except Exception:
    #         pass

    # global laser
    global CAPS
    if port is None:
        prefs = Preferences()
        prefs.pull()
        PORT = prefs.port
    else:
        PORT = port
    if PORT is None:
        msg = 'no device connected. Check connection and restart'
        if terminal:
            terminal.print('[HELPER_CONNECT]: ' + msg)
        return msg
    qt.LaserContainer.laser = MNL100(PORT, verbose=True)

    # --- what is this laser? (GetVer3 reply: V3 uu vv ää öö wwwwwwww nn <type text>)
    v3 = qt.LaserContainer.laser.raw("V3")  # reply data starts with 'V' only (not 'V3'):
    #   V | uu rev | vv release | ää type1 | öö type2 | wwwwwwww firmware text | nn length | model text
    fw_text = v3[9:17].strip()  # e.g. 'V 002.61'
    release = int(v3[3:5], 16)  # release byte vv = installed options
    laser_type = {0: "not set", 1: "MINex/LTX/OPTEX", 2: "MSG", 3: "MNL"}[(release >> 4) & 0b11]
    CAPS = {
        "HV control": bool(release & 0x08),  # bit 3
        "energy monitor": bool(release & 0x40),  # bit 6
        "shutter": not (release & 0x01),  # bit 0 = 1 means NO shutter
        "attenuator": bool(release & 0x02),  # bit 1
    }
    if terminal:
        terminal.print(f"\n[HELPER_CONNECT]: firmware {fw_text}, type {laser_type} ({v3[19:]}), release byte 0x{release:02X} = {release:08b}b")
    else:
        print(f"\nfirmware {fw_text}, type {laser_type} ({v3[19:]}), release byte 0x{release:02X} = {release:08b}b")
    for name, present in CAPS.items():
        if terminal:
            terminal.print(f"   {'■' if present else '·'} {name}")
        else:
            print(f"   {'■' if present else '·'} {name}")

    warnings = []
    try:
        if float(fw_text.split()[-1]) < 2.58:
            warnings.append(f"firmware {fw_text} is older than 2.58 - the 'W' keep-alive command may be "
                            "unsupported - change the keep-alive command in mnl100.py from 'W' to 'UT'")
    except ValueError:
        warnings.append(f"could not read a version number from {fw_text!r} - check the keep-alive works")

    # --- state and error flags
    s7, s8 = qt.LaserContainer.laser.status7(), qt.LaserContainer.laser.status8()
    problems = []
    if not s7["ready"]:
        problems.append("not READY - check key switch, interlock plug, enclosure, temperature")

    PEM_BIT = 0x80  # flag4 bit 7 = energy-monitor error
    if s8["flag4"] & PEM_BIT:
        if CAPS["energy monitor"]:
            warnings.append("energy-monitor error: the monitor saw no pulse or is disconnected "
                            "(possible after the fibre-coupling removal). Try laser.reset_energy_monitor_error(); "
                            "if a test shot still raises it, treat the monitor as absent and measure energy externally")
        else:
            warnings.append("energy-monitor error, but no monitor is fitted - expected, not a fault")
    if (s8["flag4"] & ~PEM_BIT) or s8["flag5"]:
        problems.append("error flags set (decoded below)")
    if s8["flag4"] or s8["flag5"]:
        print_flags(s8["flag4"], "flag4", terminal);
        print_flags(s8["flag5"], "flag5", terminal)

    if terminal:
        terminal.print(f"\n[HELPER_CONNECT]: supply {s8['supply_V']} V | temps {s8['temp1_C']}/{s8['temp2_C']} °C | "
                       f"lifetime shots {s8['shot_counter']:,}")
    print(f"\nsupply {s8['supply_V']} V | temps {s8['temp1_C']}/{s8['temp2_C']} °C | "
          f"lifetime shots {s8['shot_counter']:,}")
    if s8["supply_V"] == 0 and not s8["flag5"]:
        if terminal:
            terminal.print("[HELPER_CONNECT]:    (supply reads 0 V with no supply-error flag: not reported in this state - recheck after "
                           "STANDBY)")
        print("   (supply reads 0 V with no supply-error flag: not reported in this state - recheck after STANDBY)")

    # --- attenuator: it sits in the beam before the output, so its setting changes the energy you get
    if CAPS["attenuator"]:
        uv = qt.LaserContainer.laser.raw("UV")  # 'UV' aa bbbb cccc dd
        att_mode, att_tr = int(uv[2:4], 16), int(uv[12:14], 16) / 2
        if terminal:
            terminal.print(f"[HELPER_CONNECT]: \nattenuator: transmission {att_tr:.1f} %, initialised: {bool(att_mode & 0x01)}, "
              f"stepper error: {bool(att_mode & 0x80)}")
        print(f"\nattenuator: transmission {att_tr:.1f} %, initialised: {bool(att_mode & 0x01)}, "
              f"stepper error: {bool(att_mode & 0x80)}")
        if att_mode & 0x80:
            problems.append("attenuator stepper error (index not found) - try laser.raw('O60000') to re-initialise")
        elif att_tr < 100:
            warnings.append(f"attenuator is set to {att_tr:.1f} % transmission - it resets to ~1 % at power-on; "
                            "the cell after STANDBY sets it to ATTENUATOR_PCT")
    for w in warnings:
        if terminal:
            terminal.print("WARNING:", w)
        else:
            print("WARNING:", w)
    if terminal:
        terminal.print("[HELPER_CONNECT]: PRE-FLIGHT OK" if not problems else "[HELPER_CONNECT]: PRE-FLIGHT FAILED:\n  " + "\n  ".join(problems))
    else:
        print("PRE-FLIGHT OK" if not problems else "PRE-FLIGHT FAILED:\n  " + "\n  ".join(problems))
    return None


def configure(terminal=None):
    """
    Sets the repetition rate and HV, then reads them back from the laser. If the HV command is rejected, this firmware
    doesn't support HV control, and section 9 will be skipped.
    :param terminal:
    :return:
    """
    prefs = Preferences()
    prefs.pull()
    ALIGN_HZ = prefs.rep_rate
    HV_PERCENT = prefs.HV_percent

    qt.LaserContainer.laser.set_frequency(ALIGN_HZ)
    HV_CONTROL = CAPS["HV control"]
    if HV_CONTROL:
        qt.LaserContainer.laser.set_hv_percent(HV_PERCENT)
    else:
        if terminal:
            terminal.print("[HELPER_CONFIG]: -> no HV control on this laser: HV_PERCENT is ignored")
        else:
            print("-> no HV control on this laser: HV_PERCENT is ignored")

    s7 = qt.LaserContainer.laser.status7()
    hv_label = "HV setting" if HV_CONTROL else "internal HV reading (not adjustable)"
    if terminal:
        terminal.print(f"\n[HELPER_CONFIG]: read back: {s7['frequency_set']} Hz, {hv_label} {s7['hv_percent']}")
    print(f"\nread back: {s7['frequency_set']} Hz, {hv_label} {s7['hv_percent']}")


def checklist(terminal=None):
    CHECKLIST = {
        "everyone in the room is wearing 337 nm-rated goggles": True,
        "beam hits a card + beam block, not the chamber": True,
        "no reflective objects at beam height": True,
        "door closed / laser warning sign on": True,
        "I know where the key switch is": True,
    }
    unticked = [k for k, ok in CHECKLIST.items() if not ok]
    assert not unticked, "not ticked:\n - " + "\n - ".join(unticked)

    qt.LaserContainer.laser.standby(terminal=terminal)
    assert qt.LaserContainer.laser.status7()["standby"], "laser did not enter STANDBY"
    _record("standby")
    return qt.LaserContainer.laser


def shutdown():
    """
    Stops the laser, switches the HV off, and confirms that STANDBY is cleared.
    """
    qt.LaserContainer.laser.stop()
    qt.LaserContainer.laser.laser_off()
    print_flags(qt.LaserContainer.laser.status7()["flag1"], "flag1")  # STANDBY bit should now be ·
    _record("hv_off")
    qt.LaserContainer.laser.close()
