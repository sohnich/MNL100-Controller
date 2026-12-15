from PyQt5.QtWidgets import *
from PyQt5.Qt import QIcon
from mnl100 import MNL100Error
import sohnichQt as sqt
import menu_functions as mf
import mnl100_helper as mnl
import quick_tools as qt


class MainWindow(QMainWindow):
    def __init__(self, startup):
        super().__init__()
        self.startup = startup
        self.setWindowTitle('MNL100 Controller')
        self.setMinimumSize(800, 600)
        self.main_view = MainView(startup)

        main_menu = sqt.MainMenu(self)
        main_menu.add('File', 'Laser', 'Help')

        main_menu.define(self, 'File', 'Settings', mf.file_settings, shortcut='ctrl+alt+s')
        main_menu.define(self, 'File', 'Exit', mf.file_exit, shortcut='ctrl+q')

        main_menu.define(self, 'Laser', 'Emergency Stop', mnl.emergencyStop)
        main_menu.define(self, 'Laser', 'Disconnect', mf.laser_disconnect, shortcut='ctrl+w')
        main_menu.define(self, 'Laser', 'New Connection...', mf.laser_newConnection, shortcut='ctrl+n')
        main_menu.define(self, 'Laser', 'Clear Output Log', self.main_view.cls, shortcut='ctrl+e')

        main_menu.define(self, 'Help', 'Startup Log...', mf.help_startupLog)
        main_menu.define(self, 'Help', 'Getting Started...', mf.help_gettingStarted)
        main_menu.define(self, 'Help', 'About', mf.help_about)

        main_menu.actions['Settings'].setIcon(qt.getIcons()['settings'])
        main_menu.actions['Emergency Stop'].setIcon(qt.getIcons()['stop'])

        view = QWidget()
        view.setLayout(self.main_view)
        self.setCentralWidget(view)

    def closeEvent(self, event):
        mnl.emergencyStop()
        try:
            mnl.shutdown()
        except (AttributeError, MNL100Error):
            pass
        event.accept()


class MainView(QVBoxLayout):
    def __init__(self, startup):
        super().__init__()
        self.startup = startup
        self.Laser = qt.LaserContainer.laser
        self.mode = None
        self.FireOrder = None
        self.Terminal = qt.Terminal()
        run_button, stop_button = QPushButton('Run'), QPushButton('Stop')
        run_button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        stop_button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.mode_options = QComboBox()
        self.duration = QDoubleSpinBox()
        self.pulses = QSpinBox()
        row1, row2, row3, row4 = QHBoxLayout(), QHBoxLayout(), QHBoxLayout(), QHBoxLayout()

        # widget configuration
        self.mode_options.addItems(['Auto', 'Limit', 'Burst'])
        self.duration.setSuffix(' s')
        self.duration.setRange(0, 600)
        self.pulses.setRange(0, 100)
        run_button.clicked.connect(self.run)
        stop_button.clicked.connect(self.stop)

        # UI
        row1.addWidget(QLabel('Firing Mode:'))
        row1.addWidget(self.mode_options)
        row2.addWidget(QLabel('Fire Duration:'))
        row2.addWidget(self.duration)
        row3.addWidget(QLabel('Fire Shots:'))
        row3.addWidget(self.pulses)
        row4.addWidget(QLabel('Laser Output Log:'))
        row4.addStretch()
        row4.addWidget(run_button)
        row4.addWidget(stop_button)

        # render
        self.addLayout(row1)
        self.addLayout(row2)
        self.addLayout(row3)
        self.addLayout(row4)
        self.addWidget(self.Terminal)

    def _stby(self):
        try:
            self.Laser.standby(False)
            return False
        except (AttributeError, MNL100Error):
            msg = 'Improper laser connection, terminating request.'
            button = QMessageBox.critical(QWidget(), 'Connect Error', msg, buttons=QMessageBox.Ok)
            return True

    def cls(self):
        self.Terminal.clear()

    def run(self):
        self.Laser = qt.LaserContainer.laser
        if self._stby():
            return

        mode = self.mode_options.currentText().lower()
        if mode == 'limit':
            log = f'\nRunning for {self.duration.value()}s:'
            self.FireOrder = mnl.FireFor(self.Laser, self.duration.value())
        elif mode == 'burst':
            log = f'\nRunning for {self.pulses.value()} shots:'
            self.FireOrder = mnl.FireShots(self.Laser, self.pulses.value())
        elif mode == 'auto':
            log = f'\nRunning on auto:'
            self.FireOrder = mnl.Fire(self.Laser)
        else:
            raise ValueError(f'Corrupt firing mode: "{self.mode_options.currentText}"')
        self.Terminal.print(log)
        self.FireOrder.UpdateTerminal.connect(self.Terminal.print)
        self.FireOrder.start()

    def stop(self):
        if self._stby():
            return
        self.Terminal.print('Cancelling Firing Order...')
        self.FireOrder.requestInterruption()
        self.Laser.stop()
