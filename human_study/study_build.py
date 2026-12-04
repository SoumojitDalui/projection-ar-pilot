"""Build one participant's session: trial list, every stimulus image, a design report.

    python human_study\\study_build.py --single --participant 1 [--virtual] [--materials white blue red green]
        the pilot: one material at a time (study_config_single.json, walls\\wall_M_<material>[_virtual].npz)
        every material's turn ends with 3 Viridis questions (config "colour_block" "per_material"; 0 = one block of
        12 on the last material); --no-colour-block leaves colour out
        --with-comparisons  add the development test "which of two marked cells is higher"
    python human_study\\study_build.py --participant 1 --layout A [--virtual] [--out human_study\\sessions\\P01]
        the first design: six materials on one wall (study_config.json)

Needs the wall models of the layout and of the all-white control (study_wall.py):
human_study\\walls\\wall_<layout>.npz and wall_W.npz (with --virtual: wall_<layout>_virtual.npz).
Writes <out>\\trials.csv, <out>\\stim\\NNN.png, <out>\\design_report.md, <out>\\examples\\*.png
(projector image and the model's rough preview of the wall for each condition)."""
import os, sys, csv, json, argparse
import numpy as np
import cv2

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import study_core as S

COLS = ["trial", "block", "phase", "practice", "task", "layout", "carrier", "encoding", "reference", "seed",
        "panel", "cell", "material", "material_class", "value", "panel2", "cell2", "material2", "material_class2", "value2",
        "correct", "sent_rgb", "predicted_L", "sent_rgb2", "predicted_L2", "stimulus", "wall_kind", "lighting",
        "material_order", "target_row", "target_col", "pattern", "pattern_min", "pattern_max", "calibration_id"]


def calibration_id(W):
    """Names the calibration a stimulus was computed from: the capture of the material (and of the
    white poster, if the legend area came from it), or the stand-in set."""
    m = W.meta
    if m.get("kind") == "real":
        return m.get("run", "") + (f" + legend {m['legend_from']}" if m.get("legend_from") else "")
    return f"stand-in ({m.get('kind', '')} {m.get('set', m.get('model', ''))})".replace("  ", " ")


def new_code(taken):
    """Anonymous study code, e.g. BKT-492: three consonants (no words, no initials on purpose)
    and three digits, drawn at random; never derived from anything about the person."""
    import secrets
    while True:
        c = "".join(secrets.choice("BCDFGHJKLMNPQRSTVWXZ") for _ in range(3)) + "-" + "".join(secrets.choice("23456789") for _ in range(3))
        if c not in taken:
            return c


def save(path, rgb):
    cv2.imwrite(path, cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))


