"""
v0.1.1
Personal Code.
Sort of a wrapper for PyQt to simplify and make it behave the way I'd prefer it to.
"""


from PyQt5.QtWidgets import *
# from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg
# from matplotlib.figure import Figure


class Textbox(QWidget):
    def __init__(self, appstate, text=''):
        ''
        super().__init__()
        self.state = appstate

        box = QLineEdit()
        box.setPlaceholderText(text)
        # box.returnPressed.connect(self.text)
        # box.selectionChanged.connect(self.text)
        box.textChanged.connect(self.text)
        # box.textEdited.connect(self.text)
        QVBoxLayout(self).addWidget(box)

    def text(self):
        pass


class Dropdown(QWidget):
    def __init__(self, appstate, dropdown_setting: str, dropdown_options: list):
        """
        Creates a dropdown widget to be added to a layout.
        :param appstate: general app object to store state data
        :param dropdown_setting: general app object attribute to store this dropdown's current data
        :param dropdown_options: list containing options for dropdown menu
        """
        super().__init__()

        dropdown_items = dropdown_options
        self.state = appstate
        self.setting = dropdown_setting

        dropdown = QComboBox()
        dropdown.addItems(dropdown_items)

        # check for typo
        attrs = dir(self.state)
        if self.setting in attrs:
            setattr(self.state, self.setting, dropdown.currentText())
        else:
            err = f'WARNING: {self.state} has no attribute "{self.setting}".'
            print(err)
            raise AttributeError(err)

        dropdown.currentTextChanged.connect(self.udpateDropdown)
        QVBoxLayout(self).addWidget(dropdown)  # cleanest way to display the widget according to ChatGPT

    def udpateDropdown(self, s):
        setattr(self.state, self.setting, s)


# class Graph(QWidget):
#     def __init__(self):
#         super().__init__()
#
#         self.fig = Figure()
#         self.axes = self.fig.add_subplot(111)
#         self.axes.grid()
#         graph = FigureCanvasQTAgg(self.fig)
#         QVBoxLayout(self).addWidget(graph)
#
#     def plot(self, *args, **kwargs):
#         # self.axes.clear()
#         self.axes.plot(*args, **kwargs)  # pass whatever arguments given to plt.plot() basically
#         self.axes.grid(True)
#         self.axes.legend()
#         self.fig.canvas.draw()      # necessary to refresh the plot


class MainMenu:
    def __init__(self, QObj):
        self.menu_bar = QObj.menuBar()  # creates the main menu
        self.menus = {}  # storage of "Menu Items" and "Submenus"; all the things that can be clicked on to show commands
        self.actions = {}  # storage of "Actions". Actions are the commands shown within menu items and submenus

    def _verifyMenuItem(self, menu_item):
        try:
            self.menus[menu_item]
        except KeyError:
            raise ValueError(f'No menu item "{menu_item}" exists. Check spelling.')

    def add(self, *items):
        """
        Add menus to the main menu.
        :param items: Menus to add.
        :return: None
        """
        for item in items:
            self.menus[item] = self.menu_bar.addMenu(item)

    def define(self, QWindow, menu_item, action_label, function, status=None, shortcut=None):
        """
        Add an Action (command) under a certain Menu Item or Submenu.
        :param QWindow: the object the main menu belongs to. Usually self
        :param menu_item: Name of the menu for the command.
        :param action_label: Name of the command.
        :param function: Name of the function the command runs.
        :param status: Description of the command. Not sure if this does anything...
        :param shortcut: Keyboard shortcut for command, no spaces, e.g. 'ctrl+a'
        :return: None
        """
        self._verifyMenuItem(menu_item)

        self.actions[action_label] = QAction(action_label, QWindow)
        action = self.actions[action_label]
        action.triggered.connect(function)
        if status is not None:
            action.setStatusTip(status)
        if shortcut is not None:
            action.setShortcut(shortcut)
        self.menus[menu_item].addAction(action)

    def section(self, menu_item):
        """
        Adds a separator in that menu.
        :param menu_item: Menu to append with seperator.
        :return: None
        """
        self._verifyMenuItem(menu_item)
        self.menus[menu_item].addSeparator()

    def subMenu(self, menu_item, submenu):
        """
        Adds a Submenu to a Menu Item. Submenus are treated like Menu Items; so they cannot have the same name as an
        existing Menu Item.
        :param menu_item: Menu to append with submenu.
        :param submenu: Name of submenu.
        :return: None
        """
        self.menus[submenu] = self.menus[menu_item].addMenu(submenu)
