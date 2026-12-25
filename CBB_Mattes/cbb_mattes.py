"""CBB Mattes for artists: brings older nodes in the comp up to date, and turns nodes with a problem red.

A show's node carries the full path of its own gizmo, so it always knows which show it belongs to.
There is no setting to make and no folder is searched. The supervisor makes the first ones.

Nothing runs in the background. Opening a script always loads the latest list, and adding a
CBB node updates any older ones already in the comp.

The folder names inside a show are set in cbb_mattes_config.py.
"""
import nuke

import cbb_mattes_config as config

try:
    from PySide6 import QtCore
except ImportError:
    from PySide2 import QtCore

CLASSES = {"CBB_Matte": ("matte", "source"), "CBB_Merge": (
    "operation", "sRGB", "screen_alpha", "bbox", "metainput", "rangeinput", "Achannels", "Bchannels", "output",
    "also_merge", "maskChannelMask", "inject", "invert_mask", "fringe", "mix", "mattes", "picture")}
LOOKS = ("xpos", "ypos", "disable", "hide_input", "note_font_size", "note_font_color", "postage_stamp", "bookmark")
SPARE = "CBB_swapping"


def create(name):
    """The plain nodes in the menu belong to no show, so they turn red. Artists use the ones the supervisor saved."""
    nuke.createNode(name)


# Everything below uses TCL. Nuke Indie lets Python hold only 10 nodes, and a comp has more than that.
def tcl(text):
    return nuke.tcl(text)


def listing(group):
    """[(name, class)] of the nodes in one group."""
    # Asked in one go. One question per node is slow in a big comp.
    words = (tcl("in %s {set cbb_all \"\"; foreach cbb_n [nodes] {append cbb_all [value $cbb_n.name] \\t [class $cbb_n] \\n}; set cbb_all}"
                 % group) or "").splitlines()
    return [tuple(w.split("\t")) for w in words if w]  # a show's path can have spaces in it


def kind(node_class):
    """CBB_Matte, from CBB_Matte or X:/show/gizmos/CBB_Matte.gizmo"""
    name = node_class.replace("\\", "/").rsplit("/", 1)[-1]
    return name[:-6] if name.endswith(".gizmo") else name


def show_of(node_class):
    """The folder a node's gizmo is in, or nothing for a plain node from the menu."""
    return node_class.replace("\\", "/").rpartition("/")[0]


def groups(group="root"):
    yield group
    for name, node_class in listing(group):
        if node_class == "Group":
            for inner in groups("%s.%s" % (group, name)):
                yield inner


def feeding(group, name):
    """{input number: node name}"""
    path = "%s.%s" % (group, name)
    return {i: tcl("value %s.input%d.name" % (path, i)) for i in range(int(tcl("inputs " + path)))
            if tcl("exists %s.input%d" % (path, i)) == "1"}


def swap(group, name, node_class):
    """Replace one node with the newly published version of itself."""
    old, new = "%s.%s" % (group, name), "%s.%s" % (group, SPARE)
    count = 3 if kind(node_class) == "CBB_Merge" else 1
    tcl("in %s {%s {%s} {inputs %s name %s}}" % (group, "push 0;" * count, node_class, "2+1" if count == 3 else "1", SPARE))
    try:
        for knob in CLASSES[kind(node_class)] + LOOKS:
            if tcl("exists %s.%s" % (old, knob)) == "1":  # older versions had fewer controls
                tcl("knob %s.%s [knob %s.%s]" % (new, knob, old, knob))
        for i, source in feeding(group, name).items():
            tcl("in %s {input %s %d %s}" % (group, SPARE, i, source))
        for other, _ in listing(group):
            if other not in (name, SPARE):
                for i, source in feeding(group, other).items():
                    if source == name:
                        tcl("in %s {input %s %d %s}" % (group, other, i, SPARE))
    except Exception:
        # Put things back the way they were before saying so.
        for other, _ in listing(group):
            for i, source in feeding(group, other).items():
                if source == SPARE:
                    tcl("in %s {input %s %d %s}" % (group, other, i, name))
        tcl("delete " + new)
        raise
    tcl("delete " + old)
    tcl("knob %s.name %s" % (new, name))


def version(path):
    """The list a node was built from. It sits on a node inside the gizmo, so it is never saved in the script."""
    try:
        words = str(tcl("value %s.Output1.label" % path)).split()
    except RuntimeError:  # its show folder can't be reached, so Nuke left an empty stand-in
        return 0
    return int(words[-1]) if words and words[-1].isdigit() else 0


def cbb_nodes():
    """[(group, name, class, version)]"""
    return [(group, name, c, version("%s.%s" % (group, name)))
            for group in list(groups()) for name, c in listing(group) if kind(c) in CLASSES]


def swap_all(nodes):
    """Swap these nodes. Returns how many worked, and any that failed."""
    done, failed = 0, []
    undo = nuke.Undo()
    undo.begin("CBB Mattes update")
    try:
        for group, name, node_class, _ in nodes:
            try:
                swap(group, name, node_class)
                done += 1
            except Exception as err:
                failed.append("%s: %s" % (name, err))
    finally:
        undo.end()
    return done, failed


