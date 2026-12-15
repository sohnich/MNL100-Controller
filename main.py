"""
Author: Hunter Parker, 2026
Brief: MNL100 Controller. Source code for lab 2D UV Laser controls. Supports "auto" to run continuously, along with
"burst" and "limit" to run by pulse count or by duration.
TODO:
- Multiple serial device support?
"""


import startup as stp
import controller_window as cw
import mnl100_helper as mnl
import quick_tools as qt
import traceback
import serial
import numpy as np
# import sohnichQt as sqt
# import qdarkstyle
# from matplotlib.pyplot import style
import sys
from PyQt5.QtWidgets import *
from PyQt5.QtCore import Qt

_dev_startup_bypass = False

try:
    from ctypes import windll  # Only exists on Windows.
    app_id = 'Sohnich.MNL100_Controller'
    windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
except ImportError:
    pass


# add error GUI dialog
class Error(QDialog):
    def __init__(self, msg):
        super().__init__()
        text = QLabel(str(msg))
        text.setWordWrap(True)
        button = QPushButton('OK')
        button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        button.clicked.connect(self.shutdown)
        quick_layout = QVBoxLayout()
        quick_layout.addWidget(text)
        quick_layout.addWidget(button, alignment=Qt.AlignCenter)
        self.setLayout(quick_layout)
        self.setWindowTitle('Fatal Error')
        self.setMinimumSize(400, 200)
        self.setWindowIcon(qt.getIcons()['fatal'])
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)  # remove weird question mark
        self.exec()

    def closeEvent(self, event):
        event.accept()
        self.shutdown()

    @staticmethod
    def shutdown():
        mnl.emergencyStop()
        QApplication.quit()


# add error tracebacks for debugging
def _manual_traceback(type, code, trace):
    Error(code)
    traceback.print_exception(type, code, trace)


# connect error traceback
sys.excepthook = _manual_traceback

# start application
app = QApplication([])
if _dev_startup_bypass:
    Window1 = cw.MainWindow(None)
    Window1.show()
else:
    Window0 = stp.LaserBeam()
    Window1 = cw.MainWindow(Window0)
    Window0.show()
    Window0.finished.connect(Window1.show)
app.setWindowIcon(qt.getIcons()['logo'])
app.exec_()
