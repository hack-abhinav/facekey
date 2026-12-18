"""Fill the 'EL phase 3' presentation format with the FaceKey project."""
import copy
import sys
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

SRC, FIGS, OUT = sys.argv[1], Path(sys.argv[2]), sys.argv[3]
NAVY = RGBColor(0x00, 0x20, 0x60)
RED = RGBColor(0xC0, 0x00, 0x00)
ICE = RGBColor(0xEE, 0xF3, 0xFA)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
INK = RGBColor(0x1A, 0x1A, 0x1A)
GOLD = RGBColor(0xFF, 0xC0, 0x00)
F = "Bookman Old Style"

prs = Presentation(SRC)
S = list(prs.slides)


def shape(slide, sid):
    for sh in slide.shapes:
        if sh.shape_id == sid:
            return sh
    raise KeyError(sid)


def drop(slide, *sids):
    for sid in sids:
        el = shape(slide, sid)._element
        el.getparent().remove(el)


def _font(r, size, bold=False, color=INK, italic=False):
    r.font.size, r.font.bold, r.font.italic, r.font.name = Pt(size), bold, italic, F
    r.font.color.rgb = color


def _bullet(p, indent=0.25, color="C00000"):
    pPr = p._p.get_or_add_pPr()
    pPr.set("marL", str(int(Inches(indent))))
    pPr.set("indent", str(-int(Inches(indent))))
    clr = etree.SubElement(pPr, qn("a:buClr"))
    etree.SubElement(clr, qn("a:srgbClr")).set("val", color)
    etree.SubElement(pPr, qn("a:buFont")).set("typeface", "Arial")
    etree.SubElement(pPr, qn("a:buChar")).set("char", "•")


