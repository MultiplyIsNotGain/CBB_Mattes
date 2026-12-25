"""The supervisor's window: a spreadsheet of mattes that publishes to every artist."""
import copy
import os
import nuke

try:
    from PySide6 import QtCore, QtWidgets
except ImportError:
    from PySide2 import QtCore, QtWidgets

import cbb_mattes_build as build
import cbb_mattes_config as config

FOLDER = os.path.dirname(os.path.abspath(__file__))
TINT = {"red": "#ff7b72", "green": "#6fd07a", "blue": "#7ab4ff", "alpha": "#e6e6e6"}
STYLE = """
QWidget#mattes { background: #242424; }
QLabel { color: #e6e6e6; font-size: 13px; }
QLabel[dim="true"] { color: #9a9a9a; }
QPushButton { color: #e6e6e6; background: #2b2b2b; border: 1px solid #4a4a4a; border-radius: 6px; padding: 5px 10px; font-size: 13px; }
QPushButton:hover { background: #363636; }
QPushButton:disabled { color: #777; }
QPushButton#publish { background: #1f8a8c; border-color: #1f8a8c; color: white; font-weight: bold; }
QPushButton#publish:disabled { background: #2b3f40; border-color: #2b3f40; color: #8fa5a5; }
QCheckBox { color: #e6e6e6; font-size: 13px; spacing: 6px; }
QLineEdit { color: #e6e6e6; background: #1c1c1c; border: 1px solid #4a4a4a; border-radius: 4px; padding: 4px 6px; font-size: 13px; }
QLineEdit:focus { border-color: #1f8a8c; }
QLineEdit[bad="true"] { border-color: #ff8a80; }
QTableWidget { background: #1f1f1f; border: 1px solid #3a3a3a; gridline-color: #333; }
QHeaderView::section { background: #2b2b2b; color: #bdbdbd; border: none; border-right: 1px solid #3a3a3a; padding: 6px; font-size: 13px; }
"""


class Cell(QtWidgets.QWidget):
    """One channel of one layer: a tick, and the matte's name when it needs one."""
    changed = QtCore.Signal()

    def __init__(self, colour, name):
        super(Cell, self).__init__()
        self.colour = colour
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(8, 3, 6, 3)
        self.tick = QtWidgets.QCheckBox()
        self.tick.setStyleSheet("QCheckBox::indicator { width: 14px; height: 14px; border: 1px solid #777; border-radius: 3px; background: #1c1c1c; }"
                                "QCheckBox::indicator:checked { background: %s; border-color: %s; }"
                                "QCheckBox::indicator:disabled { border-color: #3a3a3a; background: #242424; }" % (TINT[colour], TINT[colour]))
        self.tick.setToolTip("Use the %s channel" % colour)
        self.tick.setChecked(name is not None)
        self.name = QtWidgets.QLineEdit(name or "")
        row.addWidget(self.tick)
        row.addWidget(self.name, 1)
        self.tick.toggled.connect(self.changed)
        self.name.textEdited.connect(self.changed)


