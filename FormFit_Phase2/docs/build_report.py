"""Build the Phase II report inside the course template.

python docs/build_report.py --template <Phase II template.docx> --design <folder with Figma PNGs>
                            --out <output.docx>
The Figma folder is optional (grey placeholders are drawn when it is missing).
"""
import argparse
import glob
import io
import sys
from copy import deepcopy
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "screenshots"
TEAL = RGBColor(0x0F, 0x5F, 0x5A)

TEAM = [("247403", "Ibrahim Hafez Abdelhady"), ("247247", "Mohammed Ramadan Gomaa"),
        ("225119", "Ahmed Mohamed Tarek"), ("247639", "Kareem Mohamed Salem")]


# ------------------------------------------------------------------ helpers
def set_cell(cell, txt, bold=False, size=10):
    cell.text = ""
    p = cell.paragraphs[0]
    r = p.add_run(txt)
    r.bold = bold
    r.font.size = Pt(size)


def shade(cell, fill):
    pr = cell._tc.get_or_add_tcPr()
    sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear")
    sh.set(qn("w:color"), "auto")
    sh.set(qn("w:fill"), fill)
    pr.append(sh)


class Report:
    def __init__(self, doc, design_dir):
        self.d = doc
        self.design = Path(design_dir) if design_dir else None
        self.fig = 0
        st = doc.styles["Normal"]
        st.font.size = Pt(10.5)

    def h1(self, t):
        p = self.d.add_paragraph(t, style="Heading 1")
        return p

    def h2(self, t):
        return self.d.add_paragraph(t, style="Heading 2")

    def p(self, t, bold_lead=None, italic=False):
        para = self.d.add_paragraph()
        if bold_lead:
            r = para.add_run(bold_lead)
            r.bold = True
        r = para.add_run(t)
        r.italic = italic
        para.paragraph_format.space_after = Pt(6)
        return para

    def bullets(self, items):
        for it in items:
            para = self.d.add_paragraph(style="List Paragraph")
            para.paragraph_format.left_indent = Inches(0.3)
            para.paragraph_format.first_line_indent = Inches(-0.18)
            para.paragraph_format.space_after = Pt(2)
            if isinstance(it, tuple):
                r = para.add_run("•  " + it[0])
                r.bold = True
                para.add_run(it[1])
            else:
                para.add_run("•  " + it)

    def table(self, headers, rows, widths, size=9.5):
        t = self.d.add_table(rows=1, cols=len(headers))
        t.style = self.d.styles["Table Grid"] if "Table Grid" in [s.name for s in self.d.styles] else None
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        for c, h in zip(t.rows[0].cells, headers):
            set_cell(c, h, True, size)
            shade(c, "D9EFEC")
        for row in rows:
            cells = t.add_row().cells
            for c, v in zip(cells, row):
                set_cell(c, str(v), False, size)
        for col, w in zip(t.columns, widths):
            col.width = Inches(w)
        for row in t.rows:
            for c, w in zip(row.cells, widths):
                c.width = Inches(w)
            tr = row._tr.get_or_add_trPr()
            tr.append(OxmlElement("w:cantSplit"))
        hdr = t.rows[0]._tr.get_or_add_trPr()
        hdr.append(OxmlElement("w:tblHeader"))
        self._borders(t)
        self.d.add_paragraph().paragraph_format.space_after = Pt(2)
        return t

    def _borders(self, t):
        tblPr = t._tbl.tblPr
        b = OxmlElement("w:tblBorders")
        for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
            e = OxmlElement("w:" + side)
            e.set(qn("w:val"), "single")
            e.set(qn("w:sz"), "4")
            e.set(qn("w:color"), "A6A6A6")
            b.append(e)
        tblPr.append(b)

    def code(self, text):
        for line in text.strip("\n").split("\n"):
            para = self.d.add_paragraph()
            para.paragraph_format.space_after = Pt(0)
            para.paragraph_format.left_indent = Inches(0.2)
            r = para.add_run(line if line else " ")
            r.font.name = "Consolas"
            r._element.rPr.rFonts.set(qn("w:eastAsia"), "Consolas")
            r.font.size = Pt(8.5)
            pPr = para._p.get_or_add_pPr()
            sh = OxmlElement("w:shd")
            sh.set(qn("w:val"), "clear")
            sh.set(qn("w:fill"), "F2F4F5")
            pPr.append(sh)
        self.d.add_paragraph().paragraph_format.space_after = Pt(2)

    def caption(self, t):
        self.fig += 1
        para = self.d.add_paragraph()
        para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = para.add_run(f"Figure {self.fig}. {t}")
        r.italic = True
        r.font.size = Pt(9)
        para.paragraph_format.space_after = Pt(8)

    def image(self, path, width=6.3, cap=None):
        para = self.d.add_paragraph()
        para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        para.paragraph_format.keep_with_next = True
        para.add_run().add_picture(str(path), width=Inches(width))
        if cap:
            self.caption(cap)

    def figma(self, number):
        if self.design:
            hits = sorted(glob.glob(str(self.design / f"{number:02d}*.png")))
            if hits:
                return hits[0]
        return placeholder(number)

    def pair(self, n, shot, cap):
        """Figma frame next to the implemented screen."""
        t = self.d.add_table(rows=2, cols=2)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        for c, label in zip(t.rows[0].cells, (f"Figma frame {n:02d}", "Implemented (gui_client.py)")):
            set_cell(c, label, True, 9)
            c.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        for c, img in zip(t.rows[1].cells, (self.figma(n), SHOTS / f"{shot}.png")):
            c.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
            c.paragraphs[0].add_run().add_picture(img if hasattr(img, "read") else str(img), width=Inches(3.05))
        for row in t.rows:
            row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        self.caption(cap)

    def page_break(self):
        self.d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def placeholder(n):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (1440, 900), (220, 224, 228))
    ImageDraw.Draw(im).text((600, 430), f"Figma frame {n:02d}", fill=(80, 80, 80))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    buf.seek(0)
    return buf


