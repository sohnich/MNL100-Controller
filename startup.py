from PyQt5.QtWidgets import *
from PyQt5.QtCore import Qt, QTimer
from mnl100 import MNL100Error
import mnl100_helper as mnl
import quick_tools as qt


class Startup:
    def __init__(self):
        self.terminal = None


class LaserBeam(QDialog):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(500, 100)
        self.view = QVBoxLayout()
        self.laser = None
        Start.terminal = qt.Terminal()

        # Make relevant widgets
        self.loading = QProgressBar()
        self.label   = QLabel('Preparing startup...')
        self.terminal = Start.terminal

        # config widgets
        self.loading.setMinimum(0)
        self.loading.setMaximum(5)
        self.loading.setValue(0)

        # format window
        self.view.addWidget(self.label)
        self.view.addWidget(self.loading)
        self.view.addWidget(self.terminal)

        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setLayout(self.view)
        QTimer.singleShot(1000, self.session)

    def session(self):
        self.label.setText('Shutting down laser')
        mnl.emergencyStop(self.terminal)
        try:
            mnl.shutdown()
        except (AttributeError, MNL100Error):
            pass
        qt.LaserContainer.laser = None
        self.loading.setValue(1)
        self.label.setText('Retrieving serial data')
        devices = list(mnl.serialScan(self.terminal).keys())
        self.loading.setValue(2)
        self.label.setText('Attempting laser connection...')
        if len(devices) == 0:
            connect = mnl.connect(terminal=self.terminal)
        else:
            connect = 'no device connected. Check connection and restart'
            for i in range(len(devices)):
                try:
                    connect = mnl.connect(terminal=self.terminal, port=devices[i])
                    break
                except MNL100Error:
                    if i == len(devices) - 1:
                        err = Error(connect)
                        self.loading.setValue(5)
                        self.done(QDialog.Accepted)
                        return
                    else:
                        continue
        if connect:
            err = Error(connect)
            self.loading.setValue(5)
            self.done(QDialog.Accepted)
            return
        self.loading.setValue(3)
        self.label.setText('Configuring HV settings')
        mnl.configure(self.terminal)
        self.loading.setValue(4)
        self.label.setText('Performing final safety checks...')
        mnl.checklist(self.terminal)
        self.loading.setValue(5)
        self.close()


class Error(QDialog):
    def __init__(self, msg):
        super().__init__()
        text = QLabel(msg)
        text.setWordWrap(True)
        shutdown = QPushButton('Shutdown')
        ignore = QPushButton('Ignore')
        button_box = QHBoxLayout()

        shutdown.clicked.connect(self.shutdown)
        shutdown.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        ignore.clicked.connect(self.okay)
        ignore.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

        button_box.addWidget(shutdown)
        button_box.addWidget(ignore)
        quick_layout = QVBoxLayout()
        quick_layout.addWidget(text)
        quick_layout.addLayout(button_box)
        self.setLayout(quick_layout)
        self.setWindowTitle('Startup Error')
        self.setWindowIcon(qt.getIcons()['warning'])
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)  # remove weird question mark
        self.exec()

    def closeEvent(self, event):
        event.accept()
        self.shutdown()

    def okay(self):
        self.done(QDialog.Accepted)

    @staticmethod
    def shutdown():
        mnl.emergencyStop()
        QApplication.quit()


Start = Startup()
