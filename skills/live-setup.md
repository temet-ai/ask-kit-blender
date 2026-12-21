Set up the official Blender MCP server and its add-on, so the kit can work in an open Blender and search Blender's API reference and manual.

# The Blender MCP server

The official server is Blender Lab's (https://www.blender.org/lab/mcp-server/, source https://projects.blender.org/lab/blender_mcp).
Two pieces: an add-on inside Blender 5.1 or newer that listens on `localhost:9876`, and the `blender-mcp` program that talks to it.
The kit runs `blender-mcp` itself when a live call needs it; nothing has to be added to the agent's MCP settings. The server runs the
code it is given in that Blender with no sandbox.

## The program

```sh
uv tool install "git+https://projects.blender.org/lab/blender_mcp"     # or: pip install --user "git+https://projects.blender.org/lab/blender_mcp"
blender-mcp --help
```

It also brings Blender's Python API reference and user manual, which `blender.docs` searches. Restart the agent afterwards so the kit
finds `blender-mcp` (`blender.status()` shows `mcp` and `docs`).

## The add-on

In Blender: Edit > Preferences > Get Extensions > Install from Disk, with
https://projects.blender.org/lab/blender_mcp/releases/download/v1.0.0/mcp-1.0.0.zip (or drag the release link into Blender to add the
Blender Lab repository and get updates). Then in Preferences > System, turn on Allow Online Access, and in Add-ons > MCP check that the
server runs (host `localhost`, port `9876`, start automatically). `blender.open()` shows `addon.listening: true` once it does.

A Blender run in the background can serve the add-on too:

```sh
BLENDER_USER_CONFIG=/tmp/blender-test blender --background scene.blend --online-mode --command blender_mcp -- --host localhost --port 9876
```

A test Blender like this gets its own `BLENDER_USER_CONFIG` folder, so its file never lands in the person's recent files: one test copy
went to the top of a person's recent files, and they worked in it instead of the real model. Only one Blender can listen on 9876.

## Rules for live work

- One agent works in an open Blender at a time: two at once crossed each other's changes. The kit refuses a second.
- Never save the person's open file unasked: a window they closed without saving stays unsaved.
- Every change that should last goes into the build script, and the model is rebuilt with `blender.save`.
- Each `execute_blender_code` call runs in a fresh namespace: call a function directly.

## When it does not work

- "Online access must be enabled": Preferences > System > Network > Allow Online Access.
- Nothing on port 9876: the add-on is not enabled or not running, or another program holds the port.
- Window screenshots failed often on one machine: `render_viewport_to_path` to a file, then look at the file.