# ------------------------------------------------------------------ form page
def fill_form(doc):
    t0, t1 = doc.tables[0], doc.tables[1]
    set_cell(t0.rows[0].cells[1], "FormFit: AI Gym Posture Coach with Touchless Gesture Control", False, 10)
    while len(t1.rows) - 1 < len(TEAM):
        t1._tbl.append(deepcopy(t1.rows[-1]._tr))
    for row, (sid, name) in zip(t1.rows[1:], TEAM):
        set_cell(row.cells[0], sid, False, 10)
        set_cell(row.cells[1], name, False, 10)


# ------------------------------------------------------------------ content
def write(r):
    d = r.d
    r.page_break()
    title = d.add_paragraph()
    run = title.add_run("FormFit — Phase II Report")
    run.bold = True
    run.font.size = Pt(22)
    run.font.color.rgb = TEAL
    r.p("Touchless workout coach: MediaPipe skeleton tracking, DollarPy movement classification, "
        "Bluetooth user identification, socket-based architecture and context-dependent content. "
        "HCI CS484, Fall 2026.")
    r.table(["Graded item", "Marks", "Where in this report"], [
        ["Scenario", "1", "Section 1"],
        ["PACT Analysis", "1", "Section 2"],
        ["Survey & Critical Analysis", "1", "Section 3"],
        ["Implementation of Figma Interface", "1", "Section 4 (Figures 1–7)"],
        ["MediaPipe skeleton + DollarPy classification", "1", "Section 5"],
        ["Bluetooth user ID and discovery", "1", "Section 6"],
        ["Socket programming between parts", "1", "Section 7"],
        ["Load different content based on context", "2", "Section 8 (Figures 10–13)"],
    ], [3.3, 0.7, 2.4])
    r.p("Important note on evidence. The code was run end to end (Section 9): real MediaPipe Holistic on a "
        "recorded clip, and a complete simulated session over sockets. The screenshots in this report are "
        "produced by the real GUI, session and context engine, but the skeleton in them is synthetic (no "
        "camera was attached when they were rendered), and the bundled DollarPy templates are synthetic "
        "bootstrap templates. The team must record real templates (record_templates.py) before any "
        "accuracy claim, and the questionnaire in Section 3 has not yet been distributed.", italic=True)

    # 1 ----------------------------------------------------------------
    r.h1("1. Scenario")
    r.p("Phase I designed FormFit as a laptop coach that the user controls from 2–3 m away with hand gestures. "
        "Phase II turns that design into a working prototype. The scenario below follows exactly what the "
        "implemented system does; each step names the part of the code that is responsible.")
    r.table(["Attribute", "Omar (primary persona, from Phase I)"], [
        ["Profile", "21-year-old student, trains at home four times a week, owns two dumbbells."],
        ["Goal", "Train without a coach, keep count automatically, get told when his form slips."],
        ["Frustration", "Walking back to the laptop between sets; losing count; not knowing if his knees cave in."],
        ["Phase II setup", "His phone's Bluetooth address is registered in data/users.json as user U001 "
                           "(language English, level beginner, goal general, equipment: dumbbells)."],
    ], [1.5, 4.9])
    r.h2("1.1 Narrative (implemented flow)")
    steps = [
        ("Identification. ", "Omar enters the room with his phone. bluetooth_service.py finds the registered "
         "address and sends his user ID to the hub. The Welcome screen (S01) greets him by name, shows his level "
         "and goal and an evening note (“keep rest periods a little longer”)."),
        ("Start. ", "He raises an open palm for 2 s. MediaPipe Holistic finds his hand; the hold ring fills; "
         "S02 checks that his whole body and hand are visible."),
        ("Equipment and choice. ", "S03 shows the dumbbells from his profile (DB-01, DB-02). A 2 s thumbs-up "
         "confirms them. S04 suggests three dumbbell exercises; he swipes to browse and thumbs-up to open "
         "Goblet squat."),
        ("Preview. ", "S05 loops a movement demo, three tips, and the plan chosen for a beginner: 8 reps, rest "
         "75 s. He swipes to choose 2 sets and confirms."),
        ("Position check. ", "S06 starts a 3-second countdown only when his whole body is in view."),
        ("Workout. ", "In S07 gestures are switched off (except palm-pause). Each squat is counted when he "
         "returns to standing; the completed repetition is classified by DollarPy and checked by a knee rule. "
         "On rep 5 his knees cave in: S08 turns the knees amber and shows “Push your knees out over your toes” "
         "(long wording because he is a beginner) and speaks it."),
        ("Interruption. ", "He steps out of view: S09 freezes the count at 7; when he returns, a fresh "
         "countdown resumes counting without duplicates."),
        ("Rest and finish. ", "After 8 reps S11 shows a rest timer and why 75 s was chosen. After set 2, S12 "
         "summarises 16 reps and the main cue and saves them to his history."),
        ("Next session. ", "The next day S01 says “Last time: push your knees out over your toes”, and S04 "
         "moves goblet squat down because it was trained less than 48 h ago."),
    ]
    for i, (a, b) in enumerate(steps, 1):
        r.p(b, bold_lead=f"{i}. {a}")
    r.p("Alternative paths are also implemented: a guest (no registered phone) gets bodyweight exercises and no "
        "history; Laila (U002, Arabic, knee limitation) gets Arabic content and no high-knee-load exercises; "
        "if Laila's phone appears during Omar's session, the session stays with Omar (no silent switch).")

    # 2 ----------------------------------------------------------------
    r.h1("2. PACT Analysis")
    r.p("The Phase I PACT analysis is kept; this version is updated with what the implementation now senses and "
        "uses, so each row maps to a concrete design decision in the code.")
    r.table(["PACT", "Analysis", "Design decision in the prototype"], [
        ["People", "Home exercisers aged 16–40, beginners to advanced; English or Arabic speakers; some with "
                   "joint limitations; tired and moving, so they cannot read long text.",
         "Per-user profile (level, goal, language, limitations, voice). Beginners get detailed cue wording, "
         "others short wording. Arabic text is shaped for display. Large type, one cue at a time, optional speech."],
        ["Activities", "Identify, set up camera, choose equipment and exercise, preview, perform sets, rest, "
                       "review. Sets are 20–60 s; feedback must arrive within a repetition.",
         "Session state machine S01–S12; reps counted per completed cycle; cue shown immediately after the "
         "rep; workout mode disables navigation gestures to avoid false commands."],
        ["Context", "Room at home, laptop 2–3 m away, variable light, other people may walk in, evening or "
                    "morning sessions, phone usually in pocket.",
         "Body-visibility check before counting; tracking-loss recovery (S09); Bluetooth identity with "
         "hysteresis; second user never takes over a running session; time of day changes rest time and notes."],
        ["Technologies", "Laptop webcam (RGB), CPU only; Bluetooth radio; speakers.",
         "MediaPipe Holistic (pose + hands, 3D world landmarks), DollarPy $P recogniser, PyBluez / bleak, "
         "TCP sockets with JSON lines, pygame GUI, pyttsx3 speech. All processing local; frames are never saved."],
    ], [0.9, 2.6, 2.9])

    # 3 ----------------------------------------------------------------
    r.h1("3. Survey & Critical Analysis")
    r.h2("3.1 Survey of existing approaches")
    r.table(["Approach", "Strengths", "Weaknesses", "What FormFit takes / avoids"], [
        ["Workout video apps", "Rich content, motivating", "Cannot see the user; touch/mouse control",
         "Takes the demo + tips; adds sensing and touchless control"],
        ["Camera form-feedback apps", "Real-time feedback with a webcam", "Usually guided classes, little "
         "personalisation by identity", "Adds Bluetooth identity and per-user content"],
        ["Wearables / smart watches", "Accurate rep counting, heart rate", "Cannot judge joint alignment; "
         "must be worn", "Uses the phone only as an identity beacon, not as a sensor"],
        ["Deep-learning action recognition (LSTM, CNN)", "High accuracy with large datasets",
         "Needs much labelled data and GPU training", "Uses template matching (DollarPy) that works "
         "with 2–3 recordings per class, as recommended in Lab 5"],
        ["Login by password / face", "Reliable identity", "Needs touching the laptop or storing faces",
         "Bluetooth: hands-free and no biometric data"],
    ], [1.35, 1.45, 1.75, 1.85])
    r.p("These are conceptual comparisons of categories, not measured claims about specific commercial products.",
        italic=True)
    r.h2("3.2 Questionnaire (to run with the prototype)")
    r.p("Following the Lab 3 questionnaire guidance, the survey has three parts: background, task-specific "
        "items (5-point scale, 1 = strongly disagree, 5 = strongly agree) and the 10-item System Usability "
        "Scale (SUS). Participants (target 8–10 adults who exercise at home) complete three tasks first: "
        "T1 log in and choose an exercise by gestures, T2 do one set of 8 goblet squats, T3 pause and finish "
        "early.")
    r.table(["#", "Item", "Purpose"], [
        ["B1", "How often do you exercise at home? (never / 1–2 / 3–4 / 5+ per week)", "Segment users"],
        ["B2", "Have you used gesture or camera-based apps before? (yes / no)", "Prior experience"],
        ["Q1", "Holding a palm or thumbs-up for 2 seconds was easy to do.", "Gesture effort"],
        ["Q2", "I always knew which gestures were available on each screen.", "Discoverability"],
        ["Q3", "The system started a command that I did not intend.", "False activations (reverse item)"],
        ["Q4", "The repetition count matched what I actually did.", "Counting trust"],
        ["Q5", "The form cue told me clearly what to change.", "Feedback clarity"],
        ["Q6", "Being recognised automatically by my phone was convenient.", "Bluetooth acceptance"],
        ["Q7", "I am comfortable with the app identifying me by my phone.", "Privacy"],
        ["Q8", "The suggested exercises fitted my equipment and level.", "Context-based content"],
        ["SUS", "Standard 10 SUS items", "Overall usability score 0–100"],
        ["Open", "What would you change first?", "Qualitative issues"],
    ], [0.5, 4.2, 1.7])
    r.p("Measures logged by the system during the tasks: task completion time, number of unintended commands, "
        "and counted vs. observer-counted repetitions.")
    r.table(["Measure", "Result"], [
        ["Participants", "To be filled after the study"],
        ["Mean SUS (0–100)", "To be filled after the study"],
        ["Mean Q1–Q8", "To be filled after the study"],
        ["Rep count agreement with observer", "To be filled after the study"],
    ], [3.2, 3.2])
    r.h2("3.3 Critical analysis of the prototype")
    r.bullets([
        ("Combining DollarPy with a rule is necessary. ", "On held-out synthetic repetitions DollarPy always "
         "identified the right exercise (20/20) but confused “knees in” with a good squat in some cases "
         "(17/20 exact label), because the knee shift is a small part of the whole point cloud. The knee-width "
         "rule catches that fault on every synthetic rep, so the cue shown to the user comes from the rule first "
         "and from DollarPy second. Real recordings may behave differently and must be tested."),
        ("2D vs 3D angles. ", "In a front view the 2D knee angle hardly changes during a squat (flexion happens "
         "in depth). The prototype therefore uses MediaPipe's 3D world landmarks for joint angles and the 2D "
         "image points for DollarPy, as in Lab 5."),
        ("Bluetooth identity is convenient but weak. ", "Phones may randomise BLE addresses, discovery takes "
         "several seconds, and anyone holding the phone is treated as its owner. It is suitable for loading "
         "preferences, not for anything security-sensitive."),
        ("Gesture conflicts. ", "Exercise movements can look like commands. The prototype requires a raised hand, "
         "a 2 s hold, a release before the next command, and disables browsing gestures during sets."),
        ("Equipment. ", "Equipment currently comes from the user profile; automatic detection belongs to the "
         "YOLO lab and is the main planned extension."),
        ("Safety. ", "Cues support but do not replace a trainer; the system never relaxes criteria based on "
         "unvalidated fatigue estimates (a Phase I decision that the code keeps)."),
    ])

    # 4 ----------------------------------------------------------------
    r.h1("4. Implementation of the Figma Interface")
    r.p("gui_client.py implements all twelve Figma frames in pygame. It draws on a 1440 × 900 surface (the size "
        "of the Figma frames) and scales it to any window, using the same palette (navy #0B1220, teal #2DD4BF, "
        "amber #F0C050). The GUI contains no workout logic: it renders the state message from the hub, the "
        "content chosen by the context engine and the camera preview.")
    r.table(["Figma frame", "Implemented screen and live behaviour"], [
        ["01 Welcome", "S01 – greeting from Bluetooth profile, palm hold ring, live camera panel"],
        ["02 Camera and gesture setup", "S02 – live checks for body, hand and vision service; gesture vocabulary"],
        ["03 Equipment scan", "S03 – equipment from the profile, thumbs-up / palm choice"],
        ["04 Suggested exercises", "S04 – three cards ranked by context, swipe focus, reason chips"],
        ["05 Goblet squat preview", "S05 – animated demo, tips, 1–3 sets by swipe, reps and rest by level/goal"],
        ["06 Position check", "S06 – visibility checks and 3-second countdown"],
        ["07 Active workout, good form", "S07 – skeleton overlay, rep counter, last DollarPy label and score"],
        ["08 Knee alignment cue", "S08 – amber knees, cue banner, spoken cue"],
        ["09 Tracking interrupted", "S09 – dimmed view, frozen count, resume countdown"],
        ["10 Paused / finish confirmation", "S10 – resume, two-stage crossed-arms finish"],
        ["11 Set complete, rest", "S11 – rest ring and the reason for the rest time"],
        ["12 Session summary", "S12 – totals, per-set bars, main cue, saved-to-history note"],
    ], [2.0, 4.4])
    r.pair(1, "S01_welcome", "Welcome: Figma vs implementation (Omar identified by Bluetooth).")
    r.pair(4, "S04_suggestions_omar", "Suggested exercises with focus card and context reasons.")
    r.pair(5, "S05_preview", "Preview with movement demo and set selection.")
    r.pair(7, "S07_active_good_form", "Active workout: count, good form, DollarPy result.")
    r.pair(8, "S08_knee_cue", "Knee alignment cue (rule + DollarPy).")
    r.pair(9, "S09_tracking_interrupted", "Tracking interrupted: count frozen.")
    r.pair(12, "S12_summary", "Session summary saved to history.")
    r.p("Lab 2 usability rules in the implementation: navigation (stepper in the top bar), familiarity "
        "(thumbs-up = confirm, palm = stop), consistency (every command is a 2 s hold with the same ring), "
        "error prevention (release-before-next, two-stage finish, no counting while not tracked), feedback "
        "(hold ring, live badges CAM/BODY/HAND, spoken cue), visual clarity (one cue at a time, large count), "
        "flexibility (sets 1–3, bodyweight route, keyboard fallback for testing).")

    # 5 ----------------------------------------------------------------
    r.h1("5. Skeleton Tracking with MediaPipe and Classification with DollarPy")
    r.h2("5.1 Pipeline")
    r.p("vision_service.py follows the Lab 5 notebook: cv2.VideoCapture(0) → flip → BGR to RGB → "
        "mp.solutions.holistic.Holistic.process(). Holistic gives 33 pose landmarks, 21 landmarks per hand and "
        "3D world landmarks in metres. Every frame produces: body visibility (shoulders, hips, knees, ankles), "
        "the hand gesture, swipe and crossed-arms detection, and (in workout mode) an update of the repetition "
        "counter.")
    r.table(["Step", "Implementation"], [
        ["Points (Lab 5 step 1)", "12 joints, each one DollarPy stroke: shoulders 11/12, elbows 13/14, wrists "
                                  "15/16, hips 23/24, knees 25/26, ankles 27/28"],
        ["Reshape (step 2)", "frames_to_points(): Point(x, y, stroke_id) per joint per frame, joined joint by "
                             "joint – the same order as the lab's getPoints()"],
        ["Segmentation", "RepCounter cuts one repetition: start position → peak threshold → back to start "
                         "(squat: knee angle ≥160° → ≤100° → ≥160°). Each completed rep is one gesture."],
        ["Dataset (step 3)", "record_templates.py records webcam or video, splits reps automatically and saves "
                             "templates/<label>__NN.json"],
        ["Training (step 4)", "Recognizer(templates) with 3 templates per class: squat_good, squat_knees_in, "
                              "shoulder_press, romanian_deadlift, bicep_curl"],
        ["Testing (step 5)", "record_templates.py --test / --evaluate prints label, score and time, as in the lab"],
    ], [1.6, 4.8])
    r.code('''
def frames_to_points(frames):                      # dollar_classifier.py
    per_joint = {sid: [] for sid in JOINTS.values()}
    for lm in frames:
        for idx, sid in JOINTS.items():            # e.g. 25 (left knee) -> stroke 9
            per_joint[sid].append(Point(lm[idx][0], lm[idx][1], sid))
    return [p for sid in sorted(per_joint) for p in per_joint[sid]]

label, score = Recognizer(templates).recognize(frames_to_points(rep_frames), 48)
''')
    r.h2("5.2 Two-stage classification and rule fusion")
    r.p("A completed repetition is first matched against all templates: if the best label belongs to another "
        "exercise the rep is flagged (“That rep did not look like the selected exercise”). Otherwise it is "
        "matched again only against the variants of the selected exercise (e.g. squat_good vs squat_knees_in). "
        "The joint-angle rule cue (knees_in, uneven_arms, swing) has priority; the DollarPy variant is used when "
        "no rule fired and its score is ≥ 0.6. Joint angles use the 3D world landmarks.")
    r.h2("5.3 Results so far")
    r.table(["Test", "Result", "Status"], [
        ["Real MediaPipe Holistic on a recorded clip (full body)", "Pose + both hands + world landmarks "
         "found; GUI showed the real frame with skeleton at 18 fps (cloud CPU)", "Run"],
        ["Rep counter, 7 rules × 4 synthetic reps", "28/28 counted; every fault cue detected; half squats not "
         "counted", "Run"],
        ["DollarPy on held-out synthetic reps", "Correct exercise 20/20; exact label 17/20; ≈70 ms per rep",
         "Run (synthetic)"],
        ["DollarPy on the team's own recordings", "–", "To do after recording real templates"],
    ], [2.6, 2.9, 0.9])

    # 6 ----------------------------------------------------------------
    r.h1("6. Bluetooth: Discover Devices and Capture the User ID")
    r.p("bluetooth_service.py scans repeatedly and maps device addresses to user IDs. Two backends are supported: "
        "PyBluez classic discovery (as in the lab) and bleak BLE scanning, which also gives the signal strength "
        "(RSSI) and installs easily on Windows. A --simulate option allows demonstrations without hardware, and "
        "--list prints nearby devices so each team member can register their phone.")
    r.code('''
found = bluetooth.discover_devices(duration=6, lookup_names=True, flush_cache=True)
devices = [{"addr": a.upper(), "name": n, "rssi": None} for a, n in found]
uid, dev = choose_user(devices, engine)      # registered device with the strongest RSSI
conn.send({"type": "bt_scan", "user_id": uid, "device": dev, "count": len(devices)})
''')
    r.table(["Rule (session.py)", "Reason"], [
        ["One registered phone in range on S01–S03 or S12 → that user", "Hands-free login"],
        ["Two or more registered phones on S01 → “Who's training?” picker (swipe, thumbs-up 2 s)",
         "Signal strength is unreliable between nearby people, so the system asks instead of guessing"],
        ["Log in only on S01, S02, S03 or S12", "Never change user in the middle of a set"],
        ["A different registered phone during a session sets other_user only", "No silent switch; S12 shows "
                                                                              "“Laila is nearby – session stays with Omar”"],
        ["Log out after 2 missed scans, and only on S01/S12", "Discovery misses devices sometimes (hysteresis)"],
        ["Unknown or no device → guest profile", "Default beginner content, history not stored"],
    ], [3.3, 3.1])

    r.image(SHOTS / "S01_who_is_training.png", 5.6,
            "Two registered phones in range: the user confirms who is training with gestures.")

    # 7 ----------------------------------------------------------------
    r.h1("7. Socket Programming Between the Parts")
    r.image(ROOT / "docs" / "architecture.png", 6.4, "Architecture: four processes connected to the hub by TCP sockets.")
    r.p("The design follows Labs 3 and 4. hub_server.py binds port 65434 and accepts any number of clients; each "
        "client gets its own thread, a threading.Lock protects the shared session, and a ticker thread advances "
        "timers 10 times per second and broadcasts the state. Messages are one JSON object per line (the Lab 3 "
        "makefile/readline pattern), so a C# client like the Lab 4 example could read them as well; pickle was "
        "avoided because only Python can read it.")
    r.table(["Message", "From → to", "Content"], [
        ["hello", "any → hub", "role: vision, bluetooth or gui"],
        ["pose", "vision → hub (15 Hz)", "landmarks, body/hand visible, gesture, swipe, crossed, fps"],
        ["rep", "vision → hub", "DollarPy label and score, matches, rule cue, extreme angle"],
        ["frame", "vision → hub → gui (8 Hz)", "480-px JPEG, base64"],
        ["set_mode", "hub → vision", "nav or workout, exercise, reset (clears half-done reps)"],
        ["bt_scan", "bluetooth → hub", "user_id, device, count, backend"],
        ["state", "hub → gui (10 Hz)", "screen, counts, hold progress, timers, content block"],
        ["key", "gui → hub", "keyboard fallback for testing only"],
    ], [1.0, 1.9, 3.5])
    r.code('''
def _client_loop(self, conn):                      # hub_server.py, one thread per client
    with self.lock:
        self.clients.append(conn)
    for msg in conn.messages():                    # JSON lines
        self.handle(conn, msg)                     # session updated under self.lock
''')

    # 8 ----------------------------------------------------------------
    r.h1("8. Loading Different Content Based on Context")
    r.p("context_engine.py builds the content block for every state message. The GUI only displays it, and a "
        "context strip at the bottom of each screen lists which rules fired, so the behaviour can be "
        "demonstrated live.")
    r.table(["Context", "Sensed by", "Content that changes"], [
        ["Identity", "Bluetooth address → users.json", "Name, greeting, language (EN/AR), level, goal, "
                                                         "equipment, limitations, voice on/off"],
        ["Language", "Profile", "All screen text, exercise names, tips and cues in Arabic or English"],
        ["Level", "Profile", "Target reps (8 / 10 / 12); detailed vs short cue wording"],
        ["Goal + time of day", "Profile + clock", "Sets (2–3) and rest time (45–90 s, +15 s beginner, "
                                                   "+15 s evening); morning/afternoon/evening note"],
        ["Limitation", "Profile (e.g. knee)", "High knee-load exercises hidden; knee-friendly ones promoted"],
        ["Equipment", "S03 choice / profile", "Only exercises for the available equipment; bodyweight route"],
        ["History", "history.json", "“Last time …” cue carried over; exercises trained < 48 h ago moved down"],
        ["Movement", "DollarPy + angle rules", "Specific cue text, amber joints, spoken cue"],
        ["Tracking", "Body visibility", "Recovery screen, frozen count, resume countdown"],
        ["Presence of others", "Second Bluetooth user", "Notice only; session ownership unchanged"],
    ], [1.25, 1.75, 3.4])
    r.image(SHOTS / "S04_suggestions_laila_ar_knee.png", 5.6,
            "Same screen, different user: Laila (Arabic, knee limitation). Goblet squat is hidden, "
            "knee-friendly Romanian deadlift is first, all text is Arabic.")
    r.image(SHOTS / "S04_suggestions_guest_bodyweight.png", 5.6,
            "Guest without a registered phone who chose the bodyweight route: only bodyweight exercises.")
    r.image(SHOTS / "S01_welcome_returning_omar.png", 5.6,
            "Returning user: the previous session's main cue is carried over to the welcome screen.")
    r.image(SHOTS / "S11_rest.png", 5.6, "Rest time explained by level, goal and time of day.")

    # 9 ----------------------------------------------------------------
    r.h1("9. How to Run and Test")
    r.code('''
pip install -r requirements.txt          # Python 3.10-3.12, mediapipe 0.10.14
python tools/synthetic.py                # bootstrap templates (replace with real ones)
python tests/test_all.py                 # 7 tests incl. a full session over sockets
python run_all.py --sim                  # demo without camera or phone
python run_all.py                        # webcam + Bluetooth
''')
    r.table(["Self-test (tests/test_all.py)", "Result"], [
        ["DollarPy classifier", "Pass (synthetic data)"],
        ["Rep counter and cues for every rule", "Pass"],
        ["Palm, thumbs-up, crossed arms, swipe", "Pass"],
        ["Context engine: identity, Arabic, knee limitation, guest, history", "Pass"],
        ["Session rules: two-stage finish, tracking loss, no silent switch", "Pass"],
        ["Bluetooth picker: two phones → ask, choice kept", "Pass"],
        ["End-to-end over sockets: hub + Bluetooth (simulated) + vision (simulated) → S01…S12, history saved",
         "Pass"],
    ], [4.9, 1.5])
    r.p("Next steps for Phase III: record real DollarPy templates for each team member, run the questionnaire "
        "with 8–10 participants, add YOLO equipment detection, and compare gesture selection with "
        "object-based selection as planned in Phase I.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--template", required=True)
    ap.add_argument("--design")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    doc = Document(a.template)
    fill_form(doc)
    r = Report(doc, a.design)
    write(r)
    doc.save(a.out)
    print("saved", a.out)


if __name__ == "__main__":
    sys.exit(main())
