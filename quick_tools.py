import sys
from os import path, getcwd
from pathlib import Path
from sys import platform
from PyQt5.Qt import QIcon
from mnl100 import MNL100
from PyQt5.QtWidgets import QTextEdit


class AppLaser:
    """
    This acts as a container for the app's laser object used to send pulse commands to the UV laser and change
    configurations. This way, all scopes can access the laser object. Behaves similarly to Preferences.

    Workflow should be:
    0. Instantiate this container when imported
    1. Startup - wipe any existing AppLaser container
    2. Controller Window - check for existing AppLaser.laser attribute when run command is received. If None, use the
        Startup laser. If this laser was never connected in startup (user clicked "Ignore"), a fatal error might occur.
    3. Menu Functions - If a New Connection command is received, set a successful laser connection "global laser" object
        in the AppLaser container.
    """
    def __init__(self, new_laser: None | MNL100 = None):
        self.laser = new_laser


class Terminal(QTextEdit):
    def __init__(self):
        super().__init__()
        self.setReadOnly(True)
        self.cursor = None

    def print(self, *msgs):
        buffer = self.toPlainText()
        msg = ' '.join(msgs)
        if self.cursor is not None:
            self.setText(f'{buffer[:self.cursor]}\n{msg}')
        else:
            self.setText(f'{buffer}\n{msg}')
        self.verticalScrollBar().setValue(self.verticalScrollBar().maximum())
        if '\r' in msg:     # too lazy to find the \r just treats them all as if they start with \r
            self.cursor = len(buffer[:self.cursor])
        else:
            self.cursor = None
        self.repaint()

    def clear(self):
        self.setText('')
        self.repaint()


def genPath(filename: str, install: bool):
    """Generates and returns a Path object that goes in the appropriate folder based on OS."""
    from mnl100_helper import APPNAME
    os_fp = platform
    if os_fp == 'win32':
        if install:
            new_path = fr'C:\Program Files\{APPNAME}\{filename}'
        else:
            new_path = path.expandvars(fr'%APPDATA%\{APPNAME}\{filename}')
    elif os_fp == 'linux':
        if install:
            new_path = f'/opt/{APPNAME}/{filename}'
        else:
            new_path = Path(f'~/.config/{APPNAME}/{filename}').expanduser()
    elif os_fp == 'darwin':
        if install:
            new_path = f'/Applications/{APPNAME}.app/Contents/Resources/{filename}'
        else:
            new_path = Path(f'~/Library/Preferences/{APPNAME}/{filename}').expanduser()
    else:
        raise ValueError(f'unknown operation system {os_fp}')
    return new_path


def getPath(parent: str, child: str):
    """Finds and returns OS specific path to file in a given parent directory."""
    return path.join(path.dirname(path.abspath(__file__)), parent, child)


def getIcons():
    """Returns dictionary of app asset icons"""
    ICONS = {
        'fatal': QIcon(getPath('assets', 'fatal_512.png')),
        'logo': QIcon(getPath('assets', 'logo.svg')),
        'settings': QIcon(getPath('assets', 'settings.png')),
        'stop': QIcon(getPath('assets', 'stop_250.png')),
        'warning': QIcon(getPath('assets', 'warning_330.png'))
    }
    if platform == 'win32':
        ICONS['logo'] = QIcon(getPath('assets', 'logo.ico'))
    return ICONS


LaserContainer = AppLaser()
release = '1.0.3'
