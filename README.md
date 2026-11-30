# Projection-AR pilot study software

Software for a small pilot study on reading projected data.

A heat map with values from 0 to 100 is projected onto a physical material. A small arrow marks
one cell. The participant types the value they think the cell shows. The study asks two things:

- If the same value is projected onto different materials, do people still read it as the same number?
- Do a surface-relative encoding and local reference marks reduce the mismatch?

The projection covers about one poster, so the materials are shown one at a time. The heat map is
projected on the material. The global legend is projected on the bare wall above it, at the top
of the projection.

## Status (30 November 2026)

- All six materials have real calibration data, captured on 29 and 30 November with the room
  dark: white poster, white canvas, pine board, blue, red and green poster.
- The session passes an automatic self-test, in which the software answers every question itself.
- For every material one session image was projected and photographed: the cells are on the
  material and the legend is on the wall.
- No person has run a full session yet.
- Nothing here is a result. No participant data is in this repository.

## Try it

Python 3.11 with `numpy`, `opencv-python` and `PySide6`
(tested with numpy 1.26, OpenCV 4.11, PySide6 6.11 on Windows).
Use OpenCV 4: OpenCV 5 draws the number labels of the legends in another font. The questions
and every colour sent to the projector are the same in both.

```
pip install -r requirements.txt
python human_study/study_build.py --single --participant 1
python human_study/study_run.py --session human_study/sessions/P01 --windowed
```

- `study_build.py` makes one participant's session: the list of questions, every image that will
  be projected, and a short design report (`design_report.md` in the session folder).
- `--materials white blue` builds from some of the materials only.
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

Grey heat maps on every material: six materials, 14 questions each, 84 in all, plus 3 practice
questions. Each material's turn ends with 3 colour questions, 18 in all. That is 105 questions.

| Part | What is on the wall | Questions |
|---|---|---|
| 1 | Global legend only (R0) | 6 |
| 2 | Global legend plus a local reference on the material: its 0 and 100 (R2) or a full local legend (RK) | 6 |
| 3 | Global legend only again (R0 repeat) | 2 |
| 4 | Colour: Viridis heat map, global legend only | 3 |

- **Two encodings.** E1 uses one lightness scale for every material, over the range that all
  materials can show. E2 uses each material's own range from its darkest to its brightest level.
  Parts 1 and 2 have three questions per encoding. The two encodings come one after the other.
- **Target values.** Per encoding there are three target values: one low (10 to 35), one middle
  (40 to 65), one high (70 to 92). The same values are used on every material and in parts 1
  and 2, so answers can be compared value by value. Part 3 repeats one of them per encoding.
- **Longer version.** `"targets_per_band": 2` and `"repeat_per_encoding": 2` in
  `study_config_single.json` give two values per band: 28 grey questions per material, 168 grey
  questions, 189 in all.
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

### The colour questions and one option

