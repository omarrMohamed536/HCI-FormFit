# FormFit – Scenario as points

Source: Phase I report, section 1.4 (Omar's workout). Each point names the screen (S01–S12)
and the gesture that causes it, so the scenario can be checked against the build.

## Omar's session (persona: Omar, 21, university student, trains 4 days a week at home)

1. Omar places the laptop 2–2.5 m away on a shelf and opens FormFit.
2. **S01 Welcome** shows "Better form. No touch." and asks for an open palm.
3. He holds an open palm for 2 s → the progress ring fills → **S02**.
4. **S02 Camera setup**: a body outline asks him to step back until head-to-shoes fits.
5. The skeleton and the "Full body in view" tag confirm he is detected.
6. He holds an open palm for 2 s → **S03 Equipment scan**.
7. FormFit finds two dumbbells, tags them **DB-01** and **DB-02**.
8. He holds a thumbs-up (or a closed fist) for 2 s → equipment = dumbbells.
9. **S04 Suggested exercises**: three cards, Goblet squat in focus and recommended.
10. He swipes right to see Shoulder press, then swipes back.
11. **Back** (new): he swipes his open palm **down** → returns to S03 if needed.
12. He holds a thumbs-up (or fist) for 2 s on Goblet squat → **S05 Preview**.
13. **S05**: the demonstration plays; target is 2 sets × 10 reps by default.
14. He confirms with thumbs-up / fist for 2 s → **S06 Position check**.
15. A 3-2-1 countdown runs while body pose and DB-01 are locked.
16. **S07 Live coaching**: he holds DB-01 at the chest and squats; counter shows 06/10.
17. "Strong and steady" is shown as positive feedback.
18. On rep 7 his knees move inward → **S08** shows an amber cue "Keep your knees in line with your toes" with arrows, spoken aloud.
19. He corrects the movement → the cue clears → back to **S07**.
20. He steps out of the guide → **S09 Tracking interrupted**: reps pause at 07/10, "Step back into view", DB-01 identity kept.
21. He steps back → 3-2-1 countdown → the set resumes at 07/10.
22. If his phone rings, he holds an open palm for 2 s → **S10 Paused**; the count is kept.
23. At 10/10 → **S11 Rest**: 45 s countdown and one tip ("knee alignment improved after the cue").
24. Thumbs-up / fist for 2 s → set 2 starts.
25. At the end → **S12 Session summary**: 2 sets, 20 reps, total time 04:32.
26. To finish he crosses his arms for 2 s, then confirms again (two-step finish).
27. He never touches the keyboard, mouse or screen.

## Gesture vocabulary after this change

| Command | Gesture | Where |
|---|---|---|
| Start / pause / cancel | open palm held 2 s | S01–S03, S05–S10 |
| **Back** (new, fast) | open palm swiped **down** | S04, S05 |
| Browse | swipe left / right | S04, S05 (and S01 picker) |
| Confirm / **Enter** | thumbs-up held 2 s **or closed fist held 2 s** | S03–S05, S10–S12 |
| Finish | crossed arms 2 s, then again | S10–S12 |

## Rules that the scenario depends on

- Reps count only while the body is tracked (S07/S08). Lost tracking pauses the set (S09).
- Only the pause gesture is active during a workout (S07–S09).
- A command fires once per hold; the user must release before the next.
- Coaching is spoken only for the identified user if their profile has voice on.
