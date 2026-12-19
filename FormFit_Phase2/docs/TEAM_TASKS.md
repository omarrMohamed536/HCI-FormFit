# FormFit – Fair task split (6 members)

Every work package (WP) has an estimated effort in hours. The total is 70 h, so each
member gets 11–12 h. Each member leads two packages and reviews one package led by
someone else (the review column), so nobody carries the whole load.

## Work packages

| WP | Work | Hours | Output |
|---|---|---|---|
| WP1 | Scenario as points and PACT write-up | 4 | `docs/SCENARIO_POINTS.md`, report section 1–2 |
| WP2 | Survey: run, collect 30+ answers, analyse | 6 | results table, report section 3.3 |
| WP3 | Gesture engine: palm, thumbs-up, **fist**, swipe L/R, **swipe down**, crossed arms | 8 | `gestures.py`, `vision_service.py` |
| WP4 | Rep counting and exercise rules, including **harder movements** | 8 | `exercise_rules.py`, `record_templates.py` |
| WP5 | Session state machine and gesture mapping (S01–S12 flow) | 6 | `session.py` |
| WP6 | GUI screens S01–S06 | 6 | `gui_client.py` (first half) |
| WP7 | GUI screens S07–S12 and spoken cues | 6 | `gui_client.py` (second half) |
| WP8 | Bluetooth identification, `--check` diagnostic, context engine | 6 | `bluetooth_service.py`, `context_engine.py` |
| WP9 | Male / female / neutral themes and accessibility (colour + icon + text) | 3 | `THEMES` in `gui_client.py` |
| WP10 | Automated tests and QA (`tests/test_all.py`) | 6 | green test run, bug list |
| WP11 | Usability test with 5 users (gesture success, time to start) | 5 | usability table, report section 4 |
| WP12 | Report, slides, demo video | 6 | final submission |

## Assignment

| Member | Leads | Hours | Reviews |
|---|---|---|---|
| Mohammed Ramadan Gomaa | WP3 gesture engine, WP9 themes | 11 | WP4 |
| Ibrahim Hafez Abdelhady | WP4 rep counting and hard movements, WP1 scenario | 12 | WP3 |
| Ahmed Mohamed Tarek | WP6 GUI S01–S06, WP2 survey | 12 | WP7 |
| Kareem Mohamed | WP7 GUI S07–S12, WP8 Bluetooth and context | 12 | WP6 |
| Omar khaled | WP5 session logic, WP10 tests and QA | 12 | WP8 |
| Osama ahmed | WP11 usability test, WP12 report and demo | 11 | WP2 and WP1 |

Rules for the group:

- A reviewer must run `tests/test_all.py` before approving a change.
- Nobody merges their own change without one review.
- If a package is late by more than a day, tell the group the same day and re-split its hours.
