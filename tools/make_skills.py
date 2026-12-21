"""Writes the kit's skills/blender-*.md from the skills in vendor/, each with a note on where its references, scripts and live tools are here.

    python3 tools/make_skills.py

The host lists every skills/*.md with its first line as the purpose, so each file starts with the skill's own description.
The vendored folders stay as their authors wrote them; run this again after copying a newer commit over one.
"""
import os
import re

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(KIT, "skills")

PLUGIN_NOTE = """In this kit: read the references this skill names with `blender.doc("{name}/references/<file>")`. Search Blender's own Python API
reference and manual with `blender.docs("<words>")`, and get the exact properties, operator arguments and node sockets of the Blender
installed here with `blender.api([...])`: confirm every name there before writing code. The MCP tools listed below are
`blender.live("<tool>", {{...}})` when a Blender with the MCP add-on is open (read `skills.read("live-setup")` when it is not); without one,
run the same code headless on a file with `blender.run({{file, code}})`, and build models with `blender.save` from a build script
(`skills.read("build-scripts")`).
"""

ANYTHING_NOTE = """In this kit: this skill's scripts are in `vendor/blender-anything/skills/blender-anything/scripts/` under the kit's folder
(`(await blender.status()).anything` gives the full path) and its references are `blender.doc("blender-anything/references/<file>")`.
The kit's own Python, `(await blender.status()).python`, already has numpy, scipy and Pillow, so skip "Set up Python" and run
`<python> <scripts>/frames.py ...` where the skill writes `.venv/bin/python scripts/frames.py ...`. Build and render headless through
the kit where you can (`blender.save`, `blender.render`, `blender.run`); compare a render with a frame with `blender.compare`.
"""


def front(text):
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    meta = dict(re.findall(r"^(\w+):\s*(.*)$", m.group(1), re.M)) if m else {}
    return meta, text[m.end():] if m else text


def write(name, folder, note):
    text = open(os.path.join(folder, "SKILL.md")).read()
    meta, body = front(text)
    body = body.replace("Setup: see [docs/blender-mcp-setup.md](../../docs/blender-mcp-setup.md).", 'Setup: `skills.read("live-setup")`.')
    purpose = meta.get("description", name).strip()
    with open(os.path.join(OUT, name + ".md"), "w") as f:
        f.write(f"{purpose}\n\n> From {folder.split('vendor/')[1]} (MIT; see vendor/README.md).\n\n{note.format(name=name)}\n{body.lstrip()}")
    return name


def main():
    made = []
    plugin = os.path.join(KIT, "vendor", "blender-claude-plugin", "skills")
    for name in sorted(os.listdir(plugin)):
        made.append(write(name, os.path.join(plugin, name), PLUGIN_NOTE))
    made.append(write("blender-anything", os.path.join(KIT, "vendor", "blender-anything", "skills", "blender-anything"), ANYTHING_NOTE))
    print("wrote", ", ".join(made))


main()
