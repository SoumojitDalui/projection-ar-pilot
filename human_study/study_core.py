"""Projection-AR human pilot study (Human Study Guide, 23 Nov 2026; revised plan of 29 Nov): wall
geometry, value fields, encodings E1 / E2 for grey and colour heat maps, references R0 / R2 / RK,
rendering, trial lists. No Qt and no camera here.
The pilot: one material in view at a time, grey heat maps (trials_single_revised, allocation).

Wall = rows x cols panels (one physical material each); every panel holds a small heat map
(cells), room for a local reference under it, and one global legend bar on a white strip.
A "wall model" (study_wall.py) gives, for every region (each cell, each local-reference strip,
the legend strip), the camera's answer to any projector colour (a colour cube, as nonlinear_model).

Encodings (value 0..100 -> projector colour, per region):
  grey  E2  the material's own range: lightness runs linearly from the darkest to the brightest
            level every region of that material can show.
  grey  E1  one absolute lightness scale for the whole wall. "common": from the brightest black to
            the dimmest white of all materials (nothing clips). "reference": the legend strip's own
            range; a material shows what it can and clips. If the common range is narrower than
            e1_min_span the builder falls back to "reference" and says so.
  colour E2 the colour map (Viridis) is sent unchanged: each material shows it in its own range.
  colour E1 per region the projector colour whose predicted camera colour is nearest (CIEDE2000)
            to the legend's colour of that value: the same physical colour, as far as reachable.
Lightness = CIELAB L* of the predicted camera colour above the camera's floor, white = the legend
strip's white. The camera cannot see the darkest greys; there the scale follows the projector's
measured response curve.
"""
import os, sys, json
import numpy as np
import cv2

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import study_model as M                # colour maths and the wall-model lookup (copies from the lab's software)

VALS = np.arange(101)
TICKS = (0, 25, 50, 75, 100)
FONT = cv2.FONT_HERSHEY_SIMPLEX


def ints(*v):
    return tuple(int(round(x)) for x in v)


def geometry(C, wall_rect=None):
    """Rectangles in projector pixels. Regions per panel: its cells (row-major), then its strip.
    wall_rect: the place of THIS material as measured from its capture (study_place.py; kept in the
    wall model). Without it: the config's wall_rect."""
    x0, y0, x1, y1 = wall_rect or C["wall_rect"]
    R, K, g = C["rows"], C["cols"], C["panel_gap"]
    pw, ph = (x1 - x0 - g * (K - 1)) / K, (y1 - y0 - g * (R - 1)) / R
    cr, ck = C["cells"]
    cg, m, sh = C["cell_gap"], C["panel_margin"], C["local_strip_h"]
    panels = []
    for r in range(R):
        for k in range(K):
            a, b = x0 + k * (pw + g), y0 + r * (ph + g)
            ix0, iy0, ix1, iy1 = a + m, b + m, a + pw - m, b + ph - m
            cw, chh = (ix1 - ix0 - cg * (ck - 1)) / ck, (iy1 - sh - iy0 - cg * (cr + 1)) / cr
            cells = [ints(ix0 + j * (cw + cg), iy0 + cg + i * (chh + cg), ix0 + j * (cw + cg) + cw, iy0 + cg + i * (chh + cg) + chh)
                     for i in range(cr) for j in range(ck)]
            bw = (ix1 - ix0) * 0.72
            panels.append(dict(rect=ints(a, b, a + pw, b + ph), cells=cells, row=r, col=k,
                               strip=ints((ix0 + ix1 - bw) / 2, iy1 - sh, (ix0 + ix1 + bw) / 2, iy1)))
    return dict(panels=panels, legend=tuple(C["legend_rect"]), per=cr * ck + 1)


def region_rects(geo):
    """All regions in model order: per panel its cells then its strip; last the global legend."""
    out = []
    for pan in geo["panels"]:
        out += list(pan["cells"]) + [pan["strip"]]
    return out + [geo["legend"]]


# ---------------------------------------------------------------- wall model and encodings