def text(slide, x, y, w, h, paras, size=16, color=INK, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP,
         space=6, name=None, margin=0.08):
    """paras: list of str | (runs, kind) with runs = str | [(text, {bold,size,color,italic})]."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        tb.name = name
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    for s_ in ("left", "right", "top", "bottom"):
        setattr(tf, f"margin_{s_}", Inches(margin))
    for i, para in enumerate(paras):
        runs, kind = (para, None) if isinstance(para, str) else para
        if isinstance(runs, str):
            runs = [(runs, {})]
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(space)
        for t, o in runs:
            r = p.add_run()
            r.text = t
            _font(r, o.get("size", size), o.get("bold", False), o.get("color", color), o.get("italic", False))
        if kind == "bullet":
            _bullet(p)
    return tb


def card(slide, x, y, w, h, fill=NAVY, line=None, radius=0.08, name=None):
    c = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    c.adjustments[0] = radius
    c.fill.solid()
    c.fill.fore_color.rgb = fill
    if line is None:
        c.line.fill.background()
    else:
        c.line.color.rgb = line
        c.line.width = Pt(2)
    c.shadow.inherit = False
    if name:
        c.name = name
    return c


def circle(slide, x, y, d, label, fill=RED, size=18):
    c = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(d), Inches(d))
    c.fill.solid()
    c.fill.fore_color.rgb = fill
    c.line.fill.background()
    c.shadow.inherit = False
    tf = c.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = label
    _font(r, size, True, WHITE)
    return c


def pic(slide, name, x, y, w=None, h=None):
    kw = {}
    if w:
        kw["width"] = Inches(w)
    if h:
        kw["height"] = Inches(h)
    return slide.shapes.add_picture(str(FIGS / name), Inches(x), Inches(y), **kw)


def stat(slide, x, y, w, h, big, small, fill=NAVY, big_size=28, small_size=13):
    c = card(slide, x, y, w, h, fill=fill)
    tf = c.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_top = tf.margin_bottom = Inches(0.03)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = big
    _font(r, big_size, True, GOLD)
    for line in small:
        p2 = tf.add_paragraph()
        p2.alignment = PP_ALIGN.CENTER
        r = p2.add_run()
        r.text = line
        _font(r, small_size, False, WHITE)


def notes(slide, t):
    slide.notes_slide.notes_text_frame.text = t


# =============================================================================
# 1  Title
# =============================================================================
s = S[0]
for sid, lines in ((119, [("FaceKey – AI-Powered Multilingual", 26), ("Face-Recognition Smart Door Lock", 26)]),
                   (118, [("Abhinav Srirangam  ·  <Student 2>  ·  <Student 3>", 17),
                          ("Theme: SDG 11 – Sustainable Cities and Communities   |   Mentor: <Faculty name>", 14)])):
    tf = shape(s, sid).text_frame
    for i, (t, sz) in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = PP_ALIGN.CENTER
        r = p.add_run()
        r.text = t
        _font(r, sz, sid == 119 or i == 0, WHITE)
notes(s, "FaceKey is a Raspberry Pi smart door lock that recognises faces on the device, checks the person "
         "is live, lets the owner admit visitors from Telegram, and understands English, Kannada and Hindi.")

# =============================================================================
# 2  Introduction and Problem Definition
# =============================================================================
s = S[1]
card(s, 0.45, 1.25, 5.9, 5.45, fill=ICE, name="Intro panel")
text(s, 0.65, 1.38, 5.5, 0.5, [([("Introduction", {"bold": True, "size": 22, "color": NAVY})], None)])
text(s, 0.65, 1.95, 5.5, 4.7, [
    ("Most homes still use keys that can be lost, copied or shared – with no record of who entered.",
     "bullet"),
    ("FaceKey is a low-cost smart lock on a Raspberry Pi: faces are recognised on the device and must "
     "blink before the door opens.", "bullet"),
    ("Visitors are approved from anywhere on Telegram, in English, Kannada or Hindi – typed or spoken.",
     "bullet"),
    ("Supports SDG 11: safe, inclusive and resilient homes.", "bullet"),
], size=18, space=14)
text(s, 6.75, 1.3, 6.1, 0.5, [([("Problem Definition", {"bold": True, "size": 22, "color": NAVY})], None)])
probs = [("Weak credentials", "Keys and PINs are copied or shared; no audit trail."),
         ("Spoofable face unlock", "Simple face locks open for a printed photo."),
         ("No remote, local-language control", "Owners can't admit visitors remotely; apps are English-only."),
         ("Unsafe failure", "Locks that fail open on a crash or power cut.")]
for i, (t, d) in enumerate(probs):
    y = 1.95 + i * 1.2
    card(s, 6.75, y, 6.1, 1.05, name=f"Problem {i + 1}")
    circle(s, 6.92, y + 0.25, 0.55, str(i + 1), size=18)
    text(s, 7.6, y + 0.07, 5.15, 0.95, [([(t, {"bold": True, "size": 17, "color": WHITE})], None),
                                         ([(d, {"size": 14, "color": WHITE})], None)],
         anchor=MSO_ANCHOR.MIDDLE, space=2)
notes(s, "Explain the everyday problem: copyable keys, photo-spoofable face locks, no remote or regional-"
         "language control, and locks that fail open.")

# =============================================================================
# 3  Objectives
# =============================================================================
s = S[2]
objs = [("Fast face unlock", "Recognise enrolled residents on the device and unlock within seconds."),
        ("Anti-spoofing", "Blink or head-turn check so a photo or phone picture never opens the door."),
        ("Remote approval", "Owner admits visitors on Telegram with a photo and AI description."),
        ("Speak their language", "Text and voice in English, Kannada and Hindi, with voice replies."),
        ("Fail secure", "Stay locked on power loss, crash or shutdown; ignore stale commands.")]
w, g, x0 = 2.35, 0.17, 0.45
for i, (t, d) in enumerate(objs):
    x = x0 + i * (w + g)
    card(s, x, 1.55, w, 4.9, fill=ICE, name=f"Objective {i + 1}")
    circle(s, x + w / 2 - 0.42, 1.8, 0.84, str(i + 1), size=26)
    text(s, x + 0.1, 2.85, w - 0.2, 0.9, [([(t, {"bold": True, "size": 17, "color": NAVY})], None)],
         align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    text(s, x + 0.12, 3.8, w - 0.24, 2.5, [d], size=17, align=PP_ALIGN.CENTER)
text(s, 0.45, 6.5, 12.4, 0.4, [([("Also: guest passes, schedules, alarm after 3 failures, AI questions "
                                    "about the access log, full event log and live web panel.",
                                    {"italic": True, "size": 14, "color": NAVY})], None)],
     align=PP_ALIGN.CENTER)
notes(s, "Five primary objectives, plus the secondary features on the bottom line.")

# =============================================================================
# 4  Literature Review (replace picture with a native table)
# =============================================================================
s = S[3]
drop(s, 5)
rows = [
    ("#", "Paper", "Authors & Year", "Key idea", "Gap for a home lock"),
    ("1", "Rapid Object Detection using a Boosted Cascade", "Viola & Jones, 2001",
     "Real-time Haar-cascade face detection", "Detection only; sensitive to pose and light"),
    ("2", "Histograms of Oriented Gradients", "Dalal & Triggs, 2005",
     "HOG + linear SVM detector", "No identity; used by us for detection"),
    ("3", "FaceNet: A Unified Embedding", "Schroff et al., 2015",
     "Faces → embeddings; distance = similarity", "Recognises a photo as the person"),
    ("4", "Eyeblink-based Anti-spoofing", "Pan et al., 2007",
     "Blinks separate live faces from photos", "Not built into an access-control product"),
    ("5", "Real-Time Eye Blink Detection (EAR)", "Soukupová & Čech, 2016",
     "Eye aspect ratio from 6 landmarks", "Needs pairing with recognition and a lock"),
    ("6", "Robust Speech Recognition (Whisper)", "Radford et al., 2023",
     "Multilingual speech-to-text", "Not connected to home devices"),
    ("7", "Toolformer: LMs Use Tools", "Schick et al., 2023",
     "Language models calling external tools", "Unsafe without a human check for physical actions"),
]
tbl = s.shapes.add_table(len(rows), 5, Inches(0.45), Inches(1.35), Inches(12.45), Inches(5.3)).table
for ci, wd in enumerate((0.45, 3.4, 2.25, 3.2, 3.15)):
    tbl.columns[ci].width = Inches(wd)
for ri, row in enumerate(rows):
    tbl.rows[ri].height = Inches(0.6)
    for ci, val in enumerate(row):
        c = tbl.cell(ri, ci)
        c.margin_left = c.margin_right = Inches(0.07)
        c.margin_top = c.margin_bottom = Inches(0.03)
        c.vertical_anchor = MSO_ANCHOR.MIDDLE
        c.fill.solid()
        c.fill.fore_color.rgb = (RED if ci == 4 else NAVY) if ri == 0 else (ICE if ri % 2 else WHITE)
        r = c.text_frame.paragraphs[0].add_run()
        r.text = val
        _font(r, 13, ri == 0 or ci == 1, WHITE if ri == 0 else (NAVY if ci == 1 else INK))
notes(s, "Detection evolved from Viola–Jones to HOG; recognition from Eigenfaces to deep embeddings. Blink "
         "detection with EAR stops photos. Whisper and tool-using language models enable natural control.")

# =============================================================================
# 5  Research Gap (reuse the four cards)
# =============================================================================
s = S[4]
drop(s, 29)
gaps = {13: ("Copyable credentials", "Keys, PINs and cards are shared or copied, with no record of entry."),
        17: ("Spoofable face unlock", "Hobby face locks open for a printed photo or phone screen."),
        15: ("No remote, multilingual control", "Apps are English-only and can't approve visitors with context."),
        19: ("Unsafe failure modes", "Many IoT locks fail open or replay commands after an outage.")}
for sid, (t, d) in gaps.items():
    tf = shape(s, sid).text_frame
    ps = tf.paragraphs
    ps[0].runs[0].text = t
    ps[1].runs[0].text = d
    for r in ps[1].runs:
        r.font.size = Pt(15)
    ps[0].runs[0].font.size = Pt(17)
card(s, 6.45, 1.2, 6.45, 5.6, fill=NAVY, line=RED, name="FaceKey answer")
text(s, 6.7, 1.35, 6.0, 0.6, [([("How FaceKey closes the gap", {"bold": True, "size": 22, "color": GOLD})], None)])
answers = ["Biometric entry with a complete, timestamped access log",
           "Blink / head-turn liveness before every unlock",
           "Telegram approval with photo + AI description, in English, Kannada and Hindi",
           "Fail-secure solenoid, exit-handler lock and stale-command filter"]
for i, a in enumerate(answers):
    y = 2.15 + i * 1.12
    circle(s, 6.75, y + 0.12, 0.6, "✓", fill=RED, size=20)
    text(s, 7.55, y, 5.2, 0.9, [([(a, {"size": 16, "color": WHITE})], None)], anchor=MSO_ANCHOR.MIDDLE)
notes(s, "Each gap on the left maps to the FaceKey feature on the right.")

# =============================================================================
# 6  Methodology – architecture
# =============================================================================
s = S[5]
drop(s, 156)
pic(s, "fig_architecture.png", 0.4, 1.15, w=8.7)
layers = [("Hardware", "ultrasonic wake, camera, relay + solenoid, LEDs, buzzer, exit button"),
          ("Vision", "HOG detection, 128-D embeddings, distance ≤ 0.5, blink check"),
          ("Decision", "residents, guest passes, schedules, approval timeout, alarm"),
          ("Interaction", "Telegram, Whisper, LLM agent, voice replies, Firestore log")]
for i, (t, d) in enumerate(layers):
    y = 1.2 + i * 1.38
    card(s, 9.3, y, 3.65, 1.22, fill=ICE, name=f"Layer {i + 1}")
    text(s, 9.42, y + 0.04, 3.45, 1.15, [([(t, {"bold": True, "size": 16, "color": RED})], None),
                                         ([(d, {"size": 13, "color": INK})], None)], space=2,
         anchor=MSO_ANCHOR.MIDDLE)
notes(s, "Four layers talk through queues so the camera loop never waits for the network.")

# =============================================================================
# 7  Methodology – door access flow (replace full-slide picture)
# =============================================================================
s = S[6]
drop(s, 5)
title = copy.deepcopy(shape(S[5], 155)._element)
s.shapes._spTree.append(title)
tshape = s.shapes[-1]
tshape.text_frame.paragraphs[0].runs[0].text = "Door Access Flow"
tshape.left, tshape.top, tshape.width = Inches(3.3), Inches(0.1), Inches(6.7)
pic(s, "fig_flowchart.png", 0.45, 0.95, h=5.95)
pic(s, "fig_pipeline.png", 5.35, 1.15, w=7.55)
params = [("50 cm", ["sensor wakes", "camera"]), ("≤ 0.5", ["face-match", "distance"]),
          ("Blink", ["EAR < 0.21", "within 6 s"]), ("10 s", ["unlock, then", "auto re-lock"]),
          ("2 min", ["owner approval", "window"]), ("3 / min", ["failures raise", "the alarm"])]
for i, (b, sm) in enumerate(params):
    col, row = i % 3, i // 3
    stat(s, 5.4 + col * 2.53, 3.4 + row * 1.68, 2.35, 1.5, b, sm, big_size=24, small_size=13)
notes(s, "Sensor wakes the camera; a known face seen in two frames must blink; then the relay opens for "
         "10 seconds. Anyone else goes to the owner on Telegram. Owner commands flow through Whisper, "
         "keyword rules and the LLM agent and are answered in the same language.")

# =============================================================================
# 8  Novelty
# =============================================================================
s = S[7]
drop(s, 139)
nov = [("Liveness on a Pi", "On-device recognition plus blink / head-turn anti-spoofing on low-cost hardware."),
       ("Human-in-the-loop AI", "The LLM agent can look, query and schedule – but never unlock without an owner tap."),
       ("Voice in, voice out", "Voice notes in Kannada, Hindi or English answered with a voice note in the same language."),
       ("Context for visitors", "Owner sees a photo plus an AI one-line description before choosing Let in or Deny."),
       ("Fail-secure by design", "Locks on any fault; commands sent while offline are never replayed."),
       ("Access that fits real life", "Guest passes and recurring schedules for domestic help, set by chat.")]
cw, ch = 4.05, 2.4
for i, (t, d) in enumerate(nov):
    col, row = i % 3, i // 3
    x, y = 0.45 + col * (cw + 0.17), 1.45 + row * (ch + 0.25)
    card(s, x, y, cw, ch, name=f"Novelty {i + 1}")
    circle(s, x + 0.2, y + 0.22, 0.6, str(i + 1), size=18)
    text(s, x + 0.92, y + 0.2, cw - 1.05, 0.65, [([(t, {"bold": True, "size": 17, "color": GOLD})], None)],
         anchor=MSO_ANCHOR.MIDDLE)
    text(s, x + 0.2, y + 0.95, cw - 0.4, ch - 1.05, [([(d, {"size": 15, "color": WHITE})], None)])
notes(s, "What is new compared with existing locks and hobby projects.")

# =============================================================================
# 9  Tools and Techniques
# =============================================================================
s = S[8]
cols = [("Hardware", ["Raspberry Pi 5 / 4 / Zero 2 W", "Pi Camera Module 3", "RCWL-1601 ultrasonic sensor",
                      "5 V relay + 12 V fail-secure solenoid", "1N4007 diode, LEDs, buzzer, exit button"]),
        ("Software & AI", ["Python 3.11, OpenCV, picamera2", "dlib face_recognition", "gpiozero, Flask",
                           "Telegram Bot API, Firestore", "Groq: Whisper, gpt-oss, Qwen-VL; gTTS"]),
        ("Techniques", ["HOG detection + 128-D embeddings", "Multi-frame confirmation",
                        "Eye-aspect-ratio blink test", "Keyword rules + LLM tool calling",
                        "Fail-secure design, mocked-hardware testing"])]
for i, (t, items) in enumerate(cols):
    x = 0.45 + i * 4.22
    card(s, x, 1.3, 4.05, 5.45, fill=ICE, name=f"Tools {t}")
    hdr = card(s, x, 1.3, 4.05, 0.7, fill=NAVY if i < 2 else RED, radius=0.15)
    tf = hdr.text_frame
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = t
    _font(r, 20, True, WHITE)
    text(s, x + 0.15, 2.25, 3.75, 4.45, [(it, "bullet") for it in items], size=18, space=16)
notes(s, "Commodity hardware, open-source libraries, free-tier AI services.")

# =============================================================================
# 10  Outcomes
# =============================================================================
s = S[9]
card(s, 0.45, 1.35, 6.3, 5.4, fill=NAVY, line=RED, name="Outcome main")
text(s, 0.7, 1.5, 5.85, 0.6, [([("Product Development", {"bold": True, "size": 24, "color": GOLD})], None)])
text(s, 0.7, 2.2, 5.85, 4.45, [
    ([("A fully working, deployable smart door lock – commodity hardware, open-source software, "
       "one-command installer and an auto-starting, self-restarting service.", {"size": 17, "color": WHITE})], None),
    ([("Ready for homes, hostels, PG accommodation and small offices.", {"size": 17, "color": WHITE})], None),
    ([("Deliverables: ", {"bold": True, "size": 16, "color": GOLD}),
      ("source code, user and deployment guide, 146 automated tests, hardware self-test, report, poster.",
       {"size": 17, "color": WHITE})], None),
    ([("Validated: ", {"bold": True, "size": 17, "color": GOLD}),
      ("12 of 12 real-world scenarios on the Raspberry Pi, including photo spoofing and power failure.",
       {"size": 17, "color": WHITE})], None),
], space=14)
outs = [("Safer homes", "Biometric entry, spoof-resistant, full audit trail"),
        ("Inclusive", "Elderly and regional-language users control it by voice"),
        ("Resilient", "Core functions offline; locked under every fault"),
        ("Future scope", "IR / depth camera, multi-door apartments, offline speech, publication")]
for i, (t, d) in enumerate(outs):
    y = 1.35 + i * 1.38
    card(s, 7.0, y, 5.9, 1.22, fill=ICE, name=f"Outcome {i + 1}")
    text(s, 7.15, y + 0.05, 5.6, 1.12, [([(t, {"bold": True, "size": 17, "color": RED})], None),
                                        ([(d, {"size": 15})], None)], space=2, anchor=MSO_ANCHOR.MIDDLE)
notes(s, "Outcome is product development; impact maps to SDG 11.")

# =============================================================================
# 11  Results
# =============================================================================
s = S[10]
drop(s, 185, 186)
res = [("Scenario", "Result"),
       ("Enrolled resident", "Blinked → unlocked 10 s → re-locked"),
       ("Printed photo / phone picture", "No blink → stayed locked, owner alerted"),
       ("Unknown visitor", "Photo + AI description + Let in / Deny"),
       ("No reply in 2 min", "Stayed locked, buzzer sounded"),
       ("3 failures in 1 min", "Alarm + photo alert"),
       ("Kannada / Hindi voice note", "Executed; voice reply in same language"),
       ("Command sent while offline", "Discarded at start-up"),
       ("Power cut / crash", "Solenoid de-energised – locked")]
tb = s.shapes.add_table(len(res), 2, Inches(0.45), Inches(1.3), Inches(7.3), Inches(5.4)).table
tb.columns[0].width, tb.columns[1].width = Inches(3.0), Inches(4.3)
for ri, (a, b) in enumerate(res):
    tb.rows[ri].height = Inches(0.6)
    for ci, val in enumerate((a, b)):
        c = tb.cell(ri, ci)
        c.margin_left = c.margin_right = Inches(0.08)
        c.vertical_anchor = MSO_ANCHOR.MIDDLE
        c.fill.solid()
        c.fill.fore_color.rgb = NAVY if ri == 0 else (ICE if ri % 2 else WHITE)
        r = c.text_frame.paragraphs[0].add_run()
        r.text = val
        _font(r, 14, ri == 0 or ci == 0, WHITE if ri == 0 else (NAVY if ci == 0 else INK))
pic(s, "fig_tests_slide.png", 8.0, 1.3, w=4.9)
stat(s, 8.0, 4.2, 2.38, 1.2, "12 / 12", ["scenarios behaved", "as designed"], big_size=24)
stat(s, 10.52, 4.2, 2.38, 1.2, "146", ["automated tests", "(mock hardware)"], big_size=24)
text(s, 8.0, 5.55, 4.9, 1.2, [([("Every objective met; core unlock works offline; recognition stays on the "
                                   "device.", {"italic": True, "size": 14, "color": NAVY})], None)])
notes(s, "All twelve real-world scenarios behaved as designed on the Pi; 146 automated tests cover every "
         "module. Limitation: a video of an enrolled person could still pass the blink test.")

# =============================================================================
# 12  References
# =============================================================================
s = S[11]
drop(s, 201, 204)
refs = [
    "P. Viola and M. Jones, \"Rapid object detection using a boosted cascade of simple features,\" CVPR, 2001.",
    "N. Dalal and B. Triggs, \"Histograms of oriented gradients for human detection,\" CVPR, 2005.",
    "D. E. King, \"Dlib-ml: A machine learning toolkit,\" JMLR, vol. 10, pp. 1755–1758, 2009.",
    "F. Schroff, D. Kalenichenko and J. Philbin, \"FaceNet: A unified embedding for face recognition "
    "and clustering,\" CVPR, 2015.",
    "G. Pan, L. Sun, Z. Wu and S. Lao, \"Eyeblink-based anti-spoofing in face recognition from a generic "
    "webcamera,\" ICCV, 2007.",
    "T. Soukupová and J. Čech, \"Real-time eye blink detection using facial landmarks,\" CVWW, 2016.",
    "A. Radford et al., \"Robust speech recognition via large-scale weak supervision,\" ICML, 2023.",
    "T. Schick et al., \"Toolformer: Language models can teach themselves to use tools,\" NeurIPS, 2023.",
    "United Nations, \"Goal 11: Sustainable cities and communities,\" sdgs.un.org/goals/goal11.",
]
text(s, 0.55, 1.35, 12.3, 5.4, [([(f"[{i + 1}]  ", {"bold": True, "color": RED}), (r_, {})], None)
                                for i, r_ in enumerate(refs)], size=15, space=7)

prs.save(OUT)
print("saved", OUT)