- **Colour (last part of every material's turn).** 3 questions with the Viridis colour map and the
  global legend: one low, one middle and one high value, the same three values on every material.
  The colour map is sent unchanged. Their rows carry the part name `colour`, so they stay apart
  from the grey questions. `--no-colour-block` leaves them out. `"per_material": 0` in the config's
  `colour_block` gives the earlier version: one block of 12 on the last material.
- **`--with-comparisons`** (off by default) adds a development test after every material: two
  cells are marked and the participant picks the one with the higher value.

## Where each material goes

Each material was captured once, where it stands or hangs in front of the wall. Its wall model
keeps two things from that capture besides the colours:

- **The heat-map rectangle.** The largest upright rectangle of projector pixels that lies on the
  piece, 34 pixels inside its edges. The four posters share one rectangle. The pine board and the
  canvas are smaller and have their own, so their cells are smaller.
- **The piece's edges.** While a material is put up, the projector shows white lines where its
  left, top and right edges were at capture. A piece lined up with them needs no new capture.
  `python human_study/study_run.py --align --material red --config human_study/study_config_single.json`
  shows one material's lines outside a session.

The projector must not be moved: the lines move with it and cannot show that. A material that was
never captured needs one capture before it can be used.

## What is saved

One row per question, written at once, in the session folder (`responses_<code>_<time>.csv`):
study code, question and part number, material and its place in the order, encoding, reference,
true value, answer, signed and absolute error, response time, row and column of the marked cell,
pattern seed, the calibration the image was computed from, and an incident flag.

`start_study.bat` is the main start file, for a real participant. It draws an anonymous study
code (three consonants and three digits, at random) and shows it on the starting page. Answers are stored under the code only. The
`sessions` folder is ignored by git, so answers stay on the computer that ran the study.

`start_test.bat` is the test start file. It starts a trial run under the code TEST-001, takes no
participant number and is left out when the answers are gathered. Without a projector as second
display it shows the heat map in a window.

## Files

| File | What it does |
|---|---|
| `human_study/study_core.py` | Layout, encodings, the list of questions, drawing of the images |
| `human_study/study_model.py` | Colour maths and the lookup in a wall model |
| `human_study/study_build.py` | Builds one participant's session |
| `human_study/study_run.py` | Runs a session and logs the answers |
| `human_study/study_collect.py` | Gathers all answers into one table |
| `human_study/study_config_single.json` | All settings of the pilot |
| `human_study/study_config.json` | Settings of the first design (six materials on one wall), kept for reference |
| `human_study/walls/` | Wall models: what the camera sees for any projector colour, per cell |
| `human_study/start_study.bat`, `start_test.bat` | The two start files (Windows). They use the lab PC's Python if it is there, otherwise `python` |
| `human_study/*.bat` (others) | Helpers for the lab PC (Windows, fixed Python path) |

### Wall models

A wall model says, for every cell and for the legend area, which colour the camera sees for any
colour the projector sends. The encodings are computed from it.

- `wall_M_<material>.npz`: from camera captures of 29 and 30 November 2026, room dark. The legend
  area is the bare wall above the piece, in the same capture. The projector's brightness curve is
  also taken from the wall, because a curve fitted through a red poster is wrong.
- `wall_M_<material>_virtual.npz`: stand-ins from before the materials were captured. They are
  placeholders, used only with `--virtual`.

Lightness ranges of the six materials, with the wall's white in the legend area as 100:

| Material | Own range |
|---|---|
| White canvas | 0.0 to 99.8 |
| White poster | 0.5 to 94.1 |
| Red poster | 0.0 to 57.6 |
| Blue poster | 0.0 to 56.2 |
| Pine board | 0.0 to 50.3 |
| Green poster | 0.0 to 47.1 |

The range all six can show, used by E1, is 0.5 to 47.1. These numbers come from the camera.

Making a wall model from a new capture needs the lab's calibration software, which is not part
of this repository.

## Choices made while implementing the plan

The plan leaves these open. They are set in `study_config_single.json` and can be changed there.

- The reduced pattern range is 15 to 85. If the target lies outside, the range is widened just
  enough to hold it.
- The colour questions use the unchanged Viridis map. Every participant answers them on all six
  materials, so colour can be compared across materials within a person.
- Each of the six target values is asked 14 times in a session (six materials, parts 1 and 2,
  plus repeats). People may start to recognise them.
- If the common lightness range is too narrow to use, the builder sends the legend area's own
  range instead and materials clip. Those rows are labelled E0, not E1.
- The heat map stays 34 projector pixels inside a piece's edges, because the four posters, hung
  by hand at the same marks, ended up as much as 28 pixels apart.

## Limits

- Lightness is computed from a camera, not from a colour-measuring instrument.
- The captures were taken in the dark. The session has to run in the dark as well.
- The pine board and the canvas have not been put back and checked since their capture. The
  alignment lines were checked on one material.
- Timing is not measured yet. Earlier checks took 7 to 8 seconds per question.