class Wall:
    def __init__(self, path, C):
        d = np.load(path)
        self.path, self.C = path, C
        self.cm = {"LAT": d["LAT"].astype(np.float64), "qL": d["qL"], "g": d["g"]}
        self.meta = json.loads(str(d["meta"]))
        self.n = self.cm["LAT"].shape[3]
        self.leg = self.n - 1
        self.per = (self.n - 1) // (C["rows"] * C["cols"])
        # The camera has a floor: its black is not zero, and it cannot see the darkest greys.
        # Lightness for a PERSON must not include that floor (28 Nov: with it, value 10 on the
        # white poster was already projector grey 74 of 255). Floor = the darkest black of the
        # wall (dark room: every black equals it; room lights: slightly above it).
        self.ped = self.cm["LAT"][0, 0, 0].min(0) if C.get("subtract_camera_floor", True) else np.zeros(3)
        if C.get("camera_floor") is not None:               # room lights on: no black on the wall is the camera's floor;
            self.ped = np.asarray(C["camera_floor"], float)  # take the floor measured in the dark (the dark models' black)
        self.Y = float(((self.cm["LAT"][-1, -1, -1, self.leg] - self.ped) @ M._M_RGB2XYZ.T)[1])
        g = np.repeat(np.arange(256.0), 3).reshape(-1, 3)
        self.L = np.maximum.accumulate(np.stack([self.lab(g, r)[:, 0] for r in range(self.n)]), axis=1)
        self._tab = {}
        lo = np.array([max(self.L[r, 0] for r in self.group(q)) for q in range(self.n)])
        hi = np.array([min(self.L[r, 255] for r in self.group(q)) for q in range(self.n)])
        common, refr = (float(lo.max()), float(hi.min())), (float(lo[self.leg]), float(hi[self.leg]))
        self.lo, self.hi, self.e1_common, self.e1_reference = lo, hi, common, refr
        self.e1_mode = C["e1_scale"]
        if self.e1_mode == "common" and common[1] - common[0] < C["e1_min_span"]:
            self.e1_mode = "reference (fallback: the common range is too narrow)"
        self.e1 = common if self.e1_mode == "common" else refr

    def set_e1(self, lo, hi, mode):
        """E1 scale given from outside (one material at a time: the range ALL materials reach)."""
        self.e1, self.e1_mode = (float(lo), float(hi)), mode
        self._tab.pop(("grey", "E1"), None)

    def lab(self, p, reg):
        p = np.atleast_2d(np.asarray(p, np.float64))
        return M.lab(M.predict(self.cm, p, np.full(len(p), reg)) - self.ped, self.Y)

    def group(self, reg):
        """Regions of the same material (one panel); the legend strip is its own material."""
        if reg == self.leg:
            return [self.leg]
        p = reg // self.per
        return list(range(p * self.per, (p + 1) * self.per))

    def table(self, carrier, enc):
        """(n regions, 101, 3) uint8 projector colours and (n, 101) distance target -> reached
        (grey: L* units, colour: dE00)."""
        key = (carrier, enc)
        if key in self._tab:
            return self._tab[key]
        scale = f"_{self.e1[0]:.1f}-{self.e1[1]:.1f}" if (carrier, enc) == ("grey", "E1") else ""
        cache = f"{self.path}.{carrier}_{enc}_{self.e1_mode.split()[0]}{scale}_{'floor0' if self.ped.any() else 'raw'}.npz"
        if os.path.exists(cache) and os.path.getmtime(cache) >= os.path.getmtime(self.path):
            d = np.load(cache)
            self._tab[key] = (d["T"], d["miss"])
            return self._tab[key]
        T = np.zeros((self.n, 101, 3), np.uint8)
        miss = np.zeros((self.n, 101))
        if carrier == "grey":
            for r in range(self.n):
                a, b = (self.lo[r], self.hi[r]) if enc == "E2" else self.e1
                tgt = a + (b - a) * VALS / 100.0
                g = np.abs(self.L[r][None, :] - tgt[:, None]).argmin(1)
                T[r] = g[:, None]
                miss[r] = np.abs(self.L[r][g] - tgt)
        else:
            V = np.array([M.viridis_rgb8(v / 100.0) for v in VALS], np.float64)
            if enc == "E2":
                T[:] = V[None].astype(np.uint8)
            else:
                tgt = self.lab(V, self.leg)
                T[:] = np.round(nearest_colours(self, tgt)).astype(np.uint8)
                for r in range(self.n):
                    miss[r] = M.ciede2000(self.lab(T[r], r), tgt)
        np.savez_compressed(cache, T=T, miss=miss)
        self._tab[key] = (T, miss)
        return self._tab[key]


