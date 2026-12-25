"""CBB Mattes: turns the supervisor's list into the two gizmos artists use. Plain Python, no Nuke needed.

The list is JSON:
  {"revision": 3, "allow_packing": true,
   "layers": [{"layer": "sky", "mattes": {"red": "sky"}},
              {"layer": "street", "mattes": {"red": "cars", "green": "windows"}}],
   "retired": ["balloons"]}
Each entry in "layers" is one EXR layer. "mattes" says which matte goes in which channel.
"""
import json
import os
import re

import cbb_mattes_config as config  # lives in the artists' CBB_Mattes folder

VERSION = "0.11.2"
COLOURS = ("red", "green", "blue", "alpha")
WORD = r"[A-Za-z][A-Za-z0-9_]*"
RESERVED = {"rgb", "rgba", "alpha", "depth", "motion", "forward", "backward", "mask", "deep", "all", "none",
            "disparity", "disparityl", "disparityr", "cutout", "sample", "depth_extra", "other", "red", "green", "blue"}


class ListError(Exception):
    """Something in the list needs fixing. row is the line it is on, or None."""
    def __init__(self, text, row=None):
        super().__init__(text)
        self.row = row


def list_path(show):
    return config.list_file(show)


def load(show):
    try:
        with open(list_path(show), encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        data = {}
    except ValueError as err:
        raise ListError("%s can't be read: %s" % (list_path(show), err))
    return {"revision": int(data.get("revision", 0)), "allow_packing": bool(data.get("allow_packing", False)),
            "layers": list(data.get("layers", [])), "retired": list(data.get("retired", []))}


def places(data):
    """Return [(matte, layer, channel)] in menu order, or raise ListError."""
    out, names, layers = [], {}, set()
    for row, item in enumerate(data["layers"]):
        layer, mattes = item["layer"].strip(), item["mattes"]
        if not layer:
            raise ListError("This line needs a name", row)
        if not re.fullmatch(WORD, layer):
            raise ListError("'%s' can't be a layer name. Start with a letter, then letters, numbers and _ only" % layer, row)
        if layer.lower() in RESERVED:
            raise ListError("Nuke already uses the name '%s'" % layer, row)
        if layer.lower() in layers:
            raise ListError("There are two layers called '%s'" % layer, row)
        layers.add(layer.lower())
        ticked = [c for c in COLOURS if c in mattes]
        if not ticked:
            raise ListError("'%s' has no channel ticked" % layer, row)
        if len(ticked) > 1 and not data["allow_packing"]:
            raise ListError("'%s' has several mattes, but this show allows one per layer" % layer, row)
        for channel in ticked:
            name = mattes[channel].strip() or (layer if len(ticked) == 1 else "")
            if not name:
                raise ListError("Name the matte in %s %s" % (layer, channel), row)
            if not re.fullmatch(WORD, name):
                raise ListError("'%s' can't be a matte name. Start with a letter, then letters, numbers and _ only" % name, row)
            if name.lower() in names:
                raise ListError("Two mattes are called '%s'" % name, row)
            names[name.lower()] = name
            out.append((name, layer, channel))
    if not out:
        raise ListError("Add a matte first")
    return out


def changes(old, new):
    """Plain sentences saying what publishing would change, and the retired names to keep."""
    before = {n: "%s.%s" % (l, c) for n, l, c in (places(old) if old["layers"] else [])}
    after = {n: "%s.%s" % (l, c) for n, l, c in places(new)}
    text = ["New: %s (%s)" % (n, p) for n, p in after.items() if n not in before]
    text += ["Moved: %s, from %s to %s" % (n, before[n], p) for n, p in after.items() if n in before and before[n] != p]
    text += ["Retired: %s" % n for n in before if n not in after]
    retired = [n for n in dict.fromkeys(list(old["retired"]) + list(before)) if n not in after]
    return text, retired


def write(path, text):
    """Write beside the file, then swap it in, so nobody ever reads half a file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(path + ".tmp", path)


def publish(show, data):
    """Save the list and both gizmos. The list is written last, so it never names a gizmo that isn't there."""
    on_disk = load(show)
    if on_disk["revision"] != data["revision"]:
        raise ListError("Someone else has published since you opened this list. Press Reload, then make your change again.")
    entries = places(data)
    retired = changes(on_disk, data)[1]
    new = {"revision": data["revision"] + 1, "allow_packing": data["allow_packing"], "layers": [], "retired": retired}
    for item in data["layers"]:  # write every matte's name out in full
        layer = item["layer"].strip()
        new["layers"].append({"layer": layer, "mattes": {c: item["mattes"][c].strip() or layer for c in COLOURS if c in item["mattes"]}})
    layers = {}
    for index, (_, layer, channel) in enumerate(entries, 1):
        layers.setdefault(layer, []).append((index, channel))
    # Retired names stay in the menu, because Nuke can't open a script that uses a missing one.
    menu = entries + [(n, None, None) for n in retired]
    write(config.gizmo_folder(show) + "/CBB_Matte.gizmo", matte_gizmo(menu, layers, new["revision"]))
    write(config.gizmo_folder(show) + "/CBB_Merge.gizmo", merge_gizmo(menu, layers, new["revision"]))
    write(list_path(show), json.dumps(new, indent=2) + "\n")
    return new


def plain_nodes(folder):
    """The nodes that ship in the menu. They belong to no show, and say so."""
    write(folder + "/CBB_Matte.gizmo", matte_gizmo([], {}, 0))
    write(folder + "/CBB_Merge.gizmo", merge_gizmo([], {}, 0))


NO_SHOW = " label \"NO SHOW SET\\nuse your show's version\""


def node(cls, name, x, y, *knobs):
    return "\n".join([" %s {" % cls] + ["  " + k for k in knobs]
                     + ["  name " + name, "  xpos %d" % x, "  ypos %d" % y, " }"])


def layer_lines(layers):
    return ["add_layer {%s %s}" % (l, " ".join("%s.%s" % (l, c) for _, c in ch))
            for l, ch in layers.items()]


# The button works through the artist tools. Without them (on a farm, say) the node still renders.
REFRESH = (r' addUserKnob {22 refresh l Refresh t "Update every CBB node in this comp to the latest matte list" +STARTLINE '
           r'T "try:\n    import cbb_mattes\nexcept ImportError:\n    nuke.message(\'CBB Mattes is not installed here.\')\nelse:\n    cbb_mattes.refresh_button()"}')


def matte_gizmo(entries, layers, revision):
    menu = '"pick a matte" ' + " ".join(n for n, _, _ in entries)
    names = " ".join(n for n, _, _ in entries)
    places = " ".join("%s.%s" % (l, c) if l else "RETIRED" for _, l, c in entries)
    where = r"\[lindex {%s} \[lsearch -exact {%s} \[value matte]]]" % (places, names)
    out = ["Gizmo {",
           ' help "Tags an element with a matte name. Put it right before CBB_Merge, after any roto or grade that changes the alpha."',
           # Nuke doesn't work out code in a panel's text, only in a label, so live messages go on the node.
           NO_SHOW if not revision else r' label "\[expr {\[value matte] eq \"pick a matte\" ? \"PICK A MATTE\" : \"\[value matte] -> %s\"}]"' % where,
           " tile_color 0xd08ca8ff",
           " addUserKnob {20 CBB_Matte}",
           " addUserKnob {4 matte l Matte M {%s}}" % menu,
           ' addUserKnob {4 source l "Made from" t "Full frame is for a background plate with no useful alpha" M {alpha "full frame"}}',
           REFRESH,
           ' addUserKnob {26 info l "" -STARTLINE T "CBB_Matte v%s, list %s"}' % (VERSION, revision),
           "}",
           node("Input", "Element", 0, 0, "inputs 0")]
    out += layer_lines(layers)
    # Forget any earlier tag, then write only the picked matte. The other branches are never used, so their
    # channels never reach the stream. Branch 0 is for nothing picked, and for retired names.
    y, names = 60, list(layers)
    for i in range(0, len(names), 4):  # Remove takes four layers at a time, and ignores any that aren't there
        out.append(node("Remove", "Forget%d" % (i // 4 + 1), 0, y,
                        *["channels%s %s" % (j + 1 if j else "", l) for j, l in enumerate(names[i:i + 4])]))
        y += 40
    out.append("set E [stack 0]")
    y += 20
    live = [(layer, c) for _, layer, c in entries if layer]
    for i, (layer, channel) in reversed(list(enumerate(live, 1))):
        # Expression skips a layer's alpha unless it is alone, with the others named and switched off.
        off = "".join("-%s.%s " % (layer, c) for _, c in layers[layer] if c != "alpha") if channel == "alpha" else ""
        place = "%s.%s" % (layer, channel)
        out += ["push $E", node("Expression", "Write_%s_%s" % (layer, channel), 110 * i, y,
                                "channel0 " + ("{%s%s}" % (off, place) if off else place), 'expr0 "parent.source ? 1 : clamp(a)"')]
    y += 60
    out += ["push $E", node("Switch", "Picked", 0, y, "inputs %d" % (len(live) + 1),
                            'which {{"parent.matte<=%d ? parent.matte : 0"}}' % len(live))]
    y += 60
    # One key holds the names, so setting it also forgets any older tag.
    out.append(node("ModifyMetaData", "RememberName", 0, y,
                    r'metadata {{set cbb/mattes "\[expr {\[value parent.matte] eq \"pick a matte\" ? \"\" : \[value parent.matte]}]"}}'))
    out += [node("Output", "Output1", 0, y + 60, "label \"list %d\"" % revision), "end_group", ""]
    return "\n".join(out)


# Names that arrive on both A and B, worked out live from the names each side carries.
# Reading metadata fails while an input is empty, so each side is read inside a catch.
REPEATED = (r"\[set d {}; set a {}; set b {}; catch {set a \[metadata -n this.A cbb/mattes]}; catch {set b \[metadata -n this.B cbb/mattes]}; "
            r"foreach n \$a {if {\[lsearch -exact \$b \$n] >= 0} {lappend d \$n}}; "
            r"expr {\[llength \$d] ? \"ALREADY HAVE: \$d\" : %s}]")
# Like a Merge, the node says nothing extra unless something is out of the ordinary.
UNUSUAL = (r"!\[value picture] ? \"mattes only\" : \[value mattes] ne \"auto\" ? \"mattes: \[value mattes]\" : \"\"")
# These place A and B by their alphas, so running the same operation on the mattes gives the right answer.
# Every other operation (over, plus, screen, hypot, multiply...) cuts like an over: the mattes behind lose as
# much as the element's strength, which is its alpha x mix x mask. A grade on the sky then eases off under a ghost.
PLACING = "under atop in out mask stencil xor copy conjoint-over disjoint-over"
MATTE_MODE = (r'which {{"parent.mattes ? parent.mattes-1 : (\[lsearch -exact {%s} \[value parent.PictureMerge.operation]] >= 0 ? 3 : 0)"}}'
              % PLACING)


def like_merge():
    """Nuke's own Merge controls, in Nuke's order. Same names too, so Nuke labels the node the same way."""
    def link(name, label=None, new_line=True):
        return " addUserKnob {41 %s%s%s T PictureMerge.%s}" % (
            name, ' l "%s"' % label if label is not None else "", "" if new_line else " -STARTLINE", name)
    return [link("operation"), link("sRGB", "Video colorspace", False), link("screen_alpha", "alpha masking", False),
            link("bbox", "set bbox to"), link("metainput", "metadata from", False), link("rangeinput", "range from", False),
            ' addUserKnob {26 line1 l ""}',
            link("Achannels", "A channels"), link("Bchannels", "B channels"), link("output"), link("also_merge", "also merge"),
            ' addUserKnob {26 line2 l ""}',
            link("maskChannelMask", "mask"), link("inject", None, False), link("invert_mask", "invert", False),
            link("fringe", None, False), link("mix")]


def merge_gizmo(entries, layers, revision):
    out = ["Gizmo {",
           " inputs 2",
           ' help "A Merge that keeps the mattes right: A cuts itself out of every matte in B, tagged or not."',
           NO_SHOW if not revision else ' label "%s"' % (REPEATED % UNUSUAL),
           " tile_color 0x86a0f5ff",
           " addUserKnob {20 CBB_Merge l Merge}"] + like_merge() + [
           ' addUserKnob {26 line3 l ""}',
           ' addUserKnob {4 mattes l mattes t "Auto: A cuts the mattes in B by its alpha, mix and mask, whatever the operation. Add only: no cutting, for glows and flares. Leave alone: the mattes in B pass straight through." M {auto "hold out" "add only" "leave alone"}}',
           ' addUserKnob {6 picture l "merge the picture" t "Turn off to add a loose roto matte without touching the image" -STARTLINE}',
           " picture true",
           ' addUserKnob {1 clash l "" +INVISIBLE}',  # names used twice; changing it makes Nuke redraw the node's words
           REFRESH,
           ' addUserKnob {26 info l "" -STARTLINE T "CBB_Merge v%s, list %s"}' % (VERSION, revision),
           "}"]
    out += layer_lines(layers)

    out += [node("Input", "mask", 900, 0, "inputs 0", "number 2"), "set K [stack 0]",
            node("Input", "A", 300, 0, "inputs 0", "number 1"), "set A0 [stack 0]",
            node("Input", "B", 0, 0, "inputs 0"), "set B0 [stack 0]"]
    # Nuke gets a holdout wrong when a channel is on one side only. So each side is given black copies of just
    # the channels the other side has. Nothing that wasn't already on A or B is ever added.
    for side, other, x in (("A", "B", 300), ("B", "A", 500)):
        out += ["push $%s0" % other, node("Multiply", "Black%s" % other, x + 100, 60, "channels all", "value 0"), "set Z [stack 0]",
                "push $%s0" % side, "push $Z",
                node("Copy", "Fill%s" % side, x, 120, "inputs 2", "from0 none", "to0 none", "channels all", 'bbox "A side"'),
                "set %s [stack 0]" % side]
    # The picture merge owns the controls. The matte merges follow its mask, mix and bbox.
    follow = ["inputs 2+1", "maskChannelMask {{{parent.PictureMerge.maskChannelMask}}}"] + [
        "%s {{parent.PictureMerge.%s}}" % (k, k) for k in ("invert_mask", "fringe", "mix", "bbox")]
    # Matte branch: 0 hold out, 1 add only, 2 leave alone, 3 same operation as the picture.
    out += ["push $K", "push $A", "push $B", node("Merge2", "SameAsPicture", 600, 200, "operation {{parent.PictureMerge.operation}}", "also_merge all", *follow),
            "push $B0",
            "push $K", "push $A", "push $B", node("Merge2", "AddOnly", 450, 200, "operation max", "also_merge all", *follow),
            "push $K", "push $A", "push $B", node("Merge2", "HoldOut", 300, 200, "operation over", "also_merge all", *follow),
            node("Switch", "MatteMode", 300, 260, "inputs 4", MATTE_MODE),
            "set M [stack 0]"]
    # Picture branch.
    out += ["push $K", "push $A0", "push $B0", node("Merge2", "PictureMerge", 0, 200, "inputs 2+1"),
            "push $B0", node("Switch", "PictureOn", 0, 260, "inputs 2", "which {{parent.picture}}")]
    y = 320
    for layer in layers:
        # One Copy per layer: Copy only reads its first layer. A layer that isn't in the stream is not created.
        out += ["set P [stack 0]", "push $M", "push $P",  # the source goes on input 1 and the picture on input 0
                node("Copy", "Matte_%s" % layer, 0, y, "inputs 2", "from0 none", "to0 none", "channels " + layer)]
        y += 40
    out.append(node("ModifyMetaData", "RememberNames", 0, y,
                    r'metadata {{set cbb/mattes "\[set a {}; set b {}; catch {set b \[metadata -n parent.B cbb/mattes]}; if {\[value parent.mattes] ne \"leave alone\"} {catch {set a \[metadata -n parent.A cbb/mattes]}}; lsort -unique \[concat \$b \$a]]"}}'))
    out += [node("Output", "Output1", 0, y + 60, "label \"list %d\"" % revision), "end_group", ""]
    return "\n".join(out)
