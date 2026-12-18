"""Fill the RVCE EL poster template with the FaceKey project."""
import copy
import sys

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

SRC, OUT = sys.argv[1], sys.argv[2]
NAVY = RGBColor(0x00, 0x20, 0x60)
GOLD = RGBColor(0xFF, 0xC0, 0x00)
INK = RGBColor(0x1A, 0x1A, 0x1A)
ICE = RGBColor(0xDE, 0xEA, 0xF6)
CREAM = RGBColor(0xFF, 0xF2, 0xCC)
GREEN_F = RGBColor(0xE2, 0xF0, 0xD9)
GREEN_L = RGBColor(0x38, 0x76, 0x1D)
RED_F = RGBColor(0xFB, 0xE4, 0xE4)
RED_L = RGBColor(0xA6, 0x1B, 0x1B)
BODY = "Bookman Old Style"

prs = Presentation(SRC)
slide = prs.slides[0]
shapes = {sh.shape_id: sh for sh in slide.shapes}

# ---- remove template placeholder bodies -------------------------------------
for sid in (3, 5, 6, 7, 10, 14, 47):
    el = shapes[sid]._element
    el.getparent().remove(el)
# the Objectives prompt lives inside the left-panel group
for sp in shapes[127]._element.iter(qn("p:sp")):
    if "Clearly state the objective" in "".join(sp.itertext()):
        sp.getparent().remove(sp)
        break

# ---- tidy section headings (centre text, align boxes) -----------------------
for sid in (2, 4, 171):
    sh = shapes[sid]
    for r in sh.text_frame.paragraphs[0].runs:
        r.text = r.text.strip()
    sh.text_frame.paragraphs[0].alignment = PP_ALIGN.CENTER
    sh.left, sh.width = Inches(0.27), Inches(7.95)
out = shapes[46]
out.left, out.width = Inches(8.53), Inches(7.76)

# ---- header -----------------------------------------------------------------
title_p = shapes[92].text_frame.paragraphs[0]
r0 = title_p.runs[0]
r0.text = "Title: "
r1 = copy.deepcopy(r0._r)
r0._r.addnext(r1)
r1.find(qn("a:t")).text = "FaceKey – AI-Powered Multilingual Face-Recognition Smart Door Lock"
shapes[92].left, shapes[92].width = Inches(1.9), Inches(12.9)

names = shapes[93].text_frame.paragraphs
names[0].runs[0].text = "Student Name 1: Abhinav Srirangam | Student Name 2: <Name> | Student Name 3: <Name>"
names[1].runs[0].text = "USN 1: <USN> | USN 2: <USN> | USN 3: <USN>"
shapes[93].left, shapes[93].width = Inches(1.9), Inches(12.9)


# ---- helpers ----------------------------------------------------------------
def _font(run, size, bold=False, color=INK, italic=False, face=BODY):
    f = run.font
    f.size, f.bold, f.italic, f.name = Pt(size), bold, italic, face
    f.color.rgb = color


def _bullet(p, char="•", indent=0.28):
    pPr = p._p.get_or_add_pPr()
    pPr.set("marL", str(int(Inches(indent))))
    pPr.set("indent", str(-int(Inches(indent))))
    for tag in ("a:buNone", "a:buChar", "a:buAutoNum", "a:buClr", "a:buSzPts", "a:buFont"):
        for e in pPr.findall(qn(tag)):
            pPr.remove(e)
    clr = etree.SubElement(pPr, qn("a:buClr"))
    etree.SubElement(clr, qn("a:srgbClr")).set("val", "002060")
    etree.SubElement(pPr, qn("a:buFont")).set("typeface", "Arial")
    etree.SubElement(pPr, qn("a:buChar")).set("char", char)