def nearest_colours(wall, tgt, grid=17):
    """Per region and target colour (nv, 3 Lab): the projector colour whose predicted camera colour
    is nearest in CIEDE2000 (grid^3 colours, then steps of 4 and 1 projector levels)."""
    lv = np.round(np.linspace(0, 255, grid))
    P0 = np.array([(r, g, b) for r in lv for g in lv for b in lv], np.float64)
    offs = [np.array([(a, b, c) for a in np.arange(-4, 5) * s for b in np.arange(-4, 5) * s for c in np.arange(-4, 5) * s],
                     np.float64) for s in (4, 1)]
    vi = np.arange(len(tgt))
    out = np.zeros((wall.n, len(tgt), 3))
    for r in range(wall.n):
        best = P0[M.ciede2000(wall.lab(P0, r)[None, :, :], tgt[:, None, :]).argmin(1)]
        for O in offs:
            Pc = np.clip(best[:, None, :] + O[None], 0, 255)
            Lc = wall.lab(Pc.reshape(-1, 3), r).reshape(len(tgt), len(O), 3)
            best = Pc[vi, M.ciede2000(Lc, tgt[:, None, :]).argmin(1)]
        out[r] = best
    return out


# ---------------------------------------------------------------- rendering

def _bar(img, rect, col, ends_only, lg):
    """Reference bar in rect: 0..100 left to right (col: (101, 3) colours), tick labels below.
    ends_only: just a 0 patch and a 100 patch at the two ends (R2)."""
    x0, y0, x1, y1 = rect
    by1 = y1 - 24
    w = x1 - x0
    if ends_only:
        e = int(0.12 * w)
        img[y0:by1, x0:x0 + e] = col[0]
        img[y0:by1, x1 - e:x1] = col[100]
        marks = ((0, x0 + e // 2), (100, x1 - e // 2))
    else:
        pos = np.round(100 * np.arange(w) / (w - 1)).astype(int)
        img[y0:by1, x0:x1] = col[pos][None]
        marks = tuple((t, x0 + int(round(t / 100 * (w - 1)))) for t in TICKS)
        for _, x in marks:
            img[by1:by1 + 4, max(x - 1, x0):x + 1] = lg
    edge = lg // 2                                              # thin outline: a 0 patch is as dark as its surround
    for a, b in (((x0, x0 + int(0.12 * w)), (x1 - int(0.12 * w), x1)) if ends_only else ((x0, x1),)):
        cv2.rectangle(img, (a - 1, y0 - 1), (b, by1), (edge, edge, edge), 1)
    for t, x in marks:
        (tw, _), _ = cv2.getTextSize(str(t), FONT, 0.5, 1)
        cv2.putText(img, str(t), (int(np.clip(x - tw // 2, 0, img.shape[1] - tw)), y1 - 4), FONT, 0.5, (lg, lg, lg), 1, cv2.LINE_AA)


def render(C, geo, wall, carrier, enc, ref, values, targets=(), view=False):
    """The projector image (RGB uint8) for one trial. values: (panels, cells) ints 0..100;
    targets: [(panel, cell)] marked by a small arrow in the gap above the cell.
    view=True: instead of the projector image, the colours the model predicts on the wall
    (a rough preview on a display; regions only)."""
    Wp, Hp = C["projector"]
    img = np.zeros((Hp, Wp, 3), np.uint8)
    T, _ = wall.table(carrier, enc)
    per, lg = geo["per"], C["label_grey"]
    if view:
        # rough preview: camera colour between the legend strip's black and white, per channel
        # (takes out the camera's pedestal and white balance)
        k = np.zeros(3)
        kb, wb = wall.cm["LAT"][0, 0, 0, wall.leg], wall.cm["LAT"][-1, -1, -1, wall.leg]

        def shown(reg, cols):
            cols = np.atleast_2d(cols).astype(np.float64)
            y = M.predict(wall.cm, cols, np.full(len(cols), reg))
            return np.round(255 * M.linear_to_srgb(np.clip((y - kb) / (wb - kb), 0, 1))).astype(np.uint8)

        for p, pan in enumerate(geo["panels"]):
            x0, y0, x1, y1 = pan["rect"]
            img[y0:y1, x0:x1] = shown(p * per + per - 1, k)[0]
        x0, y0, x1, y1 = geo["legend"]
        img[y0 - 12:y1 + 12, x0 - 30:x1 + 30] = shown(wall.leg, k)[0]
    else:
        shown = lambda reg, cols: np.atleast_2d(cols)
    for p, pan in enumerate(geo["panels"]):
        for j, (x0, y0, x1, y1) in enumerate(pan["cells"]):
            img[y0:y1, x0:x1] = shown(p * per + j, T[p * per + j, int(values[p][j])])[0]
        if ref != "R0":
            _bar(img, pan["strip"], shown(p * per + per - 1, T[p * per + per - 1]), ref == "R2", lg)
    _bar(img, geo["legend"], shown(wall.leg, T[wall.leg]), False, lg)
    for p, j in targets:
        x0, y0, x1, _ = geo["panels"][p]["cells"][j]
        cx, ag = (x0 + x1) // 2, C["arrow_grey"]
        cv2.fillPoly(img, [np.array([(cx - 11, y0 - 23), (cx + 11, y0 - 23), (cx, y0 - 5)], np.int32)], (ag, ag, ag), cv2.LINE_AA)
    return img


def outline(C, geo, names):
    """Alignment image: where each material, its cells, its local reference and the legend go."""
    Wp, Hp = C["projector"]
    img = np.zeros((Hp, Wp, 3), np.uint8)
    for p, pan in enumerate(geo["panels"]):
        x0, y0, x1, y1 = pan["rect"]
        cv2.rectangle(img, (x0, y0), (x1 - 1, y1 - 1), (255, 255, 255), 2)
        for a, b, c, d in list(pan["cells"]) + [pan["strip"]]:
            cv2.rectangle(img, (a, b), (c - 1, d - 1), (120, 120, 120), 1)
        cv2.putText(img, f"{p + 1}: {names[p]}", (x0 + 10, y0 + 22), FONT, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
    x0, y0, x1, y1 = geo["legend"]
    cv2.rectangle(img, (x0 - 30, y0 - 12), (x1 + 30, y1 + 12), (255, 255, 255), 2)
    cv2.putText(img, "global legend: bare wall", (x0, y0 + 30), FONT, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
    return img


def frame_image(C, geo, meta, title):
    """Alignment frame for ONE material (one material at a time): white lines where the piece's edges
    were when it was captured (wall model "piece_outline"). Put the piece back so that its edges lie
    on the lines; no new capture is needed then. Also, faint: the heat-map area and the legend's place.
    A wall model without an outline (a stand-in) gets the heat-map area only."""
    Wp, Hp = C["projector"]
    img = np.zeros((Hp, Wp, 3), np.uint8)
    pan = geo["panels"][0]
    x0, y0, x1, y1 = pan["rect"]
    cv2.rectangle(img, (x0, y0), (x1 - 1, y1 - 1), (60, 60, 60), 1)
    lx0, ly0, lx1, ly1 = geo["legend"]
    cv2.rectangle(img, (lx0, ly0), (lx1 - 1, ly1 - 1), (60, 60, 60), 1)
    cv2.putText(img, "legend: keep this wall free", (lx0 + 12, (ly0 + ly1) // 2 + 6), FONT, 0.6, (110, 110, 110), 1, cv2.LINE_AA)
    segs = meta.get("piece_outline") or []
    for ax, ay, bx, by in segs:
        cv2.line(img, (int(round(ax)), int(round(ay))), (int(round(bx)), int(round(by))), (255, 255, 255), 3, cv2.LINE_AA)
    lines = [str(title).upper(), "edges on the white lines" if segs else "heat-map area (no measured edges for this material)"]
    for i, t in enumerate(lines):
        s = 1.6 if i == 0 else 0.9
        (tw, th), _ = cv2.getTextSize(t, FONT, s, 2)
        cv2.putText(img, t, ((x0 + x1 - tw) // 2, (y0 + y1) // 2 + (0 if i == 0 else 60)), FONT, s, (150, 150, 150), 2, cv2.LINE_AA)
    return img


# ---------------------------------------------------------------- value fields and trials

def field(seed, C, span=None):
    """Smooth random field over the whole wall, values spread evenly over 0..100:
    (panels, cells) ints. span = (lo, hi): the same pattern squeezed into lo..hi, so that no
    cell shows the ends of the scale (a pattern "without the extremes")."""
    rng = np.random.default_rng(seed)
    R, K = C["rows"], C["cols"]
    cr, ck = C["cells"]
    z = cv2.GaussianBlur(rng.standard_normal((R * cr, K * ck)), (0, 0), 1.2)
    rank = z.ravel().argsort().argsort().reshape(z.shape)
    lo, hi = span or (0, 100)
    v = np.round(lo + (hi - lo) * rank / (rank.size - 1)).astype(int)
    return np.array([[v[r * cr + i, k * ck + j] for i in range(cr) for j in range(ck)] for r in range(R) for k in range(K)])


def trials(C, pid, layout):
    """The whole session for participant pid (deterministic). Order (guide, section 9):
    R0 -> R2 -> RK (each: both carriers, E1 and E2), a short R0 repeat, the all-white control
    (wall layout "W"), then cross-surface comparisons. Carrier and E1 / E2 order alternate
    between participants."""
    rng = np.random.default_rng(7000 + pid)
    carriers = list(C["carriers"]) if pid % 2 == 0 else list(C["carriers"])[::-1]
    encs = ["E1", "E2"] if (pid // 2) % 2 == 0 else ["E2", "E1"]
    npan, ncell = C["rows"] * C["cols"], C["cells"][0] * C["cells"][1]
    lowb, highb = C["values"]["low"], C["values"]["high"]
    out, block = [], [0]

    def estimate_block(phase, carrier, enc, ref, lay, reps, practice=0):
        block[0] += 1
        items = []
        for p in range(npan):
            for r in range(reps):
                band = lowb if (r + p + block[0]) % 2 == 0 else highb
                items.append(dict(task="estimate", panel=p, cell=int(rng.integers(ncell)), value=int(rng.integers(band[0], band[1] + 1))))
        rng.shuffle(items)
        for it in (items[:practice] if practice else items):
            out.append(dict(block=block[0], phase=phase, practice=int(bool(practice)), layout=lay, carrier=carrier, encoding=enc,
                            reference=ref, seed=int(rng.integers(1_000_000_000)), **it))

    def compare_block(carrier, enc, n, practice=0):
        block[0] += 1
        pairs = [(a, b) for a in range(npan) for b in range(npan) if a % C["cols"] < b % C["cols"]]   # left panel first
        rng.shuffle(pairs)
        n_eq = int(round(n * C["compare"]["equal_share"]))
        items = []
        for i in range(n):
            a, b = pairs[i % len(pairs)]
            v = int(rng.integers(25, 76))
            if i < n_eq:
                va, vb = v, v
            else:
                d = int(rng.choice(C["compare"]["differences"]))
                va, vb = (v + d, v) if rng.random() < 0.5 else (v, v + d)
            items.append(dict(task="compare", panel=a, cell=int(rng.integers(ncell)), value=va,
                              panel2=b, cell2=int(rng.integers(ncell)), value2=vb))
        rng.shuffle(items)
        for it in (items[:practice] if practice else items):
            out.append(dict(block=block[0], phase="compare", practice=int(bool(practice)), layout=layout, carrier=carrier, encoding=enc,
                            reference="R0", seed=int(rng.integers(1_000_000_000)), **it))

    estimate_block("practice", carriers[0], "E2", "R0", layout, 1, practice=C["practice"])
    for ref in ("R0", "R2", "RK"):
        for carrier in carriers:
            for enc in encs:
                estimate_block(ref, carrier, enc, ref, layout, C["targets_per_material"])
    for carrier in carriers:
        for enc in encs:
            estimate_block("R0_repeat", carrier, enc, "R0", layout, C["repeat_per_material"])
    for carrier in carriers:
        estimate_block("white_control", carrier, "E2", "R0", "W", C["control_per_panel"])
    compare_block(carriers[0], "E2", 2, practice=2)
    for carrier in carriers:
        for enc in encs:
            compare_block(carrier, enc, C["compare"]["pairs_per_block"])
    for i, t in enumerate(out):
        t["trial"] = i + 1
    return out


def mini_trials(C, pid, n=10, practice=2, only=None):
    """Short check on ONE poster that fills the projection (all panels on it, the legend on it
    too): n estimates per carrier, values spread evenly over 8..92, E2, legend at the bottom."""
    rng = np.random.default_rng(9000 + pid)
    npan, ncell = C["rows"] * C["cols"], C["cells"][0] * C["cells"][1]
    out = []
    for b, carrier in enumerate([c for c in C["carriers"] if only in (None, c)]):
        vs = np.round(np.linspace(8, 92, n) + rng.uniform(-3, 3, n)).astype(int)
        rng.shuffle(vs)
        if b == 0:
            for v in rng.integers(15, 86, practice):
                out.append(dict(block=0, phase="practice", practice=1, carrier=carrier, value=int(v)))
        out += [dict(block=b + 1, phase="mini", practice=0, carrier=carrier, value=int(v)) for v in vs]
    for i, t in enumerate(out):
        t.update(trial=i + 1, task="estimate", layout="S", encoding="E2", reference="R0", seed=int(rng.integers(1_000_000_000)),
                 panel=int(rng.integers(npan)), cell=int(rng.integers(ncell)))
    return out


# ---------------------------------------------------------------- one material at a time

def common_e1(walls, C):
    """One absolute lightness scale for materials that are shown one at a time: from the brightest
    black to the dimmest white over ALL materials (and the legend strip). Falls back to each wall's
    legend-strip range if that span is narrower than e1_min_span. Returns the text for the report."""
    lo, hi = max(w.lo.max() for w in walls.values()), min(w.hi.min() for w in walls.values())
    if C["e1_scale"] == "common" and hi - lo >= C["e1_min_span"]:
        for w in walls.values():
            w.set_e1(lo, hi, "common")
        return f"common to all materials: L* {lo:.1f} to {hi:.1f}"
    for w in walls.values():
        w.set_e1(*w.e1_reference, "reference" if C["e1_scale"] != "common" else "reference (fallback: the common range is too narrow)")
    return f"legend strip's own range (common range would be L* {lo:.1f} to {hi:.1f})"


def trials_single_all_refs(C, pid):
    """The first one-material design (28 Nov; config "schedule": "all_references"). Kept so that
    earlier sessions can be rebuilt; the pilot uses trials_single_revised.
    Session with ONE material in view at a time (28 Nov: six posters do not fit in the
    projection). The legend is on a white band that stays in place; the experimenter swaps the
    material between parts. Per material: R0, then R2, then RK (config "references"); in each, grey
    and colour, E1 and E2, targets_per_condition marked cells. The SAME true values are used on
    every material (other cells, other order), so materials can be compared value by value.
    Material order rotates with the participant number; carrier and E1 / E2 order alternate.
    Question 2 (config "compare"): after the three parts of a material, two cells are marked on that
    material and the participant picks the one with the higher value (LEFT / RIGHT). Pairs differ by
    the config's "differences" (0 = equal values); every condition (grey / colour x E1 / E2) gets
    pairs_per_condition of them, rotating so that each difference is used equally often; the same
    pairs on every material. Two practice pairs come before the first comparison part."""
    rng = np.random.default_rng(7000 + pid)
    rng2 = np.random.default_rng(9000 + pid)                     # comparison pairs: own stream
    mats = list(C["materials"])
    k = pid % len(mats)
    mats = mats[k:] + mats[:k]
    carriers = list(C["carriers"]) if pid % 2 == 0 else list(C["carriers"])[::-1]
    encs = ["E1", "E2"] if (pid // 2) % 2 == 0 else ["E2", "E1"]
    ncell = C["cells"][0] * C["cells"][1]
    bands = C["value_bands"]
    n = C["targets_per_condition"]
    values = {(ref, c, e): [int(rng.integers(bands[i % len(bands)][0], bands[i % len(bands)][1] + 1)) for i in range(n)]
              for ref in C["references"] for c in carriers for e in encs}
    cmp_cfg, pairs = C.get("compare"), {}
    if cmp_cfg:
        D, (lo, hi) = list(cmp_cfg["differences"]), cmp_cfg["mean_band"]
        for j, (c, e) in enumerate([(c, e) for c in carriers for e in encs]):
            pairs[(c, e)] = []
            for i in range(cmp_cfg["pairs_per_condition"]):
                d = D[(j + pid + i) % len(D)]
                v = int(rng2.integers(lo, hi - d + 1))
                pairs[(c, e)].append((v, v + d))
    out, block = [], 0
    for v in rng.integers(15, 86, C["practice"]):
        out.append(dict(block=0, phase="practice", practice=1, layout=mats[0], carrier=carriers[0], encoding="E2", reference="R0",
                        value=int(v)))
    for im, m in enumerate(mats):
        for ref in C["references"]:
            block += 1
            for c in carriers:
                items = [dict(carrier=c, encoding=e, value=v) for e in encs for v in values[(ref, c, e)]]
                rng.shuffle(items)
                out += [dict(block=block, phase=ref, practice=0, layout=m, reference=ref, **it) for it in items]
        if cmp_cfg:
            if im == 0:
                block += 1
                for d in cmp_cfg.get("practice_differences", [30, 15]):
                    v = int(rng2.integers(25, 75 - d + 1))
                    out.append(dict(block=block, phase="practice_compare", practice=1, task="compare", layout=m, carrier=carriers[0],
                                    encoding="E2", reference="R0", value=v, value2=v + d))
            block += 1
            part = []
            for c in carriers:
                items = [dict(carrier=c, encoding=e, value=v, value2=w) for e in encs for (v, w) in pairs[(c, e)]]
                rng2.shuffle(items)
                part += items
            # the higher value is LEFT in half of the unequal pairs and RIGHT in the other half
            uneq = [it for it in part if it["value"] != it["value2"]]
            sides = [("LEFT", "RIGHT")[(i + im) % 2] for i in range(len(uneq))]
            rng2.shuffle(sides)
            for it, side in zip(uneq, sides):
                it["want"] = side
            out += [dict(block=block, phase="compare", practice=0, task="compare", layout=m, reference="R0", **it) for it in part]
    for i, t in enumerate(out):
        t.setdefault("task", "estimate")
        t.update(trial=i + 1, panel=0, cell=int(rng.integers(ncell)), seed=int(rng.integers(1_000_000_000)))
        if t["task"] == "compare":
            t.update(panel2=0, cell2=0)                           # the two cells are placed when the session is built
    return out


# ---------------------------------------------------------------- revised pilot (plan of 29 Nov)

def allocation(C, pid):
    """Who gets what (plan of 29 Nov, section 7; local references changed on 4 Dec). Returns the
    material order, the local references of every material (a list, in the order they are shown)
    and the order of the encodings for participant number pid.
      local reference: config "local_reference_design"
                       "both" (since 4 Dec): EVERY material gets R2 and RK, one after the
                       other, so the two can be compared on the same material within a person. The
                       config's first group of materials (one easy, one medium, one hard) gets R2
                       first, the second group RK first, for odd numbers; even numbers the reverse.
                       "split" (plan of 29 Nov; also if the key is missing): the first group gets
                       R2 only and the second RK only for odd numbers; even numbers the reverse.
      encoding order:  E1 first for numbers 1, 4, 5, 8, ...; E2 first for 2, 3, 6, 7, ...
                       (balanced independently of the reference assignment);
      material order:  the config's order, rotated by the participant number."""
    mats = list(C["materials"])
    k = pid % len(mats)
    mats = mats[k:] + mats[:k]
    a, b = C["local_reference_groups"]
    r2 = set(a if pid % 2 == 1 else b)                           # R2 (first) for these materials
    both = C.get("local_reference_design", "split") == "both"
    local = {m: ((["R2", "RK"] if m in r2 else ["RK", "R2"]) if both else (["R2"] if m in r2 else ["RK"])) for m in mats}
    encs = ["E1", "E2"] if pid % 4 in (1, 0) else ["E2", "E1"]
    return dict(materials=mats, local_reference=local, encodings=encs)


def trials_single_revised(C, pid):
    """The pilot session (plan of 29 Nov). One material in view at a time, grey heat maps only.
    Per material (config "local_reference_design": "both", since 4 Dec):
      1  R0         global legend only                         12 questions
      2  R2 or RK   plus one local reference on the material   12 questions   (order: see allocation)
      3  RK or R2   plus the other local reference             12 questions
      4  R0_repeat  global legend only again                    4 questions
    With "split" (plan of 29 Nov) part 3 is left out: each material has one local reference only.
    In parts 1 to 3: six questions per encoding (E1, E2), two values from each band of the config's
    "value_bands" (low, middle, high). The encodings come one after the other, in the participant's
    order. The SAME target values are used on every material and in all of these parts (one set per
    encoding), so answers can be compared value by value. The last part repeats two of the part-1
    values per encoding, in new patterns; over six materials every value is repeated twice.
    Half of the patterns span the whole scale (a cell at 0 and a cell at 100), half are squeezed
    into the config's "pattern_ranges" "reduced" span (no cell at the ends of the scale).
    Three practice questions come first (no feedback). Options: "with_comparisons" (development
    test: two cells on the same material, which is higher) after part 3 of every material;
    "with_colour_block": Viridis questions with the global legend. Config "colour_block"
    "per_material": n > 0 puts n of them at the end of EVERY material's turn (phase "colour"; one
    value per band, the same values on every material, so colour can be compared across materials
    within a person; 30 Nov); 0 puts "questions" of them on the last material only (phase
    "optional_colour", the version of 29 Nov). Their answers carry their own phase names, and their
    values, cells and patterns come from their own random stream: the grey questions are the same
    with and without them."""
    rng = np.random.default_rng(7000 + pid)
    rng2 = np.random.default_rng(9000 + pid)                     # options: own stream, the core stays the same
    al = allocation(C, pid)
    mats, encs = al["materials"], al["encodings"]
    bands, nb = C["value_bands"], C["targets_per_band"]
    ncell = C["cells"][0] * C["cells"][1]
    # target values: per encoding nb distinct values from every band; order low, middle, high, low, ...
    values = {}
    for e in ("E1", "E2"):
        per_band = [rng.choice(np.arange(b[0], b[1] + 1), nb, replace=False) for b in bands]
        values[e] = [int(per_band[j][i]) for i in range(nb) for j in range(len(bands))]
    nv = len(values["E1"])
    spans = list(C["pattern_ranges"])                            # e.g. ["full", "reduced"]
    col = C.get("colour_block") if C.get("with_colour_block") else None
    ncol = int(col.get("per_material", 0)) if col else 0
    # colour on every material: one value per band (low, middle, high, low, ...), the same on all materials
    cvals = [int(rng2.integers(bands[i % len(bands)][0], bands[i % len(bands)][1] + 1)) for i in range(ncol)]
    out, block = [], 0
    for v in rng.integers(15, 86, C["practice"]):
        out.append(dict(block=0, phase="practice", practice=1, layout=mats[0], carrier="grey", encoding=encs[0], reference="R0",
                        value=int(v), pattern="full"))
    for im, m in enumerate(mats):
        parts = ([("R0", "R0", list(range(nv)))] + [(r, r, list(range(nv))) for r in al["local_reference"][m]]
                 + [("R0_repeat", "R0", [(im + 2 * j) % nv for j in range(C["repeat_per_encoding"])])])
        for ip, (phase, ref, idx) in enumerate(parts):
            block += 1
            for e in encs:
                # a value's pattern alternates from part to part: whole scale in one, reduced in the next
                # (so with both local references a value has one kind of pattern under R2 and the other under RK)
                items = [dict(carrier="grey", encoding=e, value=values[e][i],
                              pattern=spans[((k if phase == "R0_repeat" else i + ip) + im) % len(spans)]) for k, i in enumerate(idx)]
                rng.shuffle(items)
                out += [dict(block=block, phase=phase, practice=0, layout=m, reference=ref, **it) for it in items]
        cmp_cfg = C.get("compare") if C.get("with_comparisons") else None
        if cmp_cfg:
            D, (lo, hi) = list(cmp_cfg["differences"]), cmp_cfg["mean_band"]
            if im == 0:
                block += 1
                for d in cmp_cfg.get("practice_differences", [30, 15]):
                    v = int(rng2.integers(25, 75 - d + 1))
                    out.append(dict(block=block, phase="practice_compare", practice=1, task="compare", layout=m, carrier="grey",
                                    encoding=encs[0], reference="R0", value=v, value2=v + d, pattern="full"))
            block += 1
            part = []
            for j, e in enumerate(encs):
                for i in range(cmp_cfg["pairs_per_condition"]):
                    d = D[(j + pid + i + im) % len(D)]
                    v = int(rng2.integers(lo, hi - d + 1))
                    part.append(dict(carrier="grey", encoding=e, value=v, value2=v + d, pattern="full"))
            uneq = [it for it in part if it["value"] != it["value2"]]
            sides = [("LEFT", "RIGHT")[(i + im) % 2] for i in range(len(uneq))]
            rng2.shuffle(sides)
            for it, side in zip(uneq, sides):
                it["want"] = side
            out += [dict(block=block, phase="compare", practice=0, task="compare", layout=m, reference="R0", **it) for it in part]
        if ncol:                                                 # colour, while this material is still up
            block += 1
            items = [dict(carrier="colour", encoding=col["encoding"], value=v, pattern=spans[(k + im) % len(spans)]) for k, v in enumerate(cvals)]
            rng2.shuffle(items)
            out += [dict(block=block, phase="colour", practice=0, layout=m, reference="R0", **it) for it in items]
    if col and not ncol:
        block += 1
        n = col["questions"]
        vs = [int(rng2.integers(bands[i % len(bands)][0], bands[i % len(bands)][1] + 1)) for i in range(n)]
        rng2.shuffle(vs)
        out += [dict(block=block, phase="optional_colour", practice=0, layout=mats[-1], carrier="colour", encoding=col["encoding"],
                     reference="R0", value=v, pattern="full") for v in vs]
    order = {m: i + 1 for i, m in enumerate(mats)}
    for i, t in enumerate(out):
        t.setdefault("task", "estimate")
        r = rng2 if t["phase"] in ("colour", "optional_colour") else rng     # colour: its own stream
        t.update(trial=i + 1, panel=0, cell=int(r.integers(ncell)), seed=int(r.integers(1_000_000_000)),
                 material_order=order[t["layout"]])
        if t["task"] == "compare":
            t.update(panel2=0, cell2=0)                           # the two cells are placed when the session is built
    return out


def trials_single(C, pid):
    """One material at a time: the schedule named in the config ("schedule")."""
    return trials_single_revised(C, pid) if C.get("schedule") == "revised" else trials_single_all_refs(C, pid)
