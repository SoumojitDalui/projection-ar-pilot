"""One table with every question and its answer, for a spreadsheet (Excel, or Google Sheets: File > Import).

    python human_study\\study_collect.py [--all] [--out human_study\\sheet]

Default: the sessions listed in sessions\\participants.csv (people who got a study code).
--all:   every session that has answers (also the single-poster checks and sessions without a code).
Self-test files (_AUTO) are never included. The answer files in the session folders stay the record;
this only gathers them. A resumed session has several answer files: they are joined, and if a question
was answered twice the later answer counts.

Writes <out>\\answers.csv       one row per question and person (question, what was shown, the answer, the signed and
                               absolute error, time, position of the marked cell, pattern seed, calibration, incident)
       <out>\\participants.csv  code, number, session, time, questions answered / total
       <out>\\summary.csv       mean error per material, part, heat map, encoding and reference (estimates, no practice;
                               the repeat part and the optional colour part are separate rows)
       <out>\\comparisons.csv   question 2: share of correct choices per material, heat map, encoding and difference"""
import os, csv, glob, argparse, statistics

HERE = os.path.dirname(os.path.abspath(__file__))
QUESTION = {"estimate": "What value is the marked cell? (0 to 100)",
            "compare": "Which marked cell shows the higher value? (LEFT or RIGHT)"}
ANSWERS = ["code", "number", "session", "question_no", "part", "practice", "question", "material", "material_class",
           "heat_map", "encoding", "reference", "phase", "shown_value", "answer", "error", "abs_error",
           "material2", "shown_value2", "right_choice", "choice_correct", "seconds", "answered_at",
           "stimulus_image", "lighting", "wall", "material_order", "target_row", "target_col", "pattern",
           "pattern_seed", "calibration_id", "incident"]


def session_rows(d):
    """Answers of one session folder: {question_no: row}; later files (a resumed session) replace earlier ones."""
    got = {}
    for f in sorted(glob.glob(os.path.join(d, "responses_*.csv"))):
        if "_AUTO" in os.path.basename(f):
            continue
        for r in csv.DictReader(open(f, newline="")):
            got[int(r["trial"])] = r
    return got


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true", help="also sessions without a study code (single-poster checks)")
    ap.add_argument("--out", default=os.path.join(HERE, "sheet"))
    a = ap.parse_args()
    ses = os.path.join(HERE, "sessions")
    reg = os.path.join(ses, "participants.csv")
    people = list(csv.DictReader(open(reg, newline=""))) if os.path.exists(reg) else []
    known = {p["session"]: p for p in people}
    folders = [p["session"] for p in people]
    if a.all:
        folders += sorted(os.path.basename(d) for d in glob.glob(os.path.join(ses, "*"))
                          if os.path.isdir(d) and os.path.basename(d) not in known)
    os.makedirs(a.out, exist_ok=True)
    rows, who = [], []
    for name in folders:
        d = os.path.join(ses, name)
        got = session_rows(d) if os.path.isdir(d) else {}
        tr = os.path.join(d, "trials.csv")
        total = sum(1 for _ in csv.DictReader(open(tr, newline=""))) if os.path.exists(tr) else 0
        p = known.get(name, {})
        if not got and not p:
            continue
        first = next(iter(got.values()), {})
        code = p.get("code") or first.get("participant_code") or (f"P{int(first['participant']):02d}" if first else "")
        who.append([code, p.get("number") or first.get("participant", ""), p.get("design", ""), name, p.get("created", ""),
                    total, len(got), "yes" if total and len(got) >= total else "no"])
        for k in sorted(got):
            r = got[k]
            est = r["task"] == "estimate"
            rows.append({"code": code, "number": r["participant"], "session": name, "question_no": k, "part": r["block"],
                         "practice": "yes" if r["practice"] == "1" else "no", "question": QUESTION.get(r["task"], r["task"]),
                         "material": r["material"], "material_class": r["material_class"], "heat_map": r["carrier"],
                         "encoding": r["encoding"], "reference": r["reference"], "phase": r["phase"],
                         "shown_value": r["value"], "answer": r["response"], "error": r["error"],
                         "abs_error": abs(int(r["error"])) if est and r["error"] not in ("", None) else "",
                         "material2": r["material2"], "shown_value2": r["value2"], "right_choice": r["correct"],
                         "choice_correct": r["choice_correct"], "seconds": round(int(r["rt_ms"]) / 1000, 1),
                         "answered_at": r["answered_at"], "stimulus_image": f"{name}/{r['stimulus']}",
                         "lighting": r["lighting"], "wall": r["wall_kind"],
                         "material_order": r.get("material_order", ""), "target_row": r.get("target_row", ""),
                         "target_col": r.get("target_col", ""), "pattern": r.get("pattern", ""), "pattern_seed": r.get("seed", ""),
                         "calibration_id": r.get("calibration_id", ""), "incident": r.get("incident", "")})
    with open(os.path.join(a.out, "answers.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, ANSWERS); w.writeheader(); w.writerows(rows)
    with open(os.path.join(a.out, "participants.csv"), "w", newline="") as f:
        csv.writer(f).writerows([["code", "number", "design", "session", "created", "questions", "answered", "finished"]] + who)
    groups = {}
    for r in rows:
        if r["practice"] == "no" and r["abs_error"] != "":
            groups.setdefault((r["material"], r["material_class"], r["phase"], r["heat_map"], r["encoding"], r["reference"]), []).append(r)
    out = [["material", "material_class", "part", "heat_map", "encoding", "reference", "people", "answers",
            "mean_abs_error", "median_abs_error", "mean_signed_error", "largest_error"]]
    for key in sorted(groups):
        g = groups[key]
        e = [int(r["error"]) for r in g]
        ab = [abs(x) for x in e]
        out.append(list(key) + [len({r["code"] for r in g}), len(g), round(statistics.mean(ab), 1), statistics.median(ab),
                                round(statistics.mean(e), 1), max(ab)])
    with open(os.path.join(a.out, "summary.csv"), "w", newline="") as f:
        csv.writer(f).writerows(out)
    # question 2: share of correct choices per size of the difference; for equal values the share of LEFT
    cg = {}
    for r in rows:
        if r["practice"] == "no" and r["right_choice"] != "" and r["shown_value2"] != "":
            d = abs(int(r["shown_value"]) - int(r["shown_value2"]))
            cg.setdefault((r["material"], r["material_class"], r["heat_map"], r["encoding"], d), []).append(r)
    cmp_out = [["material", "material_class", "heat_map", "encoding", "difference", "people", "answers", "share_correct", "share_left_when_equal"]]
    for key in sorted(cg):
        g = cg[key]
        cmp_out.append(list(key) + [len({r["code"] for r in g}), len(g),
                                    "" if key[4] == 0 else round(sum(int(r["choice_correct"]) for r in g) / len(g), 2),
                                    round(sum(r["answer"] == "LEFT" for r in g) / len(g), 2) if key[4] == 0 else ""])
    with open(os.path.join(a.out, "comparisons.csv"), "w", newline="") as f:
        csv.writer(f).writerows(cmp_out)
    print(f"{a.out}: answers.csv {len(rows)} rows from {len(who)} sessions"
          f"{' (all sessions with answers, also single-poster checks)' if a.all else ' (people with a study code)'}; "
          f"summary.csv {len(out) - 1} rows; participants.csv {len(who)} rows")


if __name__ == "__main__":
    main()