def _numbered(p, indent=0.36):
    pPr = p._p.get_or_add_pPr()
    pPr.set("marL", str(int(Inches(indent))))
    pPr.set("indent", str(-int(Inches(indent))))
    clr = etree.SubElement(pPr, qn("a:buClr"))
    etree.SubElement(clr, qn("a:srgbClr")).set("val", "002060")
    etree.SubElement(pPr, qn("a:buFont")).set("typeface", "+mj-lt")
    etree.SubElement(pPr, qn("a:buAutoNum")).set("type", "arabicPeriod")


def text(x, y, w, h, paras, size=16, align=PP_ALIGN.JUSTIFY, anchor=MSO_ANCHOR.TOP,
         space_after=4, name=None, margin=0.05):
    """paras: list of (runs, kind) where runs = str | [(text, opts)], kind in {None,'bullet','num'}."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        tb.name = name
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    for side in ("left", "right", "top", "bottom"):
        setattr(tf, f"margin_{side}", Inches(margin))
    for i, (runs, kind) in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(space_after)
        if isinstance(runs, str):
            runs = [(runs, {})]
        for t, o in runs:
            r = p.add_run()
            r.text = t
            _font(r, o.get("size", size), o.get("bold", False), o.get("color", INK), o.get("italic", False))
        if kind == "bullet":
            _bullet(p)
        elif kind == "num":
            _numbered(p)
    return tb


def box(x, y, w, h, label, fill=ICE, line=NAVY, size=13, shape=MSO_SHAPE.ROUNDED_RECTANGLE,
        bold_first=None, color=INK, name=None):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        s.name = name
    s.fill.solid()
    s.fill.fore_color.rgb = fill
    s.line.color.rgb = line
    s.line.width = Pt(1.5)
    s.shadow.inherit = False
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = 0.18
    tf = s.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    for side in ("left", "right"):
        setattr(tf, f"margin_{side}", Inches(0.12))
    for side in ("top", "bottom"):
        setattr(tf, f"margin_{side}", Inches(0.02))
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    if bold_first:
        r = p.add_run()
        r.text = bold_first
        _font(r, size + 1, True, NAVY)
        p = tf.add_paragraph()
        p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = label
    _font(r, size, False, color)
    return s


def arrow(x1, y1, x2, y2, color=NAVY, head=True):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = color
    c.line.width = Pt(2.25)
    if head:
        ln = c.line._get_or_add_ln()
        te = etree.SubElement(ln, qn("a:tailEnd"))
        te.set("type", "triangle")
        te.set("w", "med")
        te.set("len", "med")
    return c


def label(x, y, t, color=NAVY, w=0.6):
    text(x, y, w, 0.3, [([(t, {"bold": True, "color": color, "size": 13})], None)],
         align=PP_ALIGN.CENTER, margin=0)


# =============================================================================
# LEFT COLUMN
# =============================================================================
text(0.3, 2.82, 7.85, 2.9, [
    ("Most Indian homes still rely on mechanical keys that can be lost, copied or shared, and that "
     "leave no record of who entered. Commercial smart locks are costly and usually work only in "
     "English. FaceKey is a low-cost smart door lock built on a Raspberry Pi: it recognises enrolled "
     "faces on the device, confirms the person is live with a blink check, and lets the owner admit "
     "visitors from anywhere through a Telegram assistant that understands English, Kannada and Hindi, "
     "typed or spoken.", None),
    ([("SDG 11 – Sustainable Cities and Communities: ", {"bold": True, "color": NAVY}),
      ("safer, inclusive and resilient homes.", {})], None),
], size=17, name="Introduction body")

text(0.3, 6.22, 7.85, 2.95, [
    ("Keys and PIN codes can be lost, duplicated or shared, and give no audit trail.", "bullet"),
    ("Simple face-unlock systems open for a printed photo or a phone screen.", "bullet"),
    ("Owners away from home cannot see or admit visitors, deliveries or domestic help.", "bullet"),
    ("Smart-lock apps are expensive and English-only, excluding elderly and regional-language users.",
     "bullet"),
    ("A lock that fails open during a power cut or crash is a security risk.", "bullet"),
], size=17, align=PP_ALIGN.LEFT, space_after=6, name="Problem body")

text(0.3, 9.62, 7.85, 2.3, [
    ("Unlock for enrolled faces within seconds, with blink-based liveness to stop spoofing.", "num"),
    ("Let the owner approve unknown visitors remotely using a photo and an AI description.", "num"),
    ("Accept text and voice commands in English, Kannada and Hindi, replying by voice.", "num"),
    ("Provide guest passes, recurring schedules, alarms and a complete access log.", "num"),
    ("Fail secure: stay locked on power loss, crash or shutdown.", "num"),
], size=16, align=PP_ALIGN.LEFT, space_after=3, name="Objectives body")

# ---- Methodology flowchart -------------------------------------------------
ML, MW = 0.45, 3.9            # main lane
MC = ML + MW / 2               # 2.4
RL, RW = 4.75, 3.35            # right lane
RC = RL + RW / 2               # 6.425

box(ML, 12.5, MW, 0.62, "Ultrasonic sensor detects a person\u00a0within 50\u00a0cm", name="Flow sensor")
arrow(MC, 13.12, MC, 13.4)
box(ML, 13.4, MW, 0.62, "Camera wakes and captures frames (5 fps)", name="Flow camera")
arrow(MC, 14.02, MC, 14.3)
box(ML, 14.3, MW, 0.85, "Face found → 128-D encoding → compared with enrolled faces (distance ≤ 0.5)",
    name="Flow recognise")
arrow(MC, 15.15, MC, 15.43)
box(ML, 15.43, MW, 0.75, "Liveness check: eye blink (EAR\u00a0<\u00a00.21) or a small head turn", name="Flow liveness")
arrow(MC, 16.18, MC, 16.45)
box(ML + 0.2, 16.45, MW - 0.4, 1.35, "Known, allowed now and live?", fill=CREAM, line=NAVY,
    shape=MSO_SHAPE.DIAMOND, size=14, name="Flow decision")

# right lane: owner approval
arrow(ML + MW - 0.2, 17.125, RL, 17.125)
label(4.1, 16.75, "No", RED_L)
box(RL, 16.45, RW, 1.35, "Telegram photo, AI description and Let in / Deny buttons",
    bold_first="Owner asked", name="Flow alert")
arrow(RC, 17.8, RC, 18.05)
box(RL + 0.15, 18.05, RW - 0.3, 1.25, "Owner approves within 2 min?", fill=CREAM,
    shape=MSO_SHAPE.DIAMOND, size=13, name="Flow approve")

# main: unlock
arrow(MC, 17.8, MC, 18.3)
label(MC + 0.05, 17.82, "Yes", GREEN_L)
box(ML, 18.3, MW, 0.75, "Relay powers the 12 V solenoid: unlocked for 10 s, green LED on",
    fill=GREEN_F, line=GREEN_L, name="Flow unlock")
arrow(RL + 0.15, 18.675, ML + MW, 18.675)
label(4.3, 18.32, "Yes", GREEN_L)

arrow(MC, 19.05, MC, 19.35)
box(ML, 19.35, MW, 0.75, "Auto re-lock, owner notified, event logged (JSON / Firestore)",
    name="Flow relock")

arrow(RC, 19.3, RC, 19.55)
label(RC + 0.02, 19.2, "No", RED_L)
box(RL, 19.55, RW, 0.95, "Stays locked, buzzer beeps; 3 failures in a minute → alarm",
    fill=RED_F, line=RED_L, name="Flow deny")

# owner command pipeline band
band = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.4), Inches(20.75),
                              Inches(7.75), Inches(2.2))
band.name = "Owner pipeline band"
band.adjustments[0] = 0.08
band.fill.solid()
band.fill.fore_color.rgb = RGBColor(0xF2, 0xF6, 0xFB)
band.line.color.rgb = NAVY
band.line.width = Pt(1)
band.shadow.inherit = False
text(0.5, 20.8, 7.55, 0.4, [([("Owner control via Telegram – English · Kannada · Hindi, text or voice",
                                {"bold": True, "color": NAVY, "size": 15})], None)],
     align=PP_ALIGN.CENTER)
steps = ["Text or voice note", "Whisper speech-to-text", "Intent parser + LLM agent (tools)",
         "Door · logs · guests · schedules", "Reply as text + voice (gTTS)"]
bw, gap, bx = 1.33, 0.235, 0.52
for i, s in enumerate(steps):
    x = bx + i * (bw + gap)
    box(x, 21.35, bw, 1.35, s, fill=RGBColor(0xFF, 0xFF, 0xFF), size=13, name=f"Pipeline {i + 1}")
    if i < len(steps) - 1:
        arrow(x + bw, 22.025, x + bw + gap, 22.025)

# =============================================================================
# RIGHT COLUMN
# =============================================================================
def card(x, y, w, h, heading, items, name):
    c = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    c.name = name
    c.adjustments[0] = 0.06
    c.fill.solid()
    c.fill.fore_color.rgb = ICE
    c.line.fill.background()
    c.shadow.inherit = False
    text(x + 0.12, y + 0.1, w - 0.24, 0.4,
         [([(heading, {"bold": True, "color": NAVY, "size": 18})], None)], align=PP_ALIGN.LEFT)
    text(x + 0.12, y + 0.6, w - 0.24, h - 0.65, [(i, "bullet") for i in items], size=16,
         align=PP_ALIGN.LEFT, space_after=6)


card(8.65, 2.82, 3.75, 4.38, "Hardware", [
    "Raspberry Pi 5 / 4 (Pi OS 64-bit)",
    "Pi Camera Module 3",
    "RCWL-1601 ultrasonic sensor",
    "5 V relay + 12 V fail-secure solenoid lock",
    "1N4007 flyback diode",
    "Red / green LEDs, buzzer, exit button",
    "12 V 2 A adapter + Pi USB-C supply",
], "Tools hardware")
card(12.52, 2.82, 3.75, 4.38, "Software & AI", [
    "Python 3.11, OpenCV, picamera2",
    "dlib face_recognition (128-D, 68 landmarks)",
    "gpiozero GPIO control",
    "Telegram Bot API",
    "Groq: Whisper, gpt-oss, Qwen-VL",
    "gTTS + PyAV voice notes",
    "Flask panel, Firebase Firestore",
    "pytest, systemd auto-start service",
], "Tools software")

# ---- Results ---------------------------------------------------------------
stats = [("10 s", ["unlock, then", "auto re-lock"]), ("3", ["languages,", "text and voice"]),
         ("2 min", ["visitor approval", "window"]), ("146", ["automated tests", "passing"])]
tw, tg = 1.755, 0.2
for i, (big, small) in enumerate(stats):
    x = 8.65 + i * (tw + tg)
    t = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(7.8), Inches(tw), Inches(1.25))
    t.name = f"Stat {i + 1}"
    t.adjustments[0] = 0.12
    t.fill.solid()
    t.fill.fore_color.rgb = NAVY
    t.line.fill.background()
    t.shadow.inherit = False
    tf = t.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = big
    _font(r, 28, True, GOLD)
    for line in small:
        p2 = tf.add_paragraph()
        p2.alignment = PP_ALIGN.CENTER
        r = p2.add_run()
        r.text = line
        _font(r, 13, False, RGBColor(0xFF, 0xFF, 0xFF))

rows = [
    ("Test scenario", "Observed result"),
    ("Enrolled resident at the door", "Recognised, blinked, door unlocked and re-locked after 10 s"),
    ("Printed photo / phone picture", "No blink detected – door stayed locked, owner alerted"),
    ("Unknown visitor", "Owner received photo, AI description and Let in / Deny buttons"),
    ("No owner reply in 2 min", "Door stayed locked, buzzer sounded"),
    ("3 failed attempts in 1 min", "Alarm raised with photo sent to owner"),
    ("Kannada / Hindi voice note", "Command carried out, reply as a voice note in same language"),
    ("Power cut or software crash", "Solenoid de-energised – door remained locked"),
]
tbl_shape = slide.shapes.add_table(len(rows), 2, Inches(8.65), Inches(9.2), Inches(7.62), Inches(3.5))
tbl_shape.name = "Results table"
tbl = tbl_shape.table
tbl.columns[0].width = Inches(2.75)
tbl.columns[1].width = Inches(4.87)
for ri, (a, b) in enumerate(rows):
    tbl.rows[ri].height = Inches(0.42)
    for ci, val in enumerate((a, b)):
        cell = tbl.cell(ri, ci)
        cell.margin_left = cell.margin_right = Inches(0.07)
        cell.margin_top = cell.margin_bottom = Inches(0.03)
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        cell.fill.solid()
        cell.fill.fore_color.rgb = NAVY if ri == 0 else (ICE if ri % 2 else RGBColor(0xFF, 0xFF, 0xFF))
        p = cell.text_frame.paragraphs[0]
        r = p.add_run()
        r.text = val
        _font(r, 13, ri == 0 or ci == 0, RGBColor(0xFF, 0xFF, 0xFF) if ri == 0 else (NAVY if ci == 0 else INK))

# ---- Conclusions -----------------------------------------------------------
text(8.62, 13.3, 7.7, 3.45, [
    ("Spoof-resistant face access control runs entirely on a low-cost Raspberry Pi, with faces "
     "recognised on the device.", "bullet"),
    ("Remote visitor approval, guest passes, schedules and a full access log give owners control "
     "from anywhere.", "bullet"),
    ("Text and voice interaction in English, Kannada and Hindi makes smart security usable by "
     "elderly and regional-language households.", "bullet"),
    ("The fail-secure design keeps the home locked under every fault.", "bullet"),
    ("Every test scenario behaved as designed, backed by 146 automated tests on simulated "
     "hardware.", "bullet"),
], size=17, align=PP_ALIGN.LEFT, space_after=8, name="Conclusions body")

# ---- Outcome ---------------------------------------------------------------
text(8.62, 17.32, 7.7, 2.65, [
    ([("Product Development: ", {"bold": True, "color": NAVY}),
      ("a fully working smart door lock prototype – Raspberry Pi hardware, open-source software, "
       "one-command installer and auto-starting service – ready for deployment in homes, hostels "
       "and offices.", {})], None),
    ([("Social impact: ", {"bold": True, "color": NAVY}),
      ("affordable, keyless security for families, elderly residents and shared housing (SDG 11).", {})], None),
    ([("Future scope: ", {"bold": True, "color": NAVY}),
      ("IR / depth camera against video replay, multi-door apartment deployment, mobile app.", {})], None),
], size=17, align=PP_ALIGN.LEFT, space_after=8, name="Outcome body")

# ---- References ------------------------------------------------------------
text(8.62, 20.5, 7.7, 2.55, [
    ("D. E. King, “Dlib-ml: A Machine Learning Toolkit,” JMLR, vol. 10, pp. 1755–1758, 2009.", "num"),
    ("T. Soukupová and J. Čech, “Real-Time Eye Blink Detection using Facial Landmarks,” "
     "Computer Vision Winter Workshop, 2016.", "num"),
    ("F. Schroff, D. Kalenichenko and J. Philbin, “FaceNet: A Unified Embedding for Face "
     "Recognition and Clustering,” IEEE CVPR, 2015.", "num"),
    ("A. Radford et al., “Robust Speech Recognition via Large-Scale Weak Supervision,” ICML, 2023.", "num"),
    ("United Nations, “Goal 11: Sustainable Cities and Communities,” sdgs.un.org/goals/goal11.", "num"),
], size=13, align=PP_ALIGN.LEFT, space_after=3, name="References body")

prs.save(OUT)
print("saved", OUT)
