"""What every script the blender kit runs inside Blender shares: its arguments and its result file.

    blender -b [FILE.blend] --factory-startup --python-exit-code 1 -P py/SCRIPT.py -- ARGS.json

ARGS.json holds the script's arguments; `result` in it names the JSON file the script writes what it found to.
"""
import json
import os
import sys


def args():
    """The JSON file named after `--` on Blender's command line, as a dict."""
    with open(sys.argv[sys.argv.index("--") + 1]) as f:
        return json.load(f)


def done(a, result):
    """Write what the script found where the kit reads it."""
    path = a.get("result")
    if path:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w") as f:
            json.dump(result, f, indent=1, default=str)


def fail(a, why, **more):
    """Stop with a reason the kit passes on."""
    done(a, {"ok": False, "error": why, **more})
    print("FAILED", why, flush=True)
    sys.exit(1)


def where(v):
    return [round(float(x), 3) for x in v]


def collections_of(obj):
    return [c.name for c in obj.users_collection]
