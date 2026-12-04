"""Run one participant's session (built by study_build.py). No camera is used.

    python human_study\\study_run.py --session human_study\\sessions\\P01
    python human_study\\study_run.py --align --layout A        projects the mounting outline only
Options: --windowed (stimulus in a window on the main monitor: test without the projector),
         --projector-screen N (which non-primary display; default the first),
         --resume (continue after a crash: skips trials already answered),
         --auto (answers itself: test of the flow and the log), --snap DIR (screenshots, with --auto).

Stimulus: full screen on the projector display. Questions and answers: a dark window on the main
monitor (dim text, so it adds little light to the room).
  estimate  "What value is the marked cell?"          type 0-100, Enter
  compare   "Which marked cell represents the larger number?"   Left / Right arrow key
Space starts a block. Esc pauses (then Q quits, any other key continues; the log is saved trial by trial).
F8 marks an incident (something went wrong: a noise, a wrong key, the material moved): the question on
screen gets incident = 1 in the log, and the time is written to <session>\\incidents_<who>.csv.
Log: <session>\\responses_<code>_<time>.csv, one row per trial, written and flushed at once."""
import os, sys, csv, json, argparse, datetime, random

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from PySide6.QtWidgets import QApplication, QWidget, QLabel, QLineEdit, QVBoxLayout
from PySide6.QtGui import QPixmap, QIntValidator, QFont
from PySide6.QtCore import Qt, QTimer, QElapsedTimer, QSize

DARK = "background:#000000; color:#8f8f8f;"
PHASE_TEXT = {
    "practice": "Practice.\n\nA small arrow marks one cell on the wall.\nType the value you think it shows (0 to 100) and press Enter.\nUse the legend on the wall.",
    "R0": "Estimate the marked cell.\nOne legend at the bottom of the wall.",
    "R2": "Estimate the marked cell.\nEach material now also shows its own 0 and 100.",
    "RK": "Estimate the marked cell.\nEach material now also shows its own full legend.",
    "R0_repeat": "Estimate the marked cell.\nAgain only the one legend at the bottom.",
    # the second local reference of a material (both R2 and RK on every material, 4 Dec)
    "R2_second": "Estimate the marked cell.\nThe material now shows only its own 0 and 100.",
    "RK_second": "Estimate the marked cell.\nThe material now shows its own full legend.",
    "white_control": "Estimate the marked cell.\nOne legend at the bottom of the wall.",
    "mini": "Estimate the marked cell.\nUse the legend at the bottom.",
    "compare": "Two cells are marked.\nWhich one shows the higher value?\nPress the LEFT or RIGHT arrow key.",
    "colour": "Now in colour.\nEstimate the marked cell.\nUse the colour legend at the bottom.",
    "optional_colour": "Last part, in colour.\nEstimate the marked cell.\nUse the colour legend at the bottom.",
    "practice_compare": "A second kind of question. Practice.\n\nTwo cells are marked.\nWhich one shows the higher value?\nPress the LEFT or RIGHT arrow key.",
}
LOG = ["participant", "participant_code", "answered_at", "response", "error", "choice_correct", "rt_ms", "abs_error", "incident"]
START_PAGE = ("Welcome.\n\nYour study code:\n\n{code}\n\nPlease note it down.\n"
              "Your answers are stored under this code only.\n\nPress SPACE to continue.")


