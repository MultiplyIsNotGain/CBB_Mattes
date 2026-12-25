CBB Mattes v0.11.1
Automatically build and manage consistent DI mattes across your whole show.

CBB_Mattes             give this to everyone
CBB_Mattes_Supervisor  give this to supervisors only, as well as CBB_Mattes

SETUP
1. Put CBB_Mattes on every artist's Nuke plugin path.
2. Supervisors add CBB_Mattes_Supervisor to their plugin path too.

STARTING A SHOW
1. Add CBB_MatteSupervisor from the CBB menu. Its window opens.
2. Choose the show folder, add the mattes, and press Publish.
3. Press Create CBB_Merge and Create CBB_Matte.
4. Save those two nodes with your show tools. Artists use those.

Each node carries the full path of its show's gizmo. It can be copied anywhere and still knows its show.
No folder is searched and there is no environment variable to set.
The plain nodes in the CBB menu belong to no show, so they turn red and say NO SHOW SET.

Don't move or rename the show folder during a show: scripts point at it by its full path.
Everyone, the render farm included, has to see the folder at that same path.
Artists need to read the show folder. Only supervisors need to write to it.

USING IT
1. Put a CBB_Matte on each element, after anything that changes its alpha, and pick its name.
   For a background plate with no useful alpha, set "Made from" to "full frame".
2. Merge with CBB_Merge instead of a regular Merge. A regular Merge doesn't cut the mattes behind it.
3. A glow or flare that shouldn't cut anything: set mattes to "add only".
4. Set your Write to all channels and render an EXR.

A red node needs attention, and the words on it say why.
A blur, defocus or warp after the merges needs its channels set to all, or the mattes won't match.

Free under the MIT licence. Made by Mark Gordon, couldbebetter.art