class SupervisorWindow(QtWidgets.QWidget):

    def __init__(self, parent=None):
        super(SupervisorWindow, self).__init__(parent)
        self.setObjectName("mattes")
        self.setAttribute(QtCore.Qt.WA_StyledBackground, True)
        self.setStyleSheet(STYLE)
        self.setWindowTitle("CBB Mattes supervisor")
        self.node = ""  # the supervisor node that opened this window
        self.show_dir, self.disk, self.rows = "", build.load(""), []
        main = QtWidgets.QVBoxLayout(self)
        main.setContentsMargins(18, 16, 18, 14)
        main.setSpacing(10)
        top = QtWidgets.QHBoxLayout()
        head = QtWidgets.QLabel("Matte list")
        head.setStyleSheet("font-size:17px;font-weight:bold;")
        self.revision = self.dim("")
        top.addWidget(head)
        top.addStretch(1)
        top.addWidget(self.revision)
        main.addLayout(top)

        line = QtWidgets.QHBoxLayout()
        self.where = self.dim("")
        choose = QtWidgets.QPushButton("Choose show folder")
        choose.clicked.connect(self.choose)
        line.addWidget(self.where, 1)
        line.addWidget(choose)
        main.addLayout(line)

        tools = QtWidgets.QHBoxLayout()
        self.add = QtWidgets.QPushButton("Add matte")
        self.add.clicked.connect(self.create)
        self.pack = QtWidgets.QCheckBox("Allow several mattes in one EXR layer")
        self.pack.toggled.connect(self.update_state)
        tools.addWidget(self.add)
        tools.addSpacing(12)
        tools.addWidget(self.pack)
        tools.addStretch(1)
        main.addLayout(tools)

        self.table = QtWidgets.QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["Name (EXR layer)", "Red", "Green", "Blue", "Alpha", "Artists' mattes write to", ""])
        self.table.verticalHeader().hide()
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        self.table.setFocusPolicy(QtCore.Qt.NoFocus)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(QtWidgets.QHeaderView.Fixed)
        h.setSectionResizeMode(5, QtWidgets.QHeaderView.Stretch)
        for i, w in enumerate((170, 128, 128, 128, 128, 0, 78)):
            if w:
                self.table.setColumnWidth(i, w)
        main.addWidget(self.table, 1)

        self.note = QtWidgets.QLabel("")
        self.note.setWordWrap(True)
        self.note.setMinimumHeight(36)
        main.addWidget(self.note)
        foot = QtWidgets.QHBoxLayout()
        foot.addWidget(self.dim("CBB Mattes v" + build.VERSION))
        foot.addSpacing(12)
        self.makers = []
        for name in ("CBB_Merge", "CBB_Matte"):
            button = QtWidgets.QPushButton("Create " + name)
            button.setToolTip("Make a %s that belongs to this show. Save it with your show tools for the artists." % name)
            button.clicked.connect(lambda _=False, n=name: self.make(n))
            foot.addWidget(button)
            self.makers.append(button)
        foot.addStretch(1)
        again = QtWidgets.QPushButton("Reload")
        again.setToolTip("Forget unpublished changes and read the list again")
        again.clicked.connect(self.reload)
        self.go = QtWidgets.QPushButton("Publish")
        self.go.setObjectName("publish")
        self.go.clicked.connect(lambda: self.publish())
        foot.addWidget(again)
        foot.addWidget(self.go)
        main.addLayout(foot)
        self.resize(980, 520)

    def dim(self, text):
        label = QtWidgets.QLabel(text)
        label.setProperty("dim", True)
        return label

    # the list
    def attach(self, folder):
        self.show_dir = (folder or "").replace("\\", "/").rstrip("/")
        self.load()

    def unsaved(self):
        return bool(self.show_dir) and self.data()[:2] != (self.disk["allow_packing"], self.disk["layers"])

    def may_discard(self):
        return not self.unsaved() or nuke.ask("You have changes that aren't published. Lose them?")

    def reload(self):
        if self.may_discard():
            self.load()

    def load(self):
        try:
            self.disk = build.load(self.show_dir) if self.show_dir else build.load("")
            problem = ""
        except build.ListError as err:
            self.disk, problem = {"revision": -1, "allow_packing": False, "layers": [], "retired": []}, str(err)
        self.rows = []
        self.table.setRowCount(0)
        self.pack.blockSignals(True)
        self.pack.setChecked(self.disk["allow_packing"])
        self.pack.blockSignals(False)
        for item in self.disk["layers"]:
            alone = len(item["mattes"]) == 1  # a name that only repeats the layer's follows it, so leave it blank
            self.add_row(item["layer"], {c: "" if alone and n == item["layer"] else n for c, n in item["mattes"].items()})
        self.update_state()
        if problem:
            self.say(problem, "#ff8a80")
            self.go.setEnabled(False)

    def choose(self):
        if not self.may_discard():
            return
        folder = QtWidgets.QFileDialog.getExistingDirectory(self, "Show folder", self.show_dir)
        if folder:
            self.attach(folder)
            if self.node and nuke.exists(self.node + ".show_folder"):  # so the supervisor node reopens this show
                nuke.tcl("knob %s.show_folder {%s}" % (self.node, self.show_dir))

    def make(self, name):
        """Put one of this show's nodes in the comp. It carries the path of its own gizmo, so it can be copied anywhere."""
        path = "%s/%s.gizmo" % (config.gizmo_folder(self.show_dir), name)
        if not os.path.isfile(path):
            return self.say("%s is missing. Publish again to put it back." % path, "#ff8a80")
        nuke.createNode(path, inpanel=False)
        self.say("%s added to your comp. Save it with your show tools and artists can use it as it is." % name, "#5fd068")

    def create(self):
        self.add_row("", {"red": ""})
        self.update_state()
        self.table.scrollToBottom()
        self.rows[-1]["layer"].setFocus()

    def add_row(self, layer, mattes):
        r = self.table.rowCount()
        self.table.insertRow(r)
        self.table.setRowHeight(r, 40)
        name = QtWidgets.QLineEdit(layer)
        name.setPlaceholderText("name it, like sky")
        name.textEdited.connect(self.update_state)
        holder = QtWidgets.QWidget()
        box = QtWidgets.QHBoxLayout(holder)
        box.setContentsMargins(6, 3, 6, 3)
        box.addWidget(name)
        self.table.setCellWidget(r, 0, holder)
        row = {"layer": name, "cells": [], "says": self.dim("")}
        for i, colour in enumerate(build.COLOURS):
            cell = Cell(colour, mattes.get(colour))
            cell.changed.connect(self.update_state)
            self.table.setCellWidget(r, i + 1, cell)
            row["cells"].append(cell)
        row["says"].setContentsMargins(8, 0, 4, 0)
        self.table.setCellWidget(r, 5, row["says"])
        remove = QtWidgets.QPushButton("Remove")
        remove.setStyleSheet("border: none; background: transparent; color: #9a9a9a;")
        remove.clicked.connect(lambda: self.remove(row))
        self.table.setCellWidget(r, 6, remove)
        self.rows.append(row)

    def remove(self, row):
        i = self.rows.index(row)
        self.rows.pop(i)
        self.table.removeRow(i)
        self.update_state()

    def data(self):
        layers = []
        for row in self.rows:
            ticked = [c for c in row["cells"] if c.tick.isChecked()]
            layer = row["layer"].text().strip()
            alone = len(ticked) == 1
            # One matte per layer: the layer's name is the matte's name, and there is no second name to type.
            layers.append({"layer": layer, "mattes": {
                c.colour: layer if alone and not self.pack.isChecked() else c.name.text().strip() or (layer if alone else "")
                for c in ticked}})
        return self.pack.isChecked(), layers

    def wanted(self):
        packing, layers = self.data()
        return {"revision": self.disk["revision"], "allow_packing": packing, "layers": layers, "retired": self.disk["retired"]}

    def say(self, text, colour="#9a9a9a"):
        self.note.setText(text)
        self.note.setStyleSheet("color: %s;" % colour)

    def update_state(self, *_):
        packing = self.pack.isChecked()
        for row in self.rows:
            ticked = [c for c in row["cells"] if c.tick.isChecked()]
            layer = row["layer"].text().strip()
            for c in row["cells"]:
                on = c.tick.isChecked()
                # With one matte per layer, a spare channel can still be unticked, but not added.
                c.tick.setEnabled(packing or on or not ticked)
                c.name.setVisible(on and packing)
                c.name.setPlaceholderText((layer or "same name") if len(ticked) == 1 else "matte name")
            row["says"].setText(", ".join("%s.%s" % (layer or "?", c.colour) for c in ticked))
            self.mark(row, False)
        self.where.setText("Show folder: " + (self.show_dir or "not chosen yet"))
        self.revision.setText("Published version %d" % self.disk["revision"] if self.disk["revision"] > 0 else "Not published yet")
        self.add.setEnabled(bool(self.show_dir))
        for button in self.makers:
            button.setEnabled(bool(self.show_dir) and self.disk["revision"] > 0)
        self.go.setEnabled(False)
        if not self.show_dir:
            return self.say("Choose the show folder to begin.")
        if not self.rows and not self.disk["layers"]:
            return self.say("Press Add matte to add the first one.")
        try:
            todo = build.changes(self.disk, self.wanted())[0]
        except build.ListError as err:
            if err.row is not None and err.row < len(self.rows):
                self.mark(self.rows[err.row], True)
            return self.say(str(err), "#f0a030")
        if not self.unsaved():
            return self.say("Everything here is published.")
        self.go.setEnabled(True)
        self.say("Not published yet.  " + "   ".join(todo or ["Settings changed"]), "#7fd6d8")

    def mark(self, row, bad):
        edit = row["layer"]
        if bool(edit.property("bad")) != bad:
            edit.setProperty("bad", bad)
            edit.style().unpolish(edit)
            edit.style().polish(edit)

    def publish(self, ask=True):
        want = copy.deepcopy(self.wanted())
        try:
            todo = build.changes(self.disk, want)[0]
            if ask and not nuke.ask("Publish to everyone on this show?\n\n%s\n\nOpen comps pick it up when they are reopened, or when an artist adds a CBB node."
                                    % "\n".join(todo or ["Settings changed"])):
                return False
            build.publish(self.show_dir, want)
        except (build.ListError, OSError) as err:
            self.say(str(err), "#ff8a80")
            return False
        self.load()
        self.say("Published version %d. Open comps pick it up when reopened, or when a CBB node is added." % self.disk["revision"], "#5fd068")
        try:  # this comp can catch up straight away
            import cbb_mattes
            cbb_mattes.update(True)
        except ImportError:
            pass
        return True

    def closeEvent(self, event):
        if self.may_discard():
            event.accept()
        else:
            event.ignore()


_window = None


def show(folder="", node=""):
    global _window
    if _window is None:
        parent = next((w for w in QtWidgets.QApplication.topLevelWidgets()
                       if w.metaObject().className() == "Foundry::UI::DockMainWindow"), None)
        _window = SupervisorWindow(parent)
        _window.setWindowFlags(QtCore.Qt.Window)
    if not _window.isVisible() or (folder and folder.replace("\\", "/").rstrip("/") != _window.show_dir and _window.may_discard()):
        _window.attach(folder)
    _window.node = node
    _window.show()
    _window.raise_()
    return _window


def create():
    """Paste the supervisor node and open its window."""
    node = nuke.nodePaste(os.path.join(FOLDER, "CBB_MatteSupervisor.nk").replace("\\", "/"))
    show(node=node.fullName())


def install():
    menu = nuke.menu("Nodes").addMenu(config.MENU, icon="CBB.png")
    menu.addCommand("CBB_MatteSupervisor", create, icon="CBB_MatteSupervisor.png")