class Projector(QLabel):
    def __init__(self):
        super().__init__()
        self.setStyleSheet("background:#000000;")
        self.setAlignment(Qt.AlignCenter)
        self.setWindowFlag(Qt.FramelessWindowHint)
        self.setCursor(Qt.BlankCursor)
        self._pix = None

    def put(self, path):
        self._pix = QPixmap(path) if path else None
        self._paint()

    def _paint(self):
        if self._pix is None:
            self.clear()
            return
        # Draw in the display's REAL pixels. With Windows scaling on the projector display (29 Nov:
        # 125 %) the window is 1536 x 864 "logical" pixels on a 1920 x 1080 projector; scaling the
        # image to the logical size would resample it twice and soften the cells and the labels.
        dpr = self.devicePixelRatioF()
        want = QSize(round(self.width() * dpr), round(self.height() * dpr))
        pix = self._pix if self._pix.size() == want else self._pix.scaled(want, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        pix = QPixmap(pix)
        pix.setDevicePixelRatio(dpr)
        self.setPixmap(pix)

    def resizeEvent(self, e):
        self._paint()


class Runner(QWidget):
    def __init__(self, a, proj):
        super().__init__()
        self.a, self.proj = a, proj
        self.session = os.path.abspath(a.session)
        self.meta = json.load(open(os.path.join(self.session, "session.json")))
        self.pid = self.meta["participant"]
        self.code = self.meta.get("code") or ""               # anonymous study code (study_build.py --code auto)
        self.iti = int(self.meta["config"].get("iti_ms", 400))
        cfg = self.meta["config"]                             # the global legend sits above or below the material
        self.where = "top" if cfg["legend_rect"][1] < cfg["wall_rect"][1] else "bottom"
        trials = list(csv.DictReader(open(os.path.join(self.session, "trials.csv"))))
        self.cols = list(trials[0].keys())
        done = set()
        if a.resume:
            for f in sorted(x for x in os.listdir(self.session) if x.startswith("responses_")):
                done |= {r["trial"] for r in csv.DictReader(open(os.path.join(self.session, f)))}
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        who = self.code or f"P{self.pid:02d}"
        self.logf = open(os.path.join(self.session, f"responses_{who}_{stamp}{'_AUTO' if a.auto else ''}.csv"), "w", newline="")
        self.log = csv.writer(self.logf)
        self.log.writerow(self.cols + LOG); self.logf.flush()
        # steps: a message before every block, then its trials
        self.steps, last, wall, before = [], None, None, None
        todo = [t for t in trials if t["trial"] not in done]
        blocks = sorted({int(t["block"]) for t in trials})
        one = "one material" in str(self.meta.get("layout", ""))          # one poster in view at a time
        kinds = {}
        for t in trials:
            kinds.setdefault(t["block"], set()).add("greys" if t["carrier"] == "grey" else "colours")
        for t in todo:
            if t["block"] != last:
                last = t["block"]
                kind = " and ".join(sorted(kinds[t["block"]], reverse=True))
                swap, frame = "", None
                if one and t["layout"] != wall:
                    shown = self.meta["config"].get("material_names", {}).get(t["layout"], t["layout"])
                    f = os.path.join(self.session, "align", f"{t['layout']}.png")
                    frame = f if os.path.exists(f) else None      # the piece's edges, projected while it is put up
                    swap = (f"EXPERIMENTER: put up the material  {shown.upper()}\n"
                            + ("Line its edges up with the white lines on the wall.\n" if frame else "")
                            + "Keep the wall above it free: the legend goes there.\n\n")
                elif wall is not None and t["layout"] != wall:
                    swap = ("EXPERIMENTER: change the wall to the ALL-WHITE wall.\n\n" if t["layout"] == "W"
                            else f"EXPERIMENTER: put the material wall back (layout {t['layout']}).\n\n")
                second = t["phase"] in ("R2", "RK") and before in (("R2", t["layout"]), ("RK", t["layout"]))
                wall, before = t["layout"], (t["phase"], t["layout"])
                phase = PHASE_TEXT[t['phase'] + ("_second" if second else "")].replace('at the bottom', 'at the ' + self.where)
                if one:
                    phase = phase.replace("Each material now", "The material now")
                self.steps.append(("message", f"{swap}Part {blocks.index(int(t['block'])) + 1} of {len(blocks)}  ({kind})\n\n"
                                   f"{phase}\n\nPress SPACE to start.", frame))
            self.steps.append(("trial", t))
        form = f"\n\nPlease fill in the end-of-study form.\nYour study code: {self.code}" if self.code else ""
        self.steps.append(("message", f"Finished. Thank you!{form}\n\n(Experimenter: press Esc to close.)"))
        if self.code and not done:                           # starting page: the participant's code
            txt = os.path.join(HERE, "start_page.txt")       # own wording (e.g. the approved text); {code} is filled in
            page = open(txt, encoding="utf-8").read() if os.path.exists(txt) else START_PAGE
            self.steps.insert(0, ("message", page.replace("{code}", self.code)))
        self.n_trials, self.n_done = len(todo), 0
        self.cur, self.mode, self.paused, self._snapped = None, None, False, set()
        self.incident, self.last_trial = 0, ""
        self.incf = os.path.join(self.session, f"incidents_{who}.csv")
        self.clock = QElapsedTimer()
        self.setWindowTitle("Projection-AR study")
        self.setStyleSheet(DARK)
        lay = QVBoxLayout(self)
        self.text = QLabel(""); self.text.setAlignment(Qt.AlignCenter); self.text.setWordWrap(True)
        self.text.setFont(QFont("Segoe UI", 22))
        self.entry = QLineEdit(); self.entry.setValidator(QIntValidator(0, 100)); self.entry.setMaxLength(3)
        self.entry.setAlignment(Qt.AlignCenter); self.entry.setFont(QFont("Segoe UI", 40)); self.entry.setFixedWidth(220)
        self.entry.setStyleSheet("background:#0a0a0a; color:#a8a8a8; border:1px solid #3a3a3a;")
        self.entry.returnPressed.connect(self.submit_estimate)
        self.status = QLabel(""); self.status.setAlignment(Qt.AlignCenter); self.status.setFont(QFont("Segoe UI", 11))
        self.status.setStyleSheet("color:#4a4a4a;")
        lay.addStretch(2); lay.addWidget(self.text); lay.addSpacing(24); lay.addWidget(self.entry, 0, Qt.AlignHCenter)
        lay.addStretch(2); lay.addWidget(self.status)
        self.resize(900, 560)
        QTimer.singleShot(300, self.advance)

    # ---- flow
    def advance(self):
        if not self.steps:
            return
        kind, item, *more = self.steps.pop(0)
        self.entry.hide()
        if kind == "message":
            self.mode, self.cur = "message", None
            self.proj.put(more[0] if more else None)          # the alignment frame while a material is put up, else black
            self.text.setText(item)
            self.setFocus()
        else:
            self.cur, self.mode = item, item["task"]
            self.incident = 0
            self.proj.put(os.path.join(self.session, item["stimulus"]))
            if self.mode == "estimate":
                self.text.setText("What value is the marked cell?\n(0 to 100, then Enter)")
                self.entry.clear(); self.entry.show(); self.entry.setFocus()
            else:
                self.text.setText("Which marked cell shows the higher value?\n\n←  LEFT          RIGHT  →")
                self.setFocus()
            self.clock.start()
        self.status.setText(f"{self.code or 'participant ' + str(self.pid)}   |   trial {self.n_done + (kind == 'trial')} of {self.n_trials}   |   Esc = pause")
        if self.a.auto:
            QTimer.singleShot(15, self.auto_answer)

    def record(self, response, error="", correct=""):
        t = self.cur
        self.log.writerow([t[c] for c in self.cols] + [self.pid, self.code, datetime.datetime.now().isoformat(timespec="milliseconds"),
                                                       response, error, correct, self.clock.elapsed(),
                                                       abs(error) if error != "" else "", self.incident])
        self.logf.flush(); os.fsync(self.logf.fileno())
        self.last_trial = t["trial"]
        self.n_done += 1
        self.mode = "wait"
        self.proj.put(None)
        self.entry.hide(); self.text.setText("")
        QTimer.singleShot(self.iti if not self.a.auto else 1, self.advance)

    def submit_estimate(self):
        if self.mode != "estimate" or self.paused:
            return
        s = self.entry.text().strip()
        if not s.isdigit() or not 0 <= int(s) <= 100:
            self.entry.clear()
            return
        self.record(int(s), int(s) - int(self.cur["value"]))

    def flag_incident(self):
        """F8: something went wrong. Marks the question on screen and notes the time."""
        on_trial = self.mode in ("estimate", "compare")
        if on_trial:
            self.incident = 1
        new = not os.path.exists(self.incf)
        with open(self.incf, "a", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["time", "trial", "when"])
            w.writerow([datetime.datetime.now().isoformat(timespec="seconds"), self.cur["trial"] if on_trial else self.last_trial,
                        "during this question" if on_trial else "after this question"])
        self.status.setText("Incident noted.   |   Esc = pause")

    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key_F8:
            self.flag_incident()
            return
        if k == Qt.Key_Escape and not self.steps:           # end screen: Esc closes
            self.close(); self.proj.close()
            return
        if k == Qt.Key_Escape and not self.paused:
            self.paused = True
            self.status.setText("PAUSED  -  Q quits (answers so far are saved), any other key continues")
            return
        if self.paused:
            if k == Qt.Key_Q:                                # a second Esc no longer quits by accident
                self.close(); self.proj.close()
                return
            self.paused = False
            self.status.setText("")
            if self.mode == "estimate":
                self.entry.setFocus()
            return
        if self.mode == "message" and k in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter) and self.steps:
            self.advance()
        elif self.mode == "compare" and k in (Qt.Key_Left, Qt.Key_Right):
            choice = "LEFT" if k == Qt.Key_Left else "RIGHT"
            c = self.cur["correct"]
            self.record(choice, "", "" if c == "EQUAL" else int(choice == c))

    def closeEvent(self, e):
        self.logf.close()
        self.proj.close()

    # ---- self-test
    def auto_answer(self):
        if self.a.snap and self.mode in ("message", "estimate", "compare") and self.mode not in self._snapped:
            self._snapped.add(self.mode)
            self.grab().save(os.path.join(self.a.snap, f"response_{self.mode}.png"))
            self.proj.grab().save(os.path.join(self.a.snap, f"projector_{self.mode}.png"))
        if self.mode == "message":
            if self.steps:
                self.advance()
            else:
                self.close(); QApplication.instance().quit()
        elif self.mode == "estimate":
            if self.n_done == 4:                              # self-test of the incident flag: one flagged question
                self.flag_incident()
            self.entry.setText(str(random.randint(0, 100))); self.submit_estimate()
        elif self.mode == "compare":
            choice = random.choice(["LEFT", "RIGHT"]); c = self.cur["correct"]
            self.record(choice, "", "" if c == "EQUAL" else int(choice == c))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--session"); ap.add_argument("--align", action="store_true"); ap.add_argument("--layout", default="A")
    ap.add_argument("--material", help="with --align: the alignment frame of this material (its measured edges, from walls\\wall_M_<name>.npz)")
    ap.add_argument("--config", default=os.path.join(HERE, "study_config.json"))
    ap.add_argument("--windowed", action="store_true"); ap.add_argument("--projector-screen", type=int, default=0)
    ap.add_argument("--resume", action="store_true"); ap.add_argument("--auto", action="store_true"); ap.add_argument("--snap")
    a = ap.parse_args()
    app = QApplication(sys.argv)
    proj = Projector()
    primary = app.primaryScreen()
    others = [s for s in app.screens() if s is not primary and s.name() != primary.name()]
    if a.windowed or a.auto:
        proj.resize(960, 540); proj.setWindowTitle("projector (test window)"); proj.show()
    else:
        if not others:
            print("No second display found: connect the projector as an extended display, or use --windowed.")
            return 1
        scr = others[min(a.projector_screen, len(others) - 1)]
        proj.setGeometry(scr.geometry()); proj.show(); proj.windowHandle().setScreen(scr); proj.showFullScreen()
    if a.align:
        import cv2
        import study_core as S
        C = json.load(open(a.config))
        tmp = os.path.join(HERE, "walls", f"alignment_{a.layout}.png")
        os.makedirs(os.path.dirname(tmp), exist_ok=True)
        if a.material:
            import numpy as np
            meta = json.loads(str(np.load(os.path.join(HERE, "walls", f"wall_M_{a.material}.npz"))["meta"]))
            tmp = os.path.join(HERE, "walls", f"alignment_{a.material}.png")
            pic = S.frame_image(C, S.geometry(C, meta.get("wall_rect")), meta, C.get("material_names", {}).get(a.material, a.material))
        else:
            pic = S.outline(C, S.geometry(C), C.get("layouts", {}).get(a.layout, [a.layout]))
        cv2.imwrite(tmp, cv2.cvtColor(pic, cv2.COLOR_RGB2BGR))
        proj.put(tmp)
        w = QLabel(f"Alignment frame for {a.material or 'wall layout ' + a.layout} is on the projector.\nClose this window to end.")
        w.setStyleSheet(DARK); w.setAlignment(Qt.AlignCenter); w.resize(620, 200)
        w.setAttribute(Qt.WA_DeleteOnClose); w.destroyed.connect(app.quit); w.show()
        app._keep = w
        return app.exec()
    if a.snap:
        os.makedirs(a.snap, exist_ok=True)
    r = Runner(a, proj)
    if a.windowed or a.auto:
        g = primary.availableGeometry()
        r.move(g.x() + (g.width() - r.width()) // 2, g.y() + (g.height() - r.height()) // 2)
        r.show()
    else:                                                  # the whole main monitor black: least stray light
        r.setGeometry(primary.geometry()); r.show(); r.windowHandle().setScreen(primary); r.showFullScreen()
        r.raise_(); r.activateWindow()
    app._keep = r
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
