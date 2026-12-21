"""Holds every wall face of a model against the lines of its drawing (a PDF), at the heights the plan is cut at.

    .venv/bin/python tools/plan_check.py ARGS.json

ARGS.json, or a TOML or JSON file named by its `config` (a blender.toml's [plan] table, or the same keys at the top), whose paths
count from its own folder:

    file      the model (.blend)
    blender   the Blender program
    walls     collections whose faces are walls, default ["Walls"]
    wall_pen  optional: walls are drawn with a pen at least this wide (PDF points), so a wall left out of the model is found too
    check     a list, one per floor or sheet:
                name     what it is called in the report
                heights  metres to cut the model at, such as [1.5]
                area     [x0, x1, y0, y1] in metres: only faces inside are judged
                pdf      the drawing; page counts from 1
                clip     [x0, y0, x1, y1] in PDF points: the panel on the page, default the whole page
                scale    the sheet's scale, 50 for 1:50
                corner   [x, y]: where the clip's top left corner lies in the model, in metres
    room      optional list: {name, boxes: [[x0, x1, y0, y1]], z: [z0, z1]}: a wall found inside a room is named
    out_dir   where the pictures go; result: the JSON file the findings go to

For each check it prints every wall face with no plan line within 10 mm, and how far off it is; every wall the plan draws that the model has not
(with wall_pen); and every wall that stands in a room. A picture of each cut goes to out_dir: the plan grey, faces green where they agree and red
where they do not. Ends with an error when anything is off.
"""
import json
import math
import os
import subprocess
import sys
import tempfile
import tomllib

import pymupdf
from PIL import Image, ImageDraw

TOL, FAR, SHORT = .010, .150, .20                                     # metres: good enough, too far to be the same wall, too short to judge
PT = 25.4 / 72                                                        # a PDF point in mm of paper
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(path):
    a = json.load(open(path))
    if a.get("config"):
        cfg = a["config"]
        with open(cfg, "rb") as f:
            base = tomllib.load(f) if cfg.endswith(".toml") else json.load(f)
        if isinstance(base.get("plan"), dict):                        # a project file (blender.toml): the plan check is its [plan]
            base = {**base["plan"], "file": base.get("file")}
        folder = os.path.dirname(os.path.abspath(cfg))
        at = lambda p: p if not p or os.path.isabs(p) else os.path.normpath(os.path.join(folder, os.path.expanduser(p)))
        if base.get("file"):
            base["file"] = at(base["file"])
        for c in base.get("check", []):
            c["pdf"] = at(c.get("pdf"))
        base.update({k: v for k, v in a.items() if v not in (None, "", []) and k != "config"})
        a = base
    return a


def segments(page, area):
    """Every straight piece of line drawn in the area: (a, b, pen width), in PDF points."""
    for g in page.get_drawings():
        r = g["rect"]
        if r.x1 < area.x0 or r.x0 > area.x1 or r.y1 < area.y0 or r.y0 > area.y1:
            continue                                                  # a straight line's box has no width, so Rect.intersects would drop it
        for it in g["items"]:
            if it[0] == "l":
                pts = [(it[1], it[2])]
            elif it[0] == "re":
                q = it[1]
                pts = [(q.tl, q.tr), (q.tr, q.br), (q.br, q.bl), (q.bl, q.tl)]
            elif it[0] == "qu":
                q = it[1]
                pts = [(q.ul, q.ur), (q.ur, q.lr), (q.lr, q.ll), (q.ll, q.ul)]
            else:
                pts = []
            for p, q in pts:
                yield p, q, g.get("width") or 0


def plan_lines(check):
    """The plan's lines in the model's metres, with their pen widths."""
    doc = pymupdf.open(check["pdf"])
    page = doc[int(check.get("page", 1)) - 1]
    area = pymupdf.Rect(*check["clip"]) if check.get("clip") else page.rect
    k, (cx, cy) = PT * float(check["scale"]) / 1000, check["corner"]
    return [(cx + (p.x - area.x0) * k, cy - (p.y - area.y0) * k, cx + (q.x - area.x0) * k, cy - (q.y - area.y0) * k, w) for p, q, w in segments(page, area)]


