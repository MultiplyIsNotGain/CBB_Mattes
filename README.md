# CBB_Mattes

Automatically build and manage consistent DI mattes across your whole show, in Nuke. Tag each element with a name and merge as normal. Every matte is cut by whatever goes in front of it, so it still fits the final picture.

**Early version.** So far it has only been tested in Nuke Indie 17.1 on Windows, not over a network or on a render farm.

Made by Mark Gordon, [couldbebetter.art](https://couldbebetter.art).

## What's here

- `CBB_Mattes`: CBB_Matte and CBB_Merge, for every artist.
- `CBB_Mattes_Supervisor`: the window where a supervisor keeps the show's matte list. Supervisors need both folders.

## Install

1. Download `CBB_Mattes.zip` from the [latest release](https://github.com/MultiplyIsNotGain/CBB_Mattes/releases/latest) and unzip it.
2. Copy the `CBB_Mattes` folder into your `.nuke` folder. You want the one with `menu.py` directly inside it. Supervisors copy `CBB_Mattes_Supervisor` as well.
3. Open `init.py` in `.nuke`, or make a new text file with that name, and add these lines. Artists leave out the last one.

   ```python
   import nuke
   nuke.pluginAddPath('./CBB_Mattes')
   nuke.pluginAddPath('./CBB_Mattes_Supervisor')
   ```

4. Restart Nuke. The nodes are under CBB in the node toolbar.

How to start a show and use the nodes is on [the site](https://couldbebetter.art/#how-mattes-works) and in [README.txt](CBB_Mattes/README.txt).

## Licence

[MIT](LICENSE). Free to use, change and share, including on commercial work. Keep the copyright notice.
