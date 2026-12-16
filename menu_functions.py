import PyQt5.QtGui
from PyQt5.QtWidgets import *
from PyQt5.QtCore import Qt, QTimer
import mnl100_helper as mnl
import quick_tools as qt
from startup import Start
from mnl100 import MNL100Error


class Settings(QDialog):
    def __init__(self):
        super().__init__()
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)  # remove weird question mark
        self.setWindowTitle('Settings')
        self.setMinimumSize(400, 400)
        self.view = QVBoxLayout()
        self.prefs = mnl.Preferences()
        self.prefs.pull()

        # serial
        self.serial_ports = QComboBox()
        self.serial_ports.addItems(self.prefs.serial_all_devices)
        self.serial_ports.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.serial_ports.setCurrentText(self.prefs.port)
        self.serial_ports.currentTextChanged.connect(self.newPort)

        self.serial_description = QLabel()
        self.serial_description.setWordWrap(True)
        if self.prefs.port is not None:
            self.newDescription()

        serial_layout = QHBoxLayout()
        serial_layout.addWidget(QLabel('Serial Port'))
        serial_layout.addWidget(self.serial_ports)

        # laser config
        config_layout = QVBoxLayout()
        attenuation = QHBoxLayout()
        rep_rate = QHBoxLayout()

        self.transmission = QSpinBox()
        self.transmission.setMinimum(0)
        self.transmission.setMaximum(100)
        self.transmission.setSingleStep(10)
        self.transmission.setSuffix('%')
        self.transmission.setAlignment(Qt.AlignRight)
        self.transmission.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.transmission.setValue(self.prefs.transmission)
        self.transmission.valueChanged.connect(self.newAttenuation)

        self.rr_frequency = QSpinBox()
        self.rr_frequency.setMinimum(1)
        self.rr_frequency.setMaximum(mnl.MAX_PULSE_FREQUENCY)
        self.rr_frequency.setSuffix(' Hz')
        self.rr_frequency.setAlignment(Qt.AlignRight)
        self.rr_frequency.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.rr_frequency.setValue(self.prefs.rep_rate)
        self.rr_frequency.valueChanged.connect(self.newFreq)

        attenuation.addWidget(QLabel('Attenuator Transmission:'))
        attenuation.addWidget(self.transmission)
        rep_rate.addWidget(QLabel('Pulse Frequency:'))
        rep_rate.addWidget(self.rr_frequency)

        config_layout.addLayout(attenuation)
        config_layout.addLayout(rep_rate)

        # button box
        buttons = QDialogButtonBox.Ok | QDialogButtonBox.Cancel | QDialogButtonBox.Apply | QDialogButtonBox.RestoreDefaults
        button_box = QDialogButtonBox(buttons)
        button_box.clicked.connect(self._action)

        # serial check
        if len(self.prefs.serial_all_devices) == 0:
            self.err = self.caution('No devices found on serial! Unable to choose serial port...')
            QTimer.singleShot(500, self.err.exec)

        # render
        self.view.addWidget(QLabel('Laser Connection'))
        self.view.addWidget(self.divider())
        self.view.addLayout(serial_layout)
        self.view.addWidget(self.serial_description)
        self.view.addWidget(QLabel())
        self.view.addWidget(QLabel('Laser Configuration'))
        self.view.addWidget(self.divider())
        self.view.addLayout(config_layout)
        self.view.addStretch()
        self.view.addWidget(button_box)
        self.setLayout(self.view)

    @staticmethod
    def divider():
        divider = QFrame()
        divider.setFrameShape(QFrame.HLine)
        divider.setFrameShadow(QFrame.Sunken)
        return divider

    @staticmethod
    def caution(msg):
        dlg = QDialog()
        dlg.setWindowTitle('Warning!')
        dlg.setMinimumSize(400, 200)
        dlg.setWindowIcon(qt.getIcons()['warning'])
        dlg.setWindowFlag(Qt.WindowContextHelpButtonHint, False)

        button = QPushButton('OK')
        button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        button.clicked.connect(dlg.close)

        quick_layout = QVBoxLayout()
        quick_layout.addWidget(QLabel(msg))
        quick_layout.addWidget(button, alignment=Qt.AlignCenter)
        dlg.setLayout(quick_layout)
        return dlg

    def _action(self, s):
        # all buttons for preferences window
        button = s.text().lower()
        if button == 'ok':
            # error check, save, close
            self.prefs.store()
            self.close()

        elif button == 'apply':
            # error check, save
            self.prefs.store()

        elif button == 'cancel':
            # close
            self.close()

        elif button == 'restore defaults':
            # restore
            self.prefs = mnl.Preferences()
            self.transmission.setValue(self.prefs.transmission)
            self.rr_frequency.setValue(self.prefs.rep_rate)

    def newFreq(self):
        self.prefs.rep_rate = self.rr_frequency.value()

    def newAttenuation(self):
        self.prefs.transmission = self.transmission.value()

    def newDescription(self):
        self.serial_description.setText(f'{self.prefs.port}: {self.prefs.serial_all_devices[self.prefs.port]}')

    def newPort(self):
        self.prefs.port = self.serial_ports.currentText()
        self.newDescription()
        text = f'A new port has been selected at {self.prefs.port}, start a new laser connection?'
        button = QMessageBox.question(self, 'Port Changed', text)
        if button == QMessageBox.Yes:
            self.prefs.store()
            laser_newConnection()
            return
        else:
            return


