# Projection-AR pilot study software

Software for a small pilot study on reading projected data.

A heat map with values from 0 to 100 is projected onto a physical material. A small arrow marks
one cell. The participant types the value they think the cell shows. The study asks two things:

- If the same value is projected onto different materials, do people still read it as the same number?
- Do a surface-relative encoding and local reference marks reduce the mismatch?

The projection covers about one poster, so the materials are shown one at a time. A band of white
stays above the material and carries the global legend, at the top of the projection.

## Status (29 November 2026)

- The session follows the pilot plan as revised on 29 November.
- It passes an automatic self-test, in which the software answers every question itself.
- No person has run a full session yet.
- Four materials have real calibration data: white poster, blue, red and green poster.
  White canvas and pine are **stand-ins** (placeholders, not measurements) until they are captured.
- Nothing here is a result. No participant data is in this repository.

## Try it

Python 3.11 with `numpy`, `opencv-python` and `PySide6`
(tested with numpy 1.26, OpenCV 4.11, PySide6 6.11 on Windows).
Use OpenCV 4: OpenCV 5 draws the number labels of the legends in another font. The questions
and every colour sent to the projector are the same in both.

```
pip install -r requirements.txt
python human_study/study_build.py --single --virtual --participant 1
python human_study/study_run.py --session human_study/sessions/P01 --windowed
```

- `study_build.py` makes one participant's session: the list of questions, every image that will
  be projected, and a short design report (`design_report.md` in the session folder).
- `--virtual` uses the stand-in models, so all six materials are available.
  Without it, add `--materials white blue red green` to build from the real captures only.
- `study_run.py --windowed` shows the projector image in a window, so no projector is needed.
  Without `--windowed` the image goes full screen to the second display (the projector) and the
  question window fills the main monitor.
- `study_run.py --session <folder> --auto` is the self-test: it answers every question at random
  and writes a log marked `_AUTO`.
- `python human_study/study_collect.py --all` gathers the answers of all sessions into
  `human_study/sheet/` (`answers.csv`, `participants.csv`, `summary.csv`).

Keys while running: **Space** starts a part, **Enter** sends an answer, **Esc** pauses
(then **Q** quits, any other key continues), **F8** marks an incident.

## The session

Grey heat maps on every material: six materials, 28 questions each, 168 in all, plus 3 practice
questions. The session ends with a short colour part of 12 questions.

| Part | What is on the wall | Questions |
|---|---|---|
| 1 | Global legend only (R0) | 12 |
| 2 | Global legend plus a local reference on the material: its 0 and 100 (R2) or a full local legend (RK) | 12 |
| 3 | Global legend only again (R0 repeat) | 4 |

- **Two encodings.** E1 uses one lightness scale for every material, over the range that all
  materials can show. E2 uses each material's own range from its darkest to its brightest level.
  Parts 1 and 2 have six questions per encoding. The two encodings come one after the other.
- **Target values.** Per encoding there are six target values: two low (10 to 35), two middle
  (40 to 65), two high (70 to 92). The same values are used on every material and in parts 1
  and 2, so answers can be compared value by value. Part 3 repeats two of them per encoding.
- **Patterns.** Every question has a new smooth pattern. The marked cell is the cell whose value
  in that pattern is already closest to the target, so it fits its neighbours. Half of the
  patterns span the whole scale; half are squeezed into 15 to 85, so that no cell shows the ends
  of the scale.
- **No feedback** is given, also not after the practice questions.

### Who gets what

| Participants | R2 (0 and 100) | RK (full legend) | Encoding order |
|---|---|---|---|
| 1, 5 | white poster, pine, red | canvas, blue, green | E1 then E2 |
| 2, 6 | canvas, blue, green | white poster, pine, red | E2 then E1 |
| 3, 7 | white poster, pine, red | canvas, blue, green | E2 then E1 |
| 4, 8 | canvas, blue, green | white poster, pine, red | E1 then E2 |

The order of the materials rotates with the participant number. `allocation()` in
`study_core.py` holds these rules; the session's `design_report.md` lists them for the participant.

### The colour part and one option

- **Colour part (last part of the session).** 12 questions with the Viridis colour map and the
  global legend, on the material that is up last. The colour map is sent unchanged. Its rows carry
  the part name `optional_colour`, so they stay apart from the grey questions.
  `--no-colour-block` leaves it out.
- **`--with-comparisons`** (off by default) adds a development test after every material: two
  cells are marked and the participant picks the one with the higher value.

## What is saved

One row per question, written at once, in the session folder (`responses_<code>_<time>.csv`):
study code, question and part number, material and its place in the order, encoding, reference,
true value, answer, signed and absolute error, response time, row and column of the marked cell,
pattern seed, the calibration the image was computed from, and an incident flag.

`start_participant.bat` draws an anonymous study code (three consonants and three digits, at
random) and shows it on the starting page. Answers are stored under the code only. The
`sessions` folder is ignored by git, so answers stay on the computer that ran the study.

## Files

| File | What it does |
|---|---|
| `human_study/study_core.py` | Wall layout, encodings, the list of questions, drawing of the images |
| `human_study/study_model.py` | Colour maths and the lookup in a wall model |
| `human_study/study_build.py` | Builds one participant's session |
| `human_study/study_run.py` | Runs a session and logs the answers |
| `human_study/study_collect.py` | Gathers all answers into one table |
| `human_study/study_config_single.json` | All settings of the pilot |
| `human_study/study_config.json` | Settings of the first design (six materials on one wall), kept for reference |
| `human_study/walls/` | Wall models: what the camera sees for any projector colour, per cell |
| `human_study/*.bat` | Start files for the lab PC (Windows, fixed Python path) |

### Wall models

A wall model says, for every cell and for the legend area, which colour the camera sees for any
colour the projector sends. The encodings are computed from it.

- `wall_M_white.npz`, `wall_M_blue.npz`, `wall_M_red.npz`, `wall_M_green.npz`: from camera
  captures of 28 November 2026, room dark. The legend area comes from the white poster's capture.
- `wall_M_<material>_virtual.npz`: stand-ins made from posters measured one at a time on
  12 November. Canvas is the white poster made 6 % darker, pine the white poster made 30 %
  darker. These two are placeholders.

Making a wall model from a new capture needs the lab's calibration software, which is not part
of this repository.

## Choices made while implementing the plan

The plan leaves these open. They are set in `study_config_single.json` and can be changed there.

- The reduced pattern range is 15 to 85. If the target lies outside, the range is widened just
  enough to hold it.
- The colour part uses the unchanged Viridis map and runs on the last material of the session.
  The order of materials rotates, so different participants do it on different materials.
- Each of the twelve target values is asked 14 times in a session (six materials, parts 1 and 2,
  plus repeats). People may start to recognise them.
- If the common lightness range is too narrow to use, the builder sends the legend area's own
  range instead and materials clip. Those rows are labelled E0, not E1.

## Limits

- Lightness is computed from a camera, not from a colour-measuring instrument.
- The session has not been run with the white band in place on the wall.
- Timing is not measured yet. Earlier checks took 7 to 8 seconds per question.