def report(C, walls, out):
    L = ["# Design report", "",
         "Predicted from the wall model. Lightness is measured above the camera's floor, with the legend strip's white as white.", ""]
    for lay, W in walls.items():
        per, names = W.per, W.meta["materials"]
        L += [f"## Wall layout {lay} ({W.meta['kind']}, {W.meta.get('lighting', '')})", "",
              f"- E1 grey scale: {W.e1_mode}; L* {W.e1[0]:.1f} to {W.e1[1]:.1f} (span {W.e1[1] - W.e1[0]:.1f}). "
              f"Common range of all materials: {W.e1_common[0]:.1f} to {W.e1_common[1]:.1f}; legend strip's own range: "
              f"{W.e1_reference[0]:.1f} to {W.e1_reference[1]:.1f}.", "",
              "|panel|material|grey E2: own L* range|grey E1: values out of reach (of 101)|colour E2: length of the scale on the material, dE00|colour E2: smallest step between values 5 apart, dE00|colour E1: mean distance to the legend colour, dE00|",
              "|---|---|---|---|---|---|---|"]
        _, mg = W.table("grey", "E1")
        colour = "colour" in C["carriers"] or C.get("with_colour_block")
        e1c = "colour" in C["carriers"]                                               # colour E1 only in the first design
        if colour:
            Tc2, _ = W.table("colour", "E2")
        if e1c:
            _, mc = W.table("colour", "E1")
        for p in range(len(names)):
            regs = list(range(p * per, p * per + per - 1))
            r0 = regs[0]
            c1 = c2 = c3 = "-"
            if colour:
                lab = np.stack([W.lab(Tc2[r, ::5], r) for r in regs])                # (cells, 21, 3)
                steps = S.M.ciede2000(lab[:, :-1], lab[:, 1:])
                c1, c2 = f"{np.median(steps.sum(1)):.0f}", f"{np.median(steps.min(1)):.2f}"
            if e1c:
                c3 = f"{mc[regs].mean():.1f}"
            L.append(f"|{p + 1}|{names[p]}|{W.lo[r0]:.1f} to {W.hi[r0]:.1f} ({W.hi[r0] - W.lo[r0]:.1f})|{int((mg[regs] > 1.0).any(0).sum())}"
                     f"|{c1}|{c2}|{c3}|")
        L.append("")
    open(os.path.join(out, "design_report.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=os.path.join(HERE, "study_config.json"))
    ap.add_argument("--participant", type=int, help="counterbalancing number; with --code auto: the next free one")
    ap.add_argument("--code", help="'auto' = new anonymous study code (shown on the starting page, names the session and the log)")
    ap.add_argument("--layout")
    ap.add_argument("--single", action="store_true", help="one material at a time (study_config_single.json, walls\\wall_M_<material>.npz)")
    ap.add_argument("--virtual", action="store_true"); ap.add_argument("--out")
    ap.add_argument("--mini", help="single-poster check: path of a wall_S_<name>.npz (study_wall.py single)")
    ap.add_argument("--only", choices=["grey", "colour"], help="with --mini: one kind of heat map only")
    ap.add_argument("--materials", nargs="+", help="with --single: use only these materials of the config, in this order")
    ap.add_argument("--colour-block", action="store_true", help="with --single: add the Viridis questions at the end (the pilot's config does this by default)")
    ap.add_argument("--no-colour-block", action="store_true", help="with --single: leave the Viridis questions out")
    ap.add_argument("--with-comparisons", action="store_true", help="with --single: add the development test (which of two cells is higher)")
    a = ap.parse_args()
    if a.single and a.config.endswith("study_config.json"):
        a.config = os.path.join(HERE, "study_config_single.json")
    C = json.load(open(a.config))
    C.setdefault("material_class", {})
    if a.materials:
        unknown = [m for m in a.materials if m not in C["materials"]]
        if unknown:
            ap.error(f"not in the config's materials: {unknown}")
        C["materials"] = list(a.materials)
    on = bool(C.get("colour_block", {}).get("default", False))          # the config says whether the colour part is in
    C["with_colour_block"] = (on or a.colour_block) and not a.no_colour_block
    C["with_comparisons"] = bool(a.with_comparisons)
    os.makedirs(os.path.join(HERE, "sessions"), exist_ok=True)
    reg = os.path.join(HERE, "sessions", "participants.csv")       # code, number, session, time: nothing about the person
    people = list(csv.DictReader(open(reg))) if os.path.exists(reg) else []
    code = None
    if a.code:
        code = new_code({r["code"] for r in people}) if a.code == "auto" else a.code
        if a.participant is None:
            a.participant = 1 + max([int(r["number"]) for r in people] + [0])
    if a.participant is None:
        ap.error("give --participant N or --code auto")
    out = a.out or os.path.join(HERE, "sessions", code or f"P{a.participant:02d}")
    os.makedirs(os.path.join(out, "stim"), exist_ok=True); os.makedirs(os.path.join(out, "examples"), exist_ok=True)
    sfx = "_virtual" if a.virtual else ""
    e1_text = ""
    if a.mini:
        walls = {"S": S.Wall(a.mini, C)}
        T = S.mini_trials(C, a.participant, only=a.only)
    elif a.single:
        walls = {m: S.Wall(os.path.join(HERE, "walls", f"wall_M_{m}{sfx}.npz"), C) for m in C["materials"]}
        e1_text = S.common_e1(walls, C)
        T = S.trials_single(C, a.participant)
    else:
        walls = {lay: S.Wall(os.path.join(HERE, "walls", f"wall_{lay}{sfx}.npz"), C) for lay in (a.layout, "W")}
        T = S.trials(C, a.participant, a.layout)
    geo = S.geometry(C)
    per = geo["per"]
    rows = []
    # E1 is the common scale. If it cannot be used and the legend strip's range is sent instead
    # (materials clip), that is another encoding and is logged as E0, never as E1 (plan of 29 Nov).
    e0 = bool(a.single) and not e1_text.startswith("common")
    geos = {k: S.geometry(C, w.meta.get("wall_rect")) for k, w in walls.items()}     # a material's own measured place, if it has one
    if a.single:                                          # alignment frame per material: shown while it is put up
        os.makedirs(os.path.join(out, "align"), exist_ok=True)
        for k, w in walls.items():
            save(os.path.join(out, "align", f"{k}.png"), S.frame_image(C, geos[k], w.meta, C.get("material_names", {}).get(k, k)))
    for t in T:
        W = walls[t["layout"]]
        geo = geos[t["layout"]]
        names = W.meta["materials"]
        span = C.get("pattern_ranges", {}).get(t.get("pattern", "full"))
        if span and not (span[0] <= t["value"] <= span[1] and (t["task"] != "compare" or span[0] <= t["value2"] <= span[1])):
            lo_, hi_ = min([span[0], t["value"]] + ([t["value2"]] if t["task"] == "compare" else [])), max([span[1], t["value"]] + ([t["value2"]] if t["task"] == "compare" else []))
            span = [lo_, hi_]                                   # widened just enough to hold the marked value
        vals = S.field(t["seed"], C, span)
        if C.get("target_cell") == "nearest" and t["task"] == "estimate":
            # mark the cell whose value in the smooth pattern is already closest to the wanted value,
            # so the marked cell fits its neighbours (a random cell set to the value would stand out)
            t["cell"] = int(np.abs(vals[t["panel"]] - t["value"]).argmin())
        if C.get("target_cell") == "nearest" and t["task"] == "compare" and t["panel"] == t["panel2"]:
            # two cells of one material: the cells whose pattern values are closest to the two wanted
            # values, in different columns; the one further left becomes the first ("LEFT") cell
            (cr, ck), v = C["cells"], vals[t["panel"]].astype(float)
            c1 = int(np.abs(v - t["value"]).argmin())
            c2 = min((c for c in range(len(v)) if c % ck != c1 % ck), key=lambda c: abs(v[c] - t["value2"]))
            left, right = sorted([(c1 % ck, c1, t["value"]), (c2 % ck, c2, t["value2"])])
            if t.get("want") and left[2] != right[2] and ("LEFT" if left[2] > right[2] else "RIGHT") != t["want"]:
                # the higher value is on the wrong side: mirror the pattern left-right (it stays smooth)
                vals[t["panel"]] = vals[t["panel"]].reshape(cr, ck)[:, ::-1].ravel()
                mir = lambda c: (c // ck) * ck + (ck - 1 - c % ck)
                left, right = (ck - 1 - right[0], mir(right[1]), right[2]), (ck - 1 - left[0], mir(left[1]), left[2])
            (_, t["cell"], t["value"]), (_, t["cell2"], t["value2"]) = left, right
        vals[t["panel"]][t["cell"]] = t["value"]
        targets = [(t["panel"], t["cell"])]
        if t["task"] == "compare":
            vals[t["panel2"]][t["cell2"]] = t["value2"]
            targets.append((t["panel2"], t["cell2"]))
            t["correct"] = "EQUAL" if t["value"] == t["value2"] else ("LEFT" if t["value"] > t["value2"] else "RIGHT")
        tab, _ = W.table(t["carrier"], t["encoding"])
        for sfx2, (p, j) in zip(("", "2"), targets):
            ir = p * per + j                                  # region index (not "reg": that is the participant list's path)
            rgb = tab[ir, vals[p][j]]
            t["material" + sfx2] = names[p]
            t["material_class" + sfx2] = C["material_class"].get(names[p], "")
            t["sent_rgb" + sfx2] = " ".join(str(int(x)) for x in rgb)
            t["predicted_L" + sfx2] = round(float(W.lab(rgb, ir)[0, 0]), 2)
        t["stimulus"] = f"stim/{t['trial']:03d}.png"
        t["wall_kind"], t["lighting"] = W.meta["kind"], W.meta.get("lighting", C["lighting"])
        ck = C["cells"][1]
        t["target_row"], t["target_col"] = t["cell"] // ck + 1, t["cell"] % ck + 1      # 1 = top row, left column
        t["pattern_min"], t["pattern_max"] = int(vals[t["panel"]].min()), int(vals[t["panel"]].max())
        t["calibration_id"] = calibration_id(W)
        save(os.path.join(out, t["stimulus"]), S.render(C, geo, W, t["carrier"], t["encoding"], t["reference"], vals, targets))
        if e0 and t["carrier"] == "grey" and t["encoding"] == "E1":
            t["encoding"] = "E0"
        rows.append([t.get(c, "") for c in COLS])
    csv.writer(open(os.path.join(out, "trials.csv"), "w", newline="")).writerows([COLS] + rows)
    open(os.path.join(HERE, "sessions", "last_session.txt"), "w").write(os.path.abspath(out))
    if code and not a.virtual and not code.upper().startswith("TEST"):      # a TEST code is a trial run, not a participant
        import datetime
        new = not os.path.exists(reg)
        with open(reg, "a", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["code", "number", "design", "session", "created"])
            w.writerow([code, a.participant, "single" if a.single else (a.layout or ""), os.path.basename(out),
                        datetime.datetime.now().isoformat(timespec="seconds")])
    alloc = S.allocation(C, a.participant) if a.single and C.get("schedule") == "revised" else None
    json.dump({"participant": a.participant, "code": code, "layout": "one material at a time" if a.single else a.layout, "config": C,
               "allocation": alloc, "e1_scale": e1_text + (" -> logged as E0" if e0 else ""),
               "walls": {k: dict(w.meta, e1_mode=w.e1_mode, e1=list(w.e1)) for k, w in walls.items()}},
              open(os.path.join(out, "session.json"), "w"), indent=1)
    if a.mini:
        w = walls["S"]
        print(f"mini session {out}: {len(T)} trials on {w.meta['materials'][0]}; grey E2 range L* {w.lo[0]:.1f} to {w.hi[0]:.1f} (camera units)")
        return
    # examples: one field, every condition, projector image + the model's preview of the wall
    vals = S.field(12345, C)
    shown = [(m, walls[m]) for m in C["materials"]] if a.single else [("", walls[a.layout])]
    mark = [(0, 8)] if a.single else [(2, 5)]
    for tag, W in shown:
        geo = S.geometry(C, W.meta.get("wall_rect"))
        for carrier in C["carriers"]:
            for enc in ("E1", "E2"):
                for ref in (("RK",) if a.single else ("R0", "R2", "RK")):
                    name = "_".join(x for x in (tag, carrier, enc, ref) if x)
                    if not a.single:
                        save(os.path.join(out, "examples", f"{name}_projector.png"), S.render(C, geo, W, carrier, enc, ref, vals, mark))
                    save(os.path.join(out, "examples", f"{name}_preview.png"), S.render(C, geo, W, carrier, enc, ref, vals, mark, view=True))
    for tag, W in shown:                                  # where each piece goes (its own measured place)
        save(os.path.join(out, "examples", f"alignment_{tag}.png" if tag else "alignment.png"),
             S.outline(C, S.geometry(C, W.meta.get("wall_rect")), W.meta["materials"]))
    report(C, walls, out)
    if e1_text:
        extra = [f"\nE1 grey scale used in this session: {e1_text}."]
        if e0:
            extra.append("The common scale could not be used, so the legend strip's range is sent and materials clip. "
                         "This is the clipped absolute comparator: it is logged as E0, not E1.")
        if alloc:
            names = C.get("material_names", {})
            extra += ["", f"## Participant {a.participant}", "",
                      "- Order of materials: " + ", ".join(names.get(m, m) for m in alloc["materials"]),
                      "- Local reference: " + "; ".join(f"{names.get(m, m)} {' then '.join(r)}" for m, r in alloc["local_reference"].items()),
                      "- Order of encodings in every part: " + " then ".join(alloc["encodings"]),
                      f"- Options: colour {('%d questions on every material' % C['colour_block'].get('per_material', 0) if C['colour_block'].get('per_material') else 'block on the last material') if C['with_colour_block'] else 'no'}, comparisons {'yes' if C['with_comparisons'] else 'no'}"]
        open(os.path.join(out, "design_report.md"), "a", encoding="utf-8").write("\n".join(extra) + "\n")
    n = lambda f: sum(f(t) for t in T)
    print(f"session {out}: {len(T)} trials ({n(lambda t: t['task'] == 'estimate' and not t['practice'])} estimates, "
          f"{n(lambda t: t['task'] == 'compare' and not t['practice'])} comparisons, {n(lambda t: t['practice'])} practice), "
          f"{len({t['block'] for t in T})} blocks; E1 grey scale: {e1_text or W.e1_mode}")


if __name__ == "__main__":
    main()