class Connection(QDialog):
    def __init__(self):
        super().__init__()
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)

        self.prefs = mnl.Preferences()
        self.prefs.pull()
        if len(self.prefs.serial_all_devices) == 0:
            self.setWindowTitle('Connect Error')
            self.setMinimumSize(400, 200)
            self.setWindowIcon(qt.getIcons()['warning'])
            msg = QLabel('No serial device found, cannot initiate connection')
            msg.setWordWrap(True)
            button = QPushButton('OK')
            button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            button.clicked.connect(self.close)
            quick_layout = QVBoxLayout()
            quick_layout.addWidget(msg)
            quick_layout.addWidget(button, alignment=Qt.AlignCenter)
            self.setLayout(quick_layout)
            self.done(0)
        elif len(self.prefs.serial_all_devices) > 0:
            self.setMinimumSize(500, 200)
            self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
            self.msg = QLabel(f'Starting new laser connection @{self.prefs.port}...')
            self.terminal = qt.Terminal()
            self.loading = QProgressBar()
            self.loading.setMaximum(4)
            self.loading.setMinimum(0)
            self.loading.setValue(0)
            quick_layout = QVBoxLayout()
            quick_layout.addWidget(self.msg)
            quick_layout.addWidget(self.loading)
            quick_layout.addWidget(self.terminal)
            self.setLayout(quick_layout)
            QTimer.singleShot(500, self.startConnection)
        else:
            raise ValueError(f'Unknown device connection count: {list(self.prefs.serial_all_devices.keys())}')

    def startConnection(self):
        self.loading.setValue(1)
        try:
            connection = mnl.connect(terminal=self.terminal, port=self.prefs.port)
        except MNL100Error:
            msg = 'Improper laser connection, terminating request.'
            QMessageBox.critical(QWidget(), 'Connect Error', msg, buttons=QMessageBox.Ok)
            self.close()
            self.done(0)
            connection = False
        if connection:
            raise ValueError('Laser connection unexpectedly failed, check port settings')
        elif connection is None:
            self.msg.setText('Configuring HV settings')
            self.loading.setValue(2)
            mnl.configure(self.terminal)
            self.msg.setText('Performing final safety checks...')
            self.loading.setValue(3)
            new_laser = mnl.checklist(self.terminal)
            self.loading.setValue(4)
            qt.LaserContainer.laser = new_laser
            self.close()
            self.done(0)


def file_settings():
    dialog = Settings()
    dialog.exec()


def file_exit():
    mnl.emergencyStop()
    try:
        mnl.shutdown()
    except (AttributeError, MNL100Error):
        pass
    QApplication.quit()


def laser_disconnect():
    mnl.emergencyStop()
    try:
        mnl.shutdown()
    except (AttributeError, MNL100Error):
        pass


def laser_newConnection():
    mnl.emergencyStop()
    try:
        qt.LaserContainer.laser.close()
    except (AttributeError, MNL100Error):
        pass
    dialog = Connection()
    dialog.exec()


def help_startupLog():
    dlg = QDialog()
    dlg.setWindowTitle('Startup Log')
    dlg.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
    dlg.setMinimumSize(800, 400)
    quick_layout = QHBoxLayout()
    quick_layout.addWidget(Start.terminal)
    dlg.setLayout(quick_layout)
    dlg.exec()


def help_gettingStarted():
    dlg = QDialog()
    dlg.setWindowTitle('Getting Started')
    dlg.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
    dlg.setMinimumSize(600, 800)
    with open(qt.getPath('resources', 'user_instructions.htm'), 'r') as file:
        getting_started = file.read()
    text = QLabel()
    text.setTextFormat(Qt.RichText)
    text.setText(getting_started)
    text.setWordWrap(True)
    quick_layout = QHBoxLayout()
    quick_layout.addWidget(text)
    dlg.setLayout(quick_layout)
    dlg.exec()


def help_about():
    dlg = QDialog()
    dlg.setWindowTitle('About MNL100 Controller')
    dlg.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
    dlg.setMinimumSize(600, 650)

    image, text, version = QLabel(), QLabel(), QLabel()
    logo = PyQt5.QtGui.QPixmap(qt.getPath('assets', 'logo.svg'))
    image.setPixmap(logo.scaled(400, 400, Qt.KeepAspectRatio, Qt.SmoothTransformation))
    year = mnl.time.localtime().tm_year
    if year > 2026:
        year = f'2026-{year}'
    text.setText(f'Copyright ©{year} Hunter Parker')
    version.setText(f'UW Ions: MNL100 UV Laser Controller v{qt.release}')
    quick_layout = QVBoxLayout()
    quick_layout.addWidget(image, alignment=Qt.AlignCenter)
    quick_layout.addWidget(version, alignment=Qt.AlignCenter)
    quick_layout.addWidget(text, alignment=Qt.AlignCenter)
    quick_layout.addStretch()
    dlg.setLayout(quick_layout)
    dlg.exec()
