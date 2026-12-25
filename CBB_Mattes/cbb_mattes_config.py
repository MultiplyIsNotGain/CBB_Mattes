"""Where CBB Mattes keeps things inside a show folder. The supervisor picks the show folder in the window.

Both the artist tools and the supervisor window read it, so they always agree.
Use forward slashes in paths.
"""
# The menu the nodes appear under in Nuke's node toolbar.
MENU = "CBB"


def list_file(show):
    """The supervisor's list. Artists only need to read it."""
    return show + "/supervisor/cbb_mattes.json"


def gizmo_folder(show):
    """Where the published gizmos go. Every node made for the show points here, so don't change it mid-show."""
    return show + "/gizmos"