def update(everything=False):
    """Bring nodes built from an older list up to date. With everything, swap them all."""
    nodes = cbb_nodes()
    latest = {}  # each show has its own list
    for _, _, node_class, number in nodes:
        latest[show_of(node_class)] = max(number, latest.get(show_of(node_class), 0))
    old = [n for n in nodes if everything or n[3] < latest[show_of(n[2])]]
    if not old:
        return
    done, failed = swap_all(old)
    nuke.tprint("CBB Mattes: updated %d nodes to the latest matte list." % done)
    if failed:
        nuke.message("CBB Mattes couldn't update these nodes, so they still use the old list:\n\n" + "\n".join(failed))


def refresh_button():
    """The Refresh button on both nodes. The node is replaced, so its panel is opened again."""
    node = nuke.thisNode()
    name = node.fullName() if node else None

    def go():
        update(True)
        fresh = nuke.toNode(name) if name else None
        if fresh:  # Indie runs out of nodes after 10, and then the panel just stays closed
            nuke.show(fresh)
    QtCore.QTimer.singleShot(0, go)  # a node can't be replaced while its own button is running


def node_added():
    if kind(nuke.tcl("class this")) not in CLASSES:
        return
    # The new node has just read the latest list. Wait for Nuke to finish making it, then compare.
    _script_ready[0] = True  # a new, empty script has no load to wait for
    QtCore.QTimer.singleShot(0, update)


# A node that shows a warning turns red, and gets its own colour back once it is fixed.
RED = 0xd03030ff
NORMAL = {"CBB_Matte": 0xd08ca8ff, "CBB_Merge": 0x86a0f5ff}
_own_colour = {}


def names_on(side):
    try:
        return set(str(nuke.tcl("metadata -n this.%s cbb/mattes" % side) or "").split())
    except RuntimeError:  # nothing plugged in
        return set()


def warning(node_class):
    """What is wrong with this node, or nothing. The names are read directly, because just after a change
    Nuke can still hand back the node's old text."""
    if not show_of(node_class):
        return "show"
    if kind(node_class) == "CBB_Merge":
        return " ".join(sorted(names_on("A") & names_on("B")))
    if nuke.value("this.matte", "") == "pick a matte" or "RETIRED" in nuke.value("this.label", ""):
        return "matte"
    return ""


def colour_node():
    """Runs inside one CBB node, from recolour()."""
    node_class = nuke.tcl("class this")
    now = int(nuke.numvalue("this.tile_color", 0)) & 0xffffffff
    path = nuke.tcl("full_name this")
    wrong, colour = warning(node_class), now
    if wrong and now != RED:
        _own_colour[path] = now
        colour = RED
    elif not wrong and now == RED:
        colour = _own_colour.pop(path, NORMAL[kind(node_class)])
    if colour != now:
        nuke.knob("this.tile_color", str(colour))
    if nuke.tcl("exists this.clash") == "1" and nuke.value("this.clash", "") != wrong:
        nuke.knob("this.clash", wrong)


# Nuke doesn't redraw a merge when a tag further up is fixed. So when somebody retags, rewires or
# switches off a node, the merges look at themselves once. Nothing runs while the script is idle.
CAUSES = ("matte", "mattes", "inputChange", "disable", "which")
_recheck = None  # one timer, made in install()
# Looking at nodes while Nuke is closing or loading a script can crash it, so rechecks wait for a loaded script.
_script_ready = [False]


def script_closing():
    _script_ready[0] = False
    _recheck.stop()


def script_loaded():
    _script_ready[0] = True
    ask_for_recheck()


def ask_for_recheck():
    # Asking a timer to start is safe from any thread, and many changes at once end in a single recheck.
    if _script_ready[0]:
        QtCore.QMetaObject.invokeMethod(_recheck, "start", QtCore.Qt.QueuedConnection)


def something_changed():
    if nuke.thisKnob().name() in CAUSES:
        ask_for_recheck()


def label_drawn():
    """Nuke is drawing this node. Never change a node from here: Nuke can crash. Only ask."""
    try:
        node_class = nuke.tcl("class this")
        if kind(node_class) not in CLASSES:
            return
        red = int(nuke.numvalue("this.tile_color", 0)) & 0xffffffff == RED
        if red != bool(warning(node_class)):
            ask_for_recheck()
    except Exception:
        pass  # returning None keeps Nuke's normal label


def recolour():
    if not _script_ready[0]:
        return
    undo = nuke.Undo()
    undo.disable()  # an artist's undo shouldn't step through colours
    try:
        for group in list(groups()):
            for name, node_class in listing(group):
                if kind(node_class) in CLASSES:
                    nuke.runIn("%s.%s" % (group, name), "__import__('cbb_mattes').colour_node()")
    finally:
        undo.enable()


def install():
    global _recheck
    _recheck = QtCore.QTimer()
    _recheck.setSingleShot(True)
    _recheck.setInterval(50)
    _recheck.timeout.connect(lambda: recolour())
    menu = nuke.menu("Nodes").addMenu(config.MENU)
    menu.addCommand("CBB_Matte", lambda: create("CBB_Matte"))
    menu.addCommand("CBB_Merge", lambda: create("CBB_Merge"), icon="Merge.png")
    menu.addCommand("Update mattes in this comp", lambda: update(True))
    # Nuke sees a show's node as its full path, so these listen to every node and pick out ours.
    nuke.addOnUserCreate(node_added)
    nuke.addAutolabel(label_drawn)
    nuke.addKnobChanged(something_changed)
    nuke.addOnScriptClose(script_closing)
    nuke.addOnScriptLoad(script_loaded)