def main():
    a = load(sys.argv[1])
    for need in ("file", "check"):
        if not a.get(need):
            sys.exit(f"plan check needs `{need}`")
    for c in a["check"]:
        for need in ("name", "heights", "area", "pdf", "scale", "corner"):
            if c.get(need) in (None, ""):
                sys.exit(f"check {c.get('name', '?')} needs `{need}`")
        if not os.path.exists(c["pdf"]):
            sys.exit(f"no drawing at {c['pdf']}")
    out_dir = a.get("out_dir") or os.path.join(tempfile.gettempdir(), "plan-check")
    os.makedirs(out_dir, exist_ok=True)
    work = tempfile.mkdtemp()
    cut_args = {"walls": a.get("walls") or ["Walls"], "checks": [{"name": c["name"], "heights": c["heights"]} for c in a["check"]],
                "rooms": a.get("room", []), "result": os.path.join(work, "cuts.json")}
    json.dump(cut_args, open(os.path.join(work, "args.json"), "w"))
    run = subprocess.run([a.get("blender") or "blender", "-b", a["file"], "--factory-startup", "--python-exit-code", "1",
                          "-P", os.path.join(HERE, "py", "plan_cut.py"), "--", os.path.join(work, "args.json")], capture_output=True, text=True)
    found = json.load(open(cut_args["result"])) if os.path.exists(cut_args["result"]) else None
    if run.returncode or not found or not found.get("ok"):
        sys.exit((found or {}).get("error") or (run.stdout[-2000:] + run.stderr[-2000:]))
    wrong, report = 0, {"checks": [], "rooms": found["rooms"], "pictures": []}
    for check in a["check"]:
        rows, lines = found["cuts"][check["name"]], plan_lines(check)
        x0, x1, y0, y1 = check["area"]
        inside = lambda s: x0 <= min(s[0], s[2]) and max(s[0], s[2]) <= x1 and y0 <= min(s[1], s[3]) and max(s[1], s[3]) <= y1
        solid = {}
        for name, z, *seg in rows:
            solid.setdefault((name, z), []).append(seg)

        def within(x, y, k):
            return sum((p[1] > y) != (p[3] > y) and x < p[0] + (y - p[1]) / (p[3] - p[1]) * (p[2] - p[0]) for p in solid[k]) % 2 == 1

        def joint(name, z, s):
            """Both sides of this bit of face are inside a wall: two walls meet here, and nobody sees it."""
            long = math.hypot(s[2] - s[0], s[3] - s[1])
            nx, ny, mx, my = (s[3] - s[1]) / long * .006, -(s[2] - s[0]) / long * .006, (s[0] + s[2]) / 2, (s[1] + s[3]) / 2
            return all(any(within(mx + d * nx, my + d * ny, k) for k in solid if k[1] == z) for d in (1, -1))
        scale = 1800 / max(x1 - x0, y1 - y0)
        img = Image.new("RGB", (int((x1 - x0) * scale), int((y1 - y0) * scale)), "white")
        pen = ImageDraw.Draw(img)
        pt = lambda x, y: ((x - x0) * scale, (y1 - y) * scale)
        for l in lines:
            pen.line([pt(*l[:2]), pt(*l[2:4])], fill=(190, 190, 190), width=1)
        flat = [[(l[w], *sorted((l[1 - w], l[3 - w])), l[4]) for l in lines if abs(l[w] - l[w + 2]) < .003] for w in (0, 1)]   # 0: up the sheet, 1: across
        faces, off = {}, []
        for name, z, *s in rows:                                      # a wall's face is in pieces between its holes: put together what lies in one line
            if inside(s) and not joint(name, z, s):
                way = 0 if abs(s[0] - s[2]) < .003 else 1 if abs(s[1] - s[3]) < .003 else None
                if way is not None:
                    faces.setdefault((name, way, round(s[way], 3)), []).append(sorted((s[1 - way], s[3 - way])))
        good = total = 0
        mine = [[], []]
        for (name, way, c), spans in sorted(faces.items()):
            joined = []
            for lo, hi in sorted(spans):
                if joined and lo <= joined[-1][1] + .002:
                    joined[-1][1] = max(joined[-1][1], hi)
                else:
                    joined.append([lo, hi])
            for lo, hi in joined:
                mine[way].append((c, lo, hi))
                if hi - lo < SHORT:
                    continue
                total += 1
                near = [l[0] - c for l in flat[way] if min(l[2], hi) - max(l[1], lo) > min(.12, .3 * (hi - lo))]
                d = min(near, key=abs) if near else 9
                ok = abs(d) <= TOL
                good += ok
                if not ok:
                    off.append({"wall": name, "axis": "x" if way == 0 else "y", "at": round(c, 3), "from": round(lo, 2), "to": round(hi, 2),
                                "plan_mm": round(d * 1000) if abs(d) < FAR else None})
                p, q = ((c, lo), (c, hi)) if way == 0 else ((lo, c), (hi, c))
                pen.line([pt(*p), pt(*q)], fill=(40, 160, 60) if ok else (230, 40, 40), width=3)
        print(f"== {check['name']}: {good} of {total} wall faces within {TOL * 1000:.0f} mm of a plan line")
        for o in off:
            print(f"   OFF     {o['wall']}: face at {o['axis']} {o['at']:.3f}, from {o['from']:.2f} to {o['to']:.2f}: "
                  + (f"the plan is {o['plan_mm']:+d} mm from it" if o["plan_mm"] is not None else "the plan draws nothing there"))
        lost = []
        if a.get("wall_pen"):
            for way in (0, 1):
                for c, lo, hi, w in flat[way]:
                    s = (c, lo, c, hi) if way == 0 else (lo, c, hi, c)
                    if w >= a["wall_pen"] and hi - lo > .4 and inside(s) and not any(abs(m[0] - c) < FAR and min(m[2], hi) - max(m[1], lo) > .5 * (hi - lo) for m in mine[way]):
                        lost.append({"axis": "x" if way == 0 else "y", "at": round(c, 3), "from": round(lo, 2), "to": round(hi, 2)})
        for m in lost:
            print(f"   MISSING a wall face at {m['axis']} {m['at']:.3f}, from {m['from']:.2f} to {m['to']:.2f}, is on the plan and not in the model")
        wrong += len(off) + len(lost)
        picture = os.path.join(out_dir, check["name"].replace(" ", "-") + ".png")
        img.save(picture)
        report["pictures"].append(picture)
        report["checks"].append({"name": check["name"], "faces": total, "agree": good, "off": off, "missing": lost, "picture": picture})
    for room, names in found["rooms"].items():
        print(f"   IN THE ROOM {room}: {', '.join(names)}")
        wrong += len(names)
    print(f"{wrong or 'nothing'} to look at; pictures in {out_dir}")
    report["ok"] = not wrong
    if a.get("result"):
        json.dump(report, open(a["result"], "w"), indent=1)
    sys.exit(1 if wrong else 0)


if __name__ == "__main__":
    main()
