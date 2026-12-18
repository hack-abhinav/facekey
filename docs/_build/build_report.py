"""Build the FaceKey EL report: RVCE cover page + content format (letterhead on every page)."""
import copy
import re
import sys
from pathlib import Path

import docx
from docx.enum.section import WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

COVER, CONTENT, FIGS, OUT = sys.argv[1], sys.argv[2], Path(sys.argv[3]), sys.argv[4]
TITLE = "FaceKey – AI-Powered Multilingual Face-Recognition Smart Door Lock"
THEME = "Sustainable Cities and Communities (SDG 11) – Smart and Safe Homes"
FONT = "Times New Roman"

doc = docx.Document(CONTENT)
cover = docx.Document(COVER)
body = doc.element.body

# ---------------------------------------------------------------- clear content body
sect = body.find(qn("w:sectPr"))
for el in list(body):
    if el is not sect:
        body.remove(el)

# ---------------------------------------------------------------- styles
def set_rfonts(rpr, name):
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.insert(0, rf)
    for a in list(rf.attrib):
        del rf.attrib[a]
    for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rf.set(qn(a), name)


def style_font(st, size, bold=False, color=None, italic=False):
    st.font.size = Pt(size)
    st.font.bold = bold
    st.font.italic = italic
    st.font.color.rgb = color or RGBColor(0, 0, 0)
    set_rfonts(st.element.get_or_add_rPr(), FONT)


normal = doc.styles["Normal"]
style_font(normal, 12)
pf = normal.paragraph_format
pf.line_spacing = 1.5
pf.space_after = Pt(6)
pf.space_before = Pt(0)


def heading_style(name, size, level, before, after, page_break=False):
    try:
        st = doc.styles[name]
    except KeyError:
        st = doc.styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
    st.base_style = normal
    st.next_paragraph_style = normal
    style_font(st, size, bold=True)
    f = st.paragraph_format
    f.space_before, f.space_after = Pt(before), Pt(after)
    f.keep_with_next = True
    f.page_break_before = page_break
    f.line_spacing = 1.15
    f.alignment = WD_ALIGN_PARAGRAPH.LEFT
    pPr = st.element.get_or_add_pPr()
    for e in pPr.findall(qn("w:outlineLvl")):
        pPr.remove(e)
    ol = OxmlElement("w:outlineLvl")
    ol.set(qn("w:val"), str(level))
    pPr.append(ol)
    return st


heading_style("Heading 1", 16, 0, 0, 12, page_break=True)
heading_style("Heading 2", 13, 1, 12, 6)
heading_style("Heading 3", 12, 2, 8, 4)

# ---------------------------------------------------------------- numbering (bullets + numbered lists)
numbering = doc.part.numbering_part.element
_abs_ids = [int(a.get(qn("w:abstractNumId"))) for a in numbering.findall(qn("w:abstractNum"))]
_num_ids = [int(n.get(qn("w:numId"))) for n in numbering.findall(qn("w:num"))]
_next_abs = max(_abs_ids + [0]) + 1
_next_num = max(_num_ids + [0]) + 1


def _abstract(fmt, text, font=None):
    global _next_abs
    a = OxmlElement("w:abstractNum")
    a.set(qn("w:abstractNumId"), str(_next_abs))
    mlt = OxmlElement("w:multiLevelType")
    mlt.set(qn("w:val"), "singleLevel")
    a.append(mlt)
    lvl = OxmlElement("w:lvl")
    lvl.set(qn("w:ilvl"), "0")
    for tag, val in (("w:start", "1"), ("w:numFmt", fmt), ("w:lvlText", text), ("w:lvlJc", "left")):
        e = OxmlElement(tag)
        e.set(qn("w:val"), val)
        lvl.append(e)
    ppr = OxmlElement("w:pPr")
    ind = OxmlElement("w:ind")
    ind.set(qn("w:left"), "720")
    ind.set(qn("w:hanging"), "360")
    ppr.append(ind)
    lvl.append(ppr)
    if font:
        rpr = OxmlElement("w:rPr")
        rf = OxmlElement("w:rFonts")
        for k in ("w:ascii", "w:hAnsi", "w:hint"):
            rf.set(qn(k), font if k != "w:hint" else "default")
        rpr.append(rf)
        lvl.append(rpr)
    a.append(lvl)
    first_num = numbering.find(qn("w:num"))
    if first_num is not None:
        first_num.addprevious(a)
    else:
        numbering.append(a)
    _next_abs += 1
    return _next_abs - 1


BULLET_ABS = _abstract("bullet", "•", "Symbol" if False else "Arial")
DECIMAL_ABS = _abstract("decimal", "%1.")
REF_ABS = _abstract("decimal", "[%1]")


def new_num(abs_id, restart=False):
    global _next_num
    n = OxmlElement("w:num")
    n.set(qn("w:numId"), str(_next_num))
    a = OxmlElement("w:abstractNumId")
    a.set(qn("w:val"), str(abs_id))
    n.append(a)
    if restart:
        o = OxmlElement("w:lvlOverride")
        o.set(qn("w:ilvl"), "0")
        s = OxmlElement("w:startOverride")
        s.set(qn("w:val"), "1")
        o.append(s)
        n.append(o)
    tail = numbering.find(qn("w:numIdMacAtCleanup"))
    if tail is not None:
        tail.addprevious(n)
    else:
        numbering.append(n)
    _next_num += 1
    return _next_num - 1


BULLET_NUM = new_num(BULLET_ABS)

# ---------------------------------------------------------------- cover page
cbody = cover.element.body
import io
logo_rid, _ = doc.part.get_or_add_image(io.BytesIO(cover.part.related_parts["rId7"].blob))
for el in list(cbody):
    if el.tag == qn("w:sectPr"):
        continue
    el = copy.deepcopy(el)
    for blip in el.iter(qn("a:blip")):
        if blip.get(qn("r:embed")) == "rId7":
            blip.set(qn("r:embed"), logo_rid)
    body.insert(len(body) - 1, el)

paras = [docx.text.paragraph.Paragraph(p, doc._body) for p in body.iter(qn("w:p"))]


def replace_text(old, new):
    for p in paras:
        if p.text.strip() == old:
            runs = p.runs
            runs[0].text = new
            runs[0].font.color.rgb = RGBColor(0x00, 0x20, 0x60)
            runs[0].font.italic = False
            for r in runs[1:]:
                r.text = ""
            return
    raise SystemExit(f"cover text not found: {old}")


replace_text("Enter the theme of the Project", THEME)
replace_text("[Insert Project Title Here]", TITLE)

# numbered evaluator rows use a numbering id that the content file lacks: number them as text
for p in body.iter(qn("w:p")):
    ppr = p.find(qn("w:pPr"))
    if ppr is not None and ppr.find(qn("w:numPr")) is not None:
        ppr.remove(ppr.find(qn("w:numPr")))

tables = [docx.table.Table(t, doc._body) for t in body.iter(qn("w:tbl"))]
students, evaluators = tables[0], tables[1]


def fill_cell(cell, text, highlight=False, bold=False):
    p = cell.paragraphs[0]
    for r in p.runs:
        r.text = ""
    r = p.add_run(text)
    r.font.name = "Bookman Old Style"
    r.font.size = Pt(12)
    r.font.bold = bold
    if highlight:
        r.font.highlight_color = 7  # yellow


rows = [("1", "<USN>", "Abhinav Srirangam", "<Prog.>"), ("2", "<USN>", "<Student name>", "<Prog.>"),
        ("3", "<USN>", "<Student name>", "<Prog.>"), ("4", "<USN>", "<Student name>", "<Prog.>")]
for ri, vals in enumerate(rows, start=1):
    for ci, v in enumerate(vals):
        fill_cell(students.rows[ri].cells[ci], v, highlight=v.startswith("<"))
for ri in range(1, len(evaluators.rows)):
    c = evaluators.rows[ri].cells[0]
    fill_cell(c, f"{ri}.")
    c.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER

# ---------------------------------------------------------------- section setup
section = doc.sections[0]
section.different_first_page_header_footer = True
section.first_page_header.is_linked_to_previous = False
section.first_page_footer.is_linked_to_previous = False

# ---------------------------------------------------------------- body helpers
def _add_p(style=None):
    p = doc.add_paragraph(style=style)
    return p


def _runs(p, text, size=None, italic=False):
    for i, part in enumerate(re.split(r"(\*\*[^*]+\*\*)", text)):
        if not part:
            continue
        bold = part.startswith("**")
        r = p.add_run(part[2:-2] if bold else part)
        r.bold = bold or None
        r.italic = italic or None
        if size:
            r.font.size = Pt(size)


def H1(t):
    p = _add_p("Heading 1")
    _runs(p, t.upper())
    return p


def H2(t):
    _runs(_add_p("Heading 2"), t)


def H3(t):
    _runs(_add_p("Heading 3"), t)


def P(t, align=WD_ALIGN_PARAGRAPH.JUSTIFY):
    p = _add_p()
    p.alignment = align
    _runs(p, t)
    return p


def _list(items, num_id):
    for it in items:
        p = _add_p()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.space_after = Pt(3)
        ppr = p._p.get_or_add_pPr()
        numpr = OxmlElement("w:numPr")
        il = OxmlElement("w:ilvl")
        il.set(qn("w:val"), "0")
        ni = OxmlElement("w:numId")
        ni.set(qn("w:val"), str(num_id))
        numpr.append(il)
        numpr.append(ni)
        ppr.insert(0, numpr)
        _runs(p, it)
    doc.paragraphs[-1].paragraph_format.space_after = Pt(8)


def B(items):
    _list(items, BULLET_NUM)


def N(items):
    _list(items, new_num(_abstract("decimal", "%1."), restart=True))


def caption(t):
    p = _add_p()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(10)
    _runs(p, t, size=10.5, italic=True)
    for r in p.runs:
        r.bold = r.bold
    return p


def FIG(name, width_cm, cap):
    p = _add_p()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.line_spacing = 1.0
    p.add_run().add_picture(str(FIGS / name), width=Cm(width_cm))
    caption(cap)


def _cell_shade(cell, hex_):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_)
    va = tcPr.find(qn("w:vAlign"))
    if va is not None:
        va.addprevious(shd)
    else:
        tcPr.append(shd)


def T(headers, rows, widths_cm, cap=None, size=10.5):
    if cap:
        c = caption(cap)
        c.paragraph_format.keep_with_next = True
        c.paragraph_format.space_after = Pt(4)
    t = doc.add_table(rows=1 + len(rows), cols=len(headers))
    t.style = doc.styles["Table Grid"]
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for ri, row in enumerate([headers] + rows):
        for ci, val in enumerate(row):
            cell = t.rows[ri].cells[ci]
            cell.width = Cm(widths_cm[ci])
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            p = cell.paragraphs[0]
            p.paragraph_format.line_spacing = 1.0
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.space_before = Pt(2)
            _runs(p, val, size=size)
            if ri == 0:
                for r in p.runs:
                    r.bold = True
                    r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
                _cell_shade(cell, "002060")
            elif ri % 2 == 0:
                _cell_shade(cell, "EEF3FA")
    grid = t._tbl.tblGrid
    for gc, wcm in zip(grid.findall(qn("w:gridCol")), widths_cm):
        gc.set(qn("w:w"), str(int(wcm * 567)))
    tblPr = t._tbl.tblPr
    tw = tblPr.find(qn("w:tblW"))
    if tw is None:
        tw = OxmlElement("w:tblW")
        tblPr.append(tw)
    tw.set(qn("w:w"), str(int(sum(widths_cm) * 567)))
    tw.set(qn("w:type"), "dxa")
    # repeat header row
    trPr = t.rows[0]._tr.get_or_add_trPr()
    h = OxmlElement("w:tblHeader")
    trPr.append(h)
    sp = _add_p()
    sp.paragraph_format.space_after = Pt(4)
    sp.paragraph_format.line_spacing = 1.0
    return t


# =============================================================================
# FRONT MATTER
# =============================================================================
p = _add_p()
p.add_run().add_break(WD_BREAK.PAGE)

p = _add_p("Heading 1")
p.paragraph_format.page_break_before = False
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
_runs(p, "ABSTRACT")
P("Mechanical keys and PIN codes are still the most common way of securing Indian homes, yet they "
  "can be lost, copied or shared and leave no record of who entered. Commercial smart locks address "
  "some of these issues but are expensive, depend on proprietary apps and are almost always "
  "English-only. This project presents **FaceKey**, a low-cost smart door lock built on a Raspberry Pi "
  "that combines on-device face recognition, liveness detection and a multilingual conversational "
  "assistant on Telegram.")
P("An ultrasonic sensor wakes the camera when a person approaches within 50 cm. Faces are detected "
  "and converted to 128-dimensional embeddings with the dlib ResNet model and matched against enrolled "
  "residents. Before the door opens, the person must blink (eye-aspect-ratio test) or turn their head "
  "slightly, which defeats printed photographs and still phone pictures. Known faces unlock a "
  "fail-secure 12 V solenoid through a relay for ten seconds. Unknown visitors trigger a Telegram "
  "message to the owner containing a photograph, an AI-generated one-line description and Let in / "
  "Deny buttons; without a reply within two minutes the door stays locked, and three failed attempts "
  "within a minute raise an alarm.")
P("The owner controls the system by text or voice note in English, Kannada or Hindi. Voice notes are "
  "transcribed with Whisper, interpreted by a keyword engine backed by a tool-calling large language "
  "model, executed, and answered with a voice note in the same language. Guest passes, recurring "
  "schedules, an access log mirrored to Firebase Firestore and a live web panel complete the system. "
  "The lock is designed to fail secure: it locks on any crash, power loss or shutdown and ignores "
  "commands that arrive while it was offline. The software is validated by 146 automated tests that "
  "run against simulated hardware, and the prototype was verified on a Raspberry Pi with a Pi camera "
  "against real-world scenarios including photo spoofing, unknown visitors, timeouts and power "
  "failure. FaceKey contributes to UN Sustainable Development Goal 11 by making safe, inclusive "
  "home security affordable and accessible in regional languages.")
P("**Keywords:** face recognition, liveness detection, Raspberry Pi, smart lock, IoT, Telegram bot, "
  "large language models, multilingual voice interface, SDG 11.", WD_ALIGN_PARAGRAPH.LEFT)

# table of contents
p = _add_p("Heading 1")
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
_runs(p, "TABLE OF CONTENTS")
p = _add_p()
r = p.add_run()
f1 = OxmlElement("w:fldChar"); f1.set(qn("w:fldCharType"), "begin")
it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = ' TOC \\o "1-2" \\h \\z \\u '
f2 = OxmlElement("w:fldChar"); f2.set(qn("w:fldCharType"), "separate")
r._r.append(f1); r._r.append(it); r._r.append(f2)
r2 = p.add_run("Table of contents – updated automatically when the document is opened in Word.")
r2.italic = True
r3 = p.add_run()
f3 = OxmlElement("w:fldChar"); f3.set(qn("w:fldCharType"), "end")
r3._r.append(f3)
settings = doc.settings.element
uf = OxmlElement("w:updateFields"); uf.set(qn("w:val"), "true")
for tag in ("hdrShapeDefaults", "footnotePr", "endnotePr", "compat", "docVars", "rsids", "mathPr",
            "attachedSchema", "themeFontLang", "clrSchemeMapping", "doNotIncludeSubdocsInStats",
            "doNotAutoCompressPictures", "forceUpgrade", "captions", "readModeInkLockDown",
            "smartTagType", "schemaLibrary", "shapeDefaults", "doNotEmbedSmartTags", "decimalSymbol",
            "listSeparator"):
    anchor = settings.find(qn("w:" + tag))
    if anchor is not None:
        anchor.addprevious(uf)
        break
else:
    settings.append(uf)

# =============================================================================
# 1. INTRODUCTION
# =============================================================================
H1("1. Introduction")
P("The front door is the first line of security for every household, yet the technology protecting "
  "most Indian homes has barely changed in a century. A mechanical key can be duplicated at any "
  "roadside shop, a lost key forces a lock change, and nothing records who came in or when. As "
  "cities grow denser, families increasingly live in apartments and shared housing, rely on domestic "
  "help and receive frequent deliveries, while working members are away for most of the day. Elderly "
  "residents living alone are particularly exposed: they must open the door to strangers without "
  "knowing who is outside.")
P("Advances in computer vision and low-cost embedded computers now make it possible to identify a "
  "person reliably from a camera image on a device costing a few thousand rupees. At the same time, "
  "messaging platforms such as Telegram and modern speech and language models allow a home owner to "
  "interact with a device in natural language, including regional languages, from anywhere in the "
  "world. FaceKey brings these developments together into a single, affordable product.")
P("**FaceKey** is a smart door lock that opens for the faces it knows, asks the owner about everyone "
  "else, and understands English, Kannada and Hindi, typed or spoken. It runs entirely on a Raspberry "
  "Pi with a Pi camera, an ultrasonic proximity sensor, a relay-driven 12 V solenoid lock, status "
  "LEDs, a buzzer and an exit button. Face recognition happens on the device, so face data never "
  "leaves the home; cloud services are used only for messaging, speech recognition and optional "
  "visitor descriptions.")
H2("1.1 Relevance to Sustainable Development Goal 11")
P("UN SDG 11 aims to make cities and human settlements inclusive, safe, resilient and sustainable. "
  "FaceKey supports this goal in three ways: it improves the **safety** of homes by replacing "
  "copyable keys with biometric access and an audit trail; it is **inclusive**, because elderly and "
  "non-English-speaking residents can operate it by voice in their own language; and it is "
  "**resilient**, because the lock fails secure during power cuts and crashes, and its core "
  "functions (face unlock, exit button, fail-safe lock) keep working without internet access.")
H2("1.2 Scope of the Project")
B(["Real-time face recognition and anti-spoofing liveness detection on a Raspberry Pi.",
   "Electromechanical lock control with fail-secure behaviour, LEDs, buzzer and exit button.",
   "Remote visitor approval, guest passes and recurring schedules through a Telegram bot.",
   "Natural-language and voice interaction in English, Kannada and Hindi with voice replies.",
   "Event logging to local storage and Firebase Firestore, and a live web-based door panel.",
   "A hardware simulator, automated test suite and one-command deployment for the Raspberry Pi."])
H2("1.3 Organisation of the Report")
P("Chapter 2 defines the problem and reviews related work. Chapter 3 lists the objectives. Chapter 4 "
  "describes the methodology, and Chapter 5 the planning, design and implementation. Chapter 6 "
  "details the tools and techniques. Chapter 7 presents the early findings and the iterations they "
  "led to, and Chapter 8 the final results and discussion. Chapter 9 describes the prototype, its "
  "development and validation. Chapters 10 to 12 present the conclusion, visuals and outcome of the "
  "work, followed by the references and appendices.")

# =============================================================================
# 2. PROBLEM DEFINITION
# =============================================================================
H1("2. Problem Definition")
H2("2.1 Problem Statement")
P("**To design and build a low-cost, secure and inclusive smart door lock that grants entry to "
  "authorised people by face recognition, cannot be fooled by a photograph, lets the owner admit "
  "visitors remotely, can be operated in regional languages by text or voice, and remains locked "
  "under any failure.**")
P("The problem has several dimensions that existing solutions address only in part:")
B(["**Weak credentials.** Keys, PINs and RFID cards can be lost, copied or shared, and a lock that "
   "accepts them cannot tell who actually used them.",
   "**Spoofing.** Basic face-unlock systems compare a camera image with a stored photo and can be "
   "opened by holding up a printed photograph or a phone screen.",
   "**No remote control.** An owner at work cannot see who is at the door or let in a relative, "
   "a delivery agent or domestic help without being physically present.",
   "**Language and cost barriers.** Commercial smart locks cost several times more than a "
   "Raspberry Pi system, depend on proprietary cloud apps and work almost exclusively in English, "
   "excluding many elderly and regional-language users.",
   "**Unsafe failure modes.** A lock that opens when power fails or software crashes turns any fault "
   "into a security breach."])
P("Home security is a daily concern in Indian cities. A system that solves these problems together, "
  "at a price comparable to a good mechanical lock, would benefit families, elderly residents, "
  "hostels and small offices.")
H2("2.2 Background Information (Literature Review)")
H3("2.2.1 Face detection and recognition")
P("Early practical face detection used the Viola–Jones boosted cascade of Haar-like features [1], "
  "which made real-time detection possible on modest hardware. Dalal and Triggs introduced "
  "Histograms of Oriented Gradients (HOG) [2], which, combined with a linear SVM, gives a more "
  "robust detector and is the default detector in the dlib library [5]. For recognition, the "
  "Eigenfaces method of Turk and Pentland [3] projected faces onto principal components, and Local "
  "Binary Pattern histograms [4] improved robustness to illumination. Both are sensitive to pose and "
  "lighting.")
P("Deep metric learning changed the field. FaceNet [6] trained a convolutional network to map faces "
  "to a compact embedding in which Euclidean distance directly measures similarity, so that "
  "recognition reduces to a nearest-neighbour search. The dlib face recognition model follows the "
  "same principle with a ResNet-based network [7] that produces 128-dimensional embeddings and is "
  "reported to reach 99.38% accuracy on the Labeled Faces in the Wild benchmark [5]. Because "
  "enrolment only requires storing a few embeddings per person, this approach suits an embedded lock "
  "where residents must be added without retraining a model.")
H3("2.2.2 Liveness detection (anti-spoofing)")
P("A recognition system alone accepts any image that looks like an enrolled person. Pan et al. [9] "
  "showed that eye blinks, which a photograph cannot reproduce, are an effective, non-intrusive cue "
  "for anti-spoofing with an ordinary webcam. Soukupová and Čech [10] proposed the Eye Aspect Ratio "
  "(EAR), computed from six facial landmarks per eye, as a simple real-time blink detector; the "
  "landmarks themselves come from the regression-tree shape predictor of Kazemi and Sullivan [8]. "
  "Texture-based and depth-based methods are more robust against video replay but need either "
  "trained classifiers or special sensors, which raise cost and computational load.")
H3("2.2.3 Smart locks and home automation")
P("Commercial smart locks use keypads, RFID cards, Bluetooth phones or fingerprint sensors. Most "
  "connect to a vendor cloud and a proprietary app, and few combine biometric entry with remote "
  "visitor approval. Do-it-yourself Raspberry Pi face locks are common in hobby projects but usually "
  "stop at matching a face and switching a relay: they lack liveness checks, remote approval, "
  "guest management, logging and safe failure behaviour.")
H3("2.2.4 Conversational interfaces and language models")
P("Speech recognition has become robust across languages with large weakly supervised models such "
  "as Whisper [11], which transcribes Kannada and Hindi as well as English. Large language models can "
  "call external tools to act on a user's request [12], [13], which allows a home device to answer "
  "free-form questions such as \"how many times did Ravi come this week?\" by querying its own logs. "
  "Messaging platforms such as Telegram provide a free, secure channel with buttons, photos and voice "
  "notes without building a separate mobile app [14].")
H3("2.2.5 Research gap")
T(["Existing approach", "Limitation", "How FaceKey addresses it"], [
    ["Keys, PINs, RFID cards", "Copyable, shareable, no audit trail", "Biometric entry with a full access log"],
    ["Basic Pi face-unlock projects", "Open for a printed photo; no remote control",
     "Blink / head-turn liveness and Telegram approval"],
    ["Commercial smart locks", "Costly, vendor cloud, English-only",
     "Low-cost Pi, on-device recognition, English / Kannada / Hindi"],
    ["Voice assistants", "Not tied to door hardware or visitor flow",
     "Voice notes drive the lock, logs, guests and schedules"],
    ["Many IoT locks", "Fail open or execute stale commands", "Fail-secure solenoid; stale commands ignored"],
], [4.4, 5.6, 7.0], "Table 2.1: Gaps in existing solutions")

# =============================================================================
# 3. OBJECTIVES
# =============================================================================
H1("3. Objectives")
H2("3.1 Primary Objectives")
N(["Design a face-recognition door lock on a Raspberry Pi that identifies enrolled residents "
   "on the device and unlocks within a few seconds.",
   "Prevent spoofing with printed photographs or phone pictures through a blink-based (or head-turn) "
   "liveness check before every unlock.",
   "Enable the owner to approve or deny unknown visitors remotely through Telegram, with a photograph "
   "and an AI-generated description, and keep the door locked if no answer arrives in two minutes.",
   "Support control by text and voice in English, Kannada and Hindi, replying in the same language "
   "by text and voice note.",
   "Guarantee fail-secure behaviour: the door locks on power loss, crash or shutdown, and commands "
   "sent while the system was offline are never executed later."])
H2("3.2 Secondary Objectives")
N(["Provide time-limited guest passes and recurring schedules (for example, domestic help on "
   "Monday–Saturday from 08:00 to 10:00).",
   "Raise an alarm and notify the owner after three failed or unknown attempts within one minute.",
   "Offer an AI assistant that answers questions about the access log and sends door photos on "
   "request, while always requiring the owner's confirmation before unlocking.",
   "Record every event locally and in Firebase Firestore, and show live status on a web door panel.",
   "Keep the system affordable and reproducible: commodity parts, open-source software, a hardware "
   "simulator for development on a laptop, an automated test suite and a one-command installer."])

# =============================================================================
# 4. METHODOLOGY
# =============================================================================
H1("4. Methodology")
H2("4.1 Approach")
P("FaceKey follows an event-driven, layered architecture (Figure 4.1). The **hardware layer** reads "
  "the ultrasonic sensor and exit button and drives the relay, LEDs and buzzer through the gpiozero "
  "library. The **vision layer** captures frames, detects and recognises faces and checks liveness. "
  "The **decision layer** applies access rules (residents, guest passes, schedules), runs the visitor "
  "approval workflow and counts failed attempts. The **interaction layer** connects the owner through "
  "Telegram, speech recognition, the language model and text-to-speech. Each layer communicates "
  "through queues and callbacks, so the camera loop never waits on the network.")
FIG("fig_architecture.png", 16.5, "Figure 4.1: System architecture of FaceKey")
P("Figure 4.2 shows the door-access workflow. The system idles with the camera off until the "
  "ultrasonic sensor detects a person within 50 cm. The camera then captures frames at up to five "
  "frames per second; each frame is downscaled for speed, faces are detected with HOG and encoded as "
  "128-dimensional vectors, and each encoding is compared with the enrolled encodings. A match "
  "requires a Euclidean distance of at most 0.5 in two consecutive frames, which rejects one-off "
  "false matches. If the person is a resident, or a guest whose pass or schedule is valid, the "
  "liveness check waits up to six seconds for a blink: the mean eye aspect ratio must fall below 0.21 "
  "and rise again above 0.25. Only then is the relay energised for ten seconds.")
FIG("fig_flowchart.png", 14.0, "Figure 4.2: Door-access flowchart")
P("If the face is unknown in three consecutive frames, outside the allowed time, or fails the "
  "liveness check, the owner receives a Telegram message with the photograph, a one-line "
  "description from a vision-language model and Let in / Deny buttons. If the owner does not answer "
  "within two minutes, the door stays locked and the buzzer beeps; three failures within one minute "
  "sound the alarm. In parallel, the owner may send text or voice commands at any time (Figure 4.3); "
  "each is checked against the list of owner Telegram IDs and ignored if older than two minutes.")
FIG("fig_pipeline.png", 16.5, "Figure 4.3: Owner command pipeline")
H2("4.2 Procedures")
P("The project was executed in eight overlapping phases over fourteen weeks (Figure 4.4).")
N(["**Problem study and literature review** – survey of face recognition, anti-spoofing, smart "
   "locks and conversational interfaces; definition of requirements.",
   "**System design** – selection of hardware, software stack and architecture; GPIO pin plan; "
   "access-rule and approval-flow design.",
   "**Hardware procurement and wiring** – assembly of the Pi, camera, sensor, relay, solenoid, LEDs, "
   "buzzer and button; wiring self-test script.",
   "**Face recognition and liveness** – camera abstraction, enrolment, recognition, EAR blink and "
   "head-turn detection.",
   "**Telegram bot and visitor approval** – owner authentication, buttons, photos, timeout and alarm "
   "logic, guest passes and schedules.",
   "**AI assistant, voice and languages** – Whisper transcription, keyword and LLM intent parsing, "
   "tool-calling agent, trilingual messages, voice replies.",
   "**Raspberry Pi deployment and fail-safe service** – installer, systemd service, fail-secure "
   "handling of signals and crashes.",
   "**Testing, validation and documentation** – automated tests, on-device scenario tests, user "
   "guide, report and poster."])
FIG("fig_timeline.png", 16.5, "Figure 4.4: Project timeline (weeks)")
T(["Milestone", "Week", "Deliverable"], [
    ["M1 – Requirements frozen", "3", "Requirement list, architecture, pin plan"],
    ["M2 – Hardware working", "5", "Wired prototype passing the hardware self-test"],
    ["M3 – Face unlock with liveness", "7", "Recognition, blink check and timed unlock"],
    ["M4 – Remote approval", "9", "Telegram visitor flow, guests, schedules, alarm"],
    ["M5 – Multilingual assistant", "11", "Voice notes, three languages, AI agent"],
    ["M6 – Deployed on Raspberry Pi", "12", "Auto-starting, fail-secure service"],
    ["M7 – Validated and documented", "14", "Test results, report, poster, presentation"],
], [6.0, 1.6, 9.4], "Table 4.1: Project milestones")

# =============================================================================
# 5. PROJECT EXECUTION
# =============================================================================
H1("5. Project Execution")
H2("5.1 Planning and Design")
P("Planning began with brainstorming sessions on how a household actually uses its front door: "
  "residents coming and going, relatives visiting, deliveries, domestic help on fixed days, and the "
  "owner being away at work. From these use cases the team derived the requirements and compared "
  "design alternatives for each major decision (Table 5.1).")
T(["Decision", "Options considered", "Choice and reason"], [
    ["Authentication", "Keypad, RFID, fingerprint, face", "Face – contactless, nothing to carry or lose, "
     "works for visitors too"],
    ["Where to recognise", "Cloud API vs on-device", "On-device – privacy, no per-call cost, works offline"],
    ["Owner interface", "Custom app, SMS, WhatsApp, Telegram", "Telegram – free bot API, buttons, photos, "
     "voice notes, no public server needed"],
    ["Anti-spoofing", "Depth camera, IR, texture model, blink", "Blink (EAR) with head-turn fallback – no "
     "extra hardware, fast on a Pi"],
    ["Lock type", "Fail-safe vs fail-secure solenoid", "Fail-secure – stays locked when unpowered"],
    ["Wake-up", "Always-on camera, PIR, ultrasonic", "Ultrasonic – exact distance, camera sleeps when idle"],
    ["AI provider", "Paid APIs vs free tier", "Groq free tier with automatic model fallback; keyword "
     "commands work without AI"],
], [3.2, 5.6, 8.2], "Table 5.1: Key design decisions")
P("The design drafts covered the block diagram (Figure 4.1), the GPIO pin allocation (Table 5.2), the "
  "state machine for visitor approval and the message catalogue in three languages. Particular "
  "attention was paid to electrical safety: the 12 V solenoid circuit is isolated from the Pi by the "
  "relay, a 1N4007 flyback diode absorbs the coil's switching spike, and the ultrasonic sensor is "
  "powered from 3.3 V so that its echo output is safe for the Pi's GPIO pins.")
T(["Component", "Connection (BCM GPIO, physical pin)", "Notes"], [
    ["RCWL-1601 ultrasonic sensor", "TRIG → GPIO5 [29], ECHO → GPIO6 [31], 3.3 V", "Wakes camera < 50 cm"],
    ["Relay module", "IN → GPIO17 [11], 5 V supply", "Active-low by default (configurable)"],
    ["12 V solenoid lock", "Via relay COM / NO, separate 12 V adapter", "Fail-secure; 1N4007 across coil"],
    ["Green LED", "GPIO27 [13] through 330 Ω", "On when unlocked"],
    ["Red LED", "GPIO22 [15] through 330 Ω", "On when locked"],
    ["Active buzzer", "GPIO23 [16]", "Beeps on deny, timeout and alarm"],
    ["Exit button", "GPIO24 [18] to GND, internal pull-up", "Opens the door from inside"],
    ["Pi Camera Module 3", "CSI camera port", "Also supports v1.3 and V2"],
], [4.3, 7.2, 5.5], "Table 5.2: GPIO pin allocation")
H2("5.2 Implementation")
H3("5.2.1 Hardware construction")
P("The prototype was assembled around a Raspberry Pi 5 (the same software runs on a Pi 4 and a Pi "
  "Zero 2 W). The camera ribbon connects to the CSI port, the sensor and button to GPIO inputs, and "
  "the relay, LEDs and buzzer to GPIO outputs (Figure 11.1). The relay switches the 12 V adapter to "
  "the solenoid bolt, so high voltage never touches the Pi. A dedicated script (hwtest.py) checks "
  "every LED, the buzzer, the relay click, the sensor distance, the button and the camera in turn, "
  "which made wiring faults quick to find.")
H3("5.2.2 Software modules")
P("The software is written in Python 3.11 and organised into focused modules (Table 5.3). All "
  "settings come from a single environment file, and an 'auto' mode detects whether the code is "
  "running on a Raspberry Pi; on a laptop it uses a webcam and simulated GPIO pins, so the complete "
  "system can be developed and demonstrated without hardware.")
T(["Module", "Responsibility"], [
    ["main.py", "Starts all components; locks the door on any exit, signal or crash"],
    ["config.py", "Loads every setting from .env; detects Raspberry Pi vs laptop"],
    ["hardware.py", "Relay, LEDs, buzzer, button and sensor via gpiozero; Door.unlock() / lock()"],
    ["camera.py", "Webcam (OpenCV) and Pi camera (picamera2) behind one interface; snapshots"],
    ["recognizer.py", "Face store, HOG detection, 128-D encodings, matching, landmarks"],
    ["liveness.py", "Eye-aspect-ratio blink detector and head-turn (yaw) detector"],
    ["watcher.py", "Sensor → camera → recognise → liveness → door; enrolment; photos on request"],
    ["visitors.py, state.py", "Owner approval flow, two-minute timeout, failed-attempt alarm"],
    ["bot.py", "Telegram long-polling bot, owner check, buttons, voice notes; local web server"],
    ["ai.py, agent.py", "Whisper transcription, intent parsing, vision descriptions, tool-calling agent"],
    ["commands.py, messages.py", "Fixed commands and every reply in English, Kannada and Hindi"],
    ["tts.py", "Voice replies with gTTS, converted to OGG/Opus voice notes"],
    ["db.py", "Local JSON store with Firestore mirror; guests, schedules, access rules"],
    ["panel.py", "Live web door panel with lock state, sensor, camera view and log"],
    ["simulator.py, hwtest.py, enroll.py", "Keyboard simulator, wiring self-test, face-management CLI"],
], [4.8, 12.2], "Table 5.3: Software modules")
H3("5.2.3 Face enrolment and recognition")
P("A new person is enrolled by sending \"enroll <name>\" on Telegram (or with the command-line tool). "
  "The next time that person stands at the camera, five encodings are captured at higher resolution "
  "and saved. During recognition, frames are downscaled to a quarter of their size for speed; the "
  "detected face boxes are scaled back for landmarks and snapshots. Each encoding is compared with "
  "all stored encodings and the closest one within the tolerance of 0.5 is taken as the identity.")
H3("5.2.4 Liveness detection")
P("For each candidate face, the 68 facial landmarks are located and the eye aspect ratio is computed "
  "as EAR = (|p2 − p6| + |p3 − p5|) / (2 |p1 − p4|) for each eye. Open eyes give an EAR of about 0.3; "
  "closed eyes fall below 0.2. A blink is registered when the mean EAR drops below 0.21 and then "
  "returns above 0.25. On the Pi Zero 2 W, which processes only about one frame per second, a blink "
  "can be missed, so a head-turn mode measures the sideways shift of the nose relative to the eyes "
  "instead.")
H3("5.2.5 Visitor approval, guests and schedules")
P("When a visitor is detected, the photograph and buttons are sent to every owner. The first answer "
  "wins; later taps are told the decision has already been made. Guest passes are stored with an "
  "expiry time, and schedules with weekdays and a time window. A guest arriving outside their window "
  "is treated as a visitor, so the owner can still choose to let them in.")
H3("5.2.6 Multilingual assistant and voice replies")
P("Each incoming message is first matched against keyword patterns in all three languages "
  "(for example \"unlock\", \"darwaza kholo\" or the Kannada equivalent), which answers common "
  "commands instantly and without AI. Other messages go to the language model, which either returns "
  "a structured intent or, for open questions, acts as a tool-calling agent with functions such as "
  "fetching logs, taking a photo, adding a guest or setting a schedule. Any unlock the agent proposes "
  "is shown to the owner with a confirmation button. Replies to voice notes are synthesised with "
  "gTTS in the speaker's language and converted to OGG/Opus so they appear as genuine Telegram voice "
  "notes.")
H3("5.2.7 Fail-safe design and deployment")
P("The lock is fail-secure in both hardware and software. The solenoid stays locked without power; "
  "the program locks the door in its exit handler, on SIGTERM and on unhandled exceptions; and a "
  "systemd service restarts it within three seconds. Telegram messages older than two minutes are "
  "discarded at start-up, so a command sent while the device was offline is never executed later. "
  "A setup script installs all dependencies on Raspberry Pi OS, configures swap and the head-turn "
  "liveness mode on the Pi Zero, and enables the service so FaceKey starts on every boot.")

# =============================================================================
# 6. TOOLS AND TECHNIQUES
# =============================================================================
H1("6. Tools and Techniques Used")
H2("6.1 Tools")
T(["Tool", "Type", "Purpose in FaceKey"], [
    ["Raspberry Pi 5 / 4 / Zero 2 W", "Hardware", "Main controller running Raspberry Pi OS (64-bit)"],
    ["Pi Camera Module 3 (v1.3 / V2 supported)", "Hardware", "Captures faces at the door"],
    ["RCWL-1601 ultrasonic sensor", "Hardware", "Measures distance; wakes the camera"],
    ["5 V relay module + 12 V solenoid", "Hardware", "Fail-secure electric bolt switched by the Pi"],
    ["1N4007 diode, LEDs, buzzer, button", "Hardware", "Flyback protection, status, alarm, exit"],
    ["Python 3.11", "Software", "Implementation language"],
    ["OpenCV, picamera2", "Library", "Frame capture and image processing"],
    ["dlib / face_recognition", "Library", "HOG detection, 68 landmarks, 128-D embeddings"],
    ["gpiozero (lgpio)", "Library", "GPIO control with mock pins for testing"],
    ["Telegram Bot API", "Service", "Owner messaging, buttons, photos, voice notes"],
    ["Groq: Whisper, gpt-oss, Qwen-VL", "AI service", "Speech-to-text, intents and agent, visitor descriptions"],
    ["gTTS, PyAV", "Library", "Text-to-speech and OGG/Opus voice-note encoding"],
    ["Flask", "Library", "Local web server for the door panel"],
    ["Firebase Firestore", "Cloud database", "Access logs, users, guests, schedules"],
    ["pytest", "Testing", "146 automated tests with mock pins and fake services"],
    ["systemd, Bash", "Deployment", "Auto-start service and installer"],
    ["Git, VS Code", "Development", "Version control and editing"],
], [5.6, 2.8, 8.6], "Table 6.1: Tools used")
H2("6.2 Techniques")
T(["Technique", "Why it was chosen", "How it was applied"], [
    ["HOG face detection", "Fast and accurate on a CPU, no GPU needed", "Detects faces in downscaled frames"],
    ["Deep metric embeddings", "New people are added without retraining", "128-D vectors, Euclidean distance ≤ 0.5"],
    ["Multi-frame confirmation", "Suppresses single-frame errors", "2 frames for residents, 3 for unknowns"],
    ["Eye Aspect Ratio blink test", "Cheap, real-time anti-spoofing", "EAR < 0.21 then > 0.25 within 6 s"],
    ["Head-turn liveness", "Works at about 1 frame per second", "Nose-to-eye yaw change on the Pi Zero"],
    ["Proximity-triggered vision", "Saves power and CPU, protects privacy", "Camera on only when a person is < 50 cm"],
    ["Hybrid intent parsing", "Instant, offline-capable common commands", "Keyword rules first, LLM for the rest"],
    ["LLM tool calling + human-in-the-loop", "Flexible queries with safe actions", "Agent tools; unlock needs owner tap"],
    ["Fail-secure design", "A fault must never open the door", "Unpowered-locked bolt, exit handlers, stale-message filter"],
    ["Hardware abstraction and mocking", "Develop and test without the Pi", "Mock GPIO, fake Telegram and AI in tests"],
], [4.6, 5.6, 6.8], "Table 6.2: Techniques applied")

# =============================================================================
# 7. PARTIAL RESULTS
# =============================================================================
H1("7. Partial Results")
H2("7.1 Initial Findings")
P("The first integrated build ran face unlock end-to-end on a laptop with simulated pins and then on "
  "the Raspberry Pi. Early trials produced the following observations:")
B(["Recognition of enrolled residents was reliable when the person stood 40–60 cm from the camera in "
   "good light. Fixed-focus cameras (v1.3, V2) produced blurred faces when people stood too close.",
   "A printed photograph of an enrolled resident was recognised as that resident by the matching step "
   "alone, confirming that liveness detection was essential.",
   "On the Pi Zero 2 W the pipeline processed about one frame per second, too slow to capture a blink "
   "reliably, while the Pi 4 and Pi 5 handled the blink check comfortably.",
   "The relay board did not always release when driven by the Pi's 3.3 V output in its default "
   "configuration.",
   "Compiling dlib from source on the Pi took around twenty minutes per installation.",
   "When the device was switched off, commands sent to the bot in the meantime were delivered on "
   "start-up – including old unlock commands.",
   "Free-tier AI requests were occasionally rate-limited for a minute at a time."])
H2("7.2 Iterative Improvements")
T(["Observation", "Improvement", "Rationale"], [
    ["Photo spoofing possible", "Blink liveness before every unlock; owner decides on failure",
     "A photograph cannot blink; a human fallback avoids locking out residents"],
    ["Pi Zero too slow for blinks", "Head-turn liveness mode set automatically on the Zero",
     "A head turn lasts long enough to be seen at 1 frame per second"],
    ["Single-frame false matches", "Require the same identity in 2 consecutive frames",
     "Random mismatches rarely repeat"],
    ["Relay not releasing", "Configurable active-low / active-high relay and buzzer",
     "Supports common relay boards without rewiring"],
    ["Old commands replayed", "Ignore messages older than two minutes",
     "An offline period must never cause a delayed unlock"],
    ["Slow dlib installation", "Prebuilt dlib-bin wheels and apt packages",
     "Installation in minutes instead of a long compile"],
    ["AI rate limits", "Keyword engine first; automatic model fallback",
     "Core commands never depend on the AI service"],
    ["Text-only replies", "Voice-note replies in the speaker's language",
     "More natural for elderly and regional-language users"],
], [4.0, 6.0, 7.0], "Table 7.1: Improvements made after initial findings")

# =============================================================================
# 8. RESULTS AND DISCUSSION
# =============================================================================
H1("8. Results and Discussion")
H2("8.1 Final Results")
P("The completed prototype was validated on the Raspberry Pi against the scenarios that matter at a "
  "real front door. Table 8.1 lists each scenario, the expected behaviour and the observed result; "
  "every scenario behaved as designed.")
T(["Scenario", "Expected behaviour", "Observed result"], [
    ["Enrolled resident approaches", "Recognise, require blink, unlock 10 s, re-lock",
     "Unlocked after blink; re-locked after 10 s; owner notified"],
    ["Printed photo / phone picture", "Must not unlock", "No blink detected; door stayed locked; owner alerted"],
    ["Unknown visitor", "Owner asked with photo and buttons", "Photo, AI description, Let in / Deny received"],
    ["Owner taps Let in", "Unlock for 10 s", "Door unlocked; event logged with owner's name"],
    ["No reply within 2 minutes", "Stay locked, buzzer", "Remained locked; buzzer sounded"],
    ["3 failures within 1 minute", "Alarm and alert", "Alarm sounded; alert with photo sent"],
    ["Guest inside / outside schedule", "Unlock inside window, ask owner outside",
     "Unlocked inside window; owner asked outside"],
    ["Voice note in Kannada / Hindi", "Transcribe, act, reply in same language",
     "Command executed; voice-note reply in same language"],
    ["Message from non-owner", "Ignore", "Ignored and logged"],
    ["Command sent while offline", "Not executed later", "Discarded at start-up"],
    ["Power cut / software crash", "Door stays locked", "Solenoid de-energised; door locked"],
    ["Exit button pressed", "Unlock from inside", "Door unlocked for 10 s"],
], [4.6, 5.6, 6.8], "Table 8.1: Scenario test results")
P("The software is covered by 146 automated tests across all modules (Figure 8.1). They run against "
  "mock GPIO pins and fake Telegram and AI services, so the complete logic – from sensor reading to "
  "Telegram reply – is checked in about a minute on a laptop without any hardware or internet "
  "access.")
FIG("fig_tests.png", 15.0, "Figure 8.1: Automated tests by module (146 in total)")
T(["Parameter", "Value"], [
    ["Wake-up distance", "50 cm"],
    ["Recognition rate cap", "5 frames per second (camera on for 15 s per wake-up)"],
    ["Match tolerance", "Euclidean distance ≤ 0.5"],
    ["Confirmation", "2 consecutive frames (known), 3 (unknown)"],
    ["Liveness window", "6 s; EAR closed < 0.21, open > 0.25"],
    ["Unlock duration", "10 s (maximum 30 s)"],
    ["Visitor approval timeout", "120 s"],
    ["Alarm trigger", "3 failed attempts within 60 s"],
    ["Snapshot retention", "24 hours"],
    ["Enrolment", "5 encodings per person"],
    ["Languages", "English, Kannada, Hindi (text and voice)"],
], [6.0, 11.0], "Table 8.2: Operating parameters of the prototype")
H2("8.2 Discussion")
P("**Objectives met.** All primary objectives were achieved. Residents are recognised on the device "
  "and admitted within seconds; photographs and still phone pictures are rejected by the liveness "
  "check; unknown visitors reach the owner with enough context to decide; the system can be operated "
  "by voice in three languages; and the door locks under every fault tested. The secondary objectives "
  "– guest passes, schedules, alarm, AI assistant, logging, panel and reproducible deployment – were "
  "also met.")
P("**Significance.** FaceKey shows that the combination of biometric entry, anti-spoofing, remote "
  "approval and a multilingual voice interface, usually found only in expensive commercial products "
  "or not at all, can be built from commodity parts. Because recognition is on-device and the core "
  "functions work offline, the system remains useful and private even with an unreliable internet "
  "connection.")
P("**Unexpected outcomes.** The keyword engine, introduced as a fallback for AI outages, ended up "
  "handling most everyday commands on its own, making the system faster and more robust than an "
  "AI-only design. Voice replies in the user's language, initially a minor feature, proved to be one "
  "of the most natural ways to interact with the lock.")
P("**Limitations.** The blink check stops photographs and still images, but a video of an enrolled "
  "person could still pass; an infrared or depth camera would close this gap. Telegram, AI "
  "descriptions and voice replies require internet access, and AI descriptions send the visitor's "
  "photo to a cloud service. Fixed-focus cameras require the person to stand 40–60 cm away in "
  "reasonable light.")

# =============================================================================
# 9. PROTOTYPE
# =============================================================================
H1("9. Prototype (Hardware/Software)")
H2("9.1 Prototype Description")
P("The FaceKey prototype is a complete door-access unit: a Raspberry Pi with a camera and ultrasonic "
  "sensor mounted at the door, a relay-driven 12 V fail-secure solenoid bolt, red and green status "
  "LEDs, a buzzer and an inside exit button, controlled by the FaceKey software and paired with a "
  "Telegram bot on the owner's phone.")
T(["Specification", "Detail"], [
    ["Controller", "Raspberry Pi 5 (also Pi 4, Pi Zero 2 W)"],
    ["Camera", "Pi Camera Module 3 via CSI (v1.3 and V2 supported)"],
    ["Proximity sensor", "RCWL-1601 ultrasonic, 3.3 V, 2–200 cm range"],
    ["Lock", "12 V fail-secure solenoid via 5 V relay, 1N4007 flyback diode"],
    ["Power", "Pi USB-C supply (27 W on Pi 5); separate 12 V adapter for the lock"],
    ["Indicators", "Green LED (unlocked), red LED (locked), active buzzer"],
    ["Connectivity", "Wi-Fi; Telegram Bot API by long polling (no public IP needed)"],
    ["Software", "Python 3.11 on Raspberry Pi OS 64-bit; systemd service"],
    ["Data", "Local JSON with Firebase Firestore mirror"],
    ["Interfaces", "Telegram (text, voice, buttons), web panel, command-line tools"],
], [4.5, 12.5], "Table 9.1: Prototype specifications")
P("**Features:** face unlock with liveness; remote visitor approval with photo and AI description; "
  "alarm after repeated failures; guest passes and recurring schedules; photos on request; logs and "
  "natural-language questions about them; enrolment over Telegram; trilingual text and voice "
  "interaction with voice replies; live web panel; and fail-secure operation.")
H2("9.2 Development Process")
P("Development followed short iterations: each feature was built and tested on a laptop using the "
  "hardware simulator, then verified on the Raspberry Pi. The main challenges and their solutions "
  "are summarised in Table 9.2.")
T(["Challenge", "How it was overcome"], [
    ["Keeping the camera loop responsive while calling slow network services",
     "Network calls run on worker threads through queues; the vision loop never blocks"],
    ["Running the same code on a Mac and three Pi models",
     "Camera and GPIO abstractions with automatic detection of the platform"],
    ["Accurate blink detection at low frame rates", "Head-turn mode for the Pi Zero; tuned EAR thresholds"],
    ["Safe AI actions", "Agent tools cannot unlock directly; unlocks require an owner tap"],
    ["Natural Kannada and Hindi replies", "Hand-written message catalogue in three languages plus gTTS voice"],
    ["Testing without hardware or internet", "Mock GPIO pins and fake Telegram / AI clients in pytest"],
    ["Reliable unattended operation", "systemd restart policy, fail-secure exit handling, stale-message filter"],
], [7.5, 9.5], "Table 9.2: Development challenges and solutions")
H2("9.3 Testing and Validation")
P("Validation was carried out at three levels:")
N(["**Automated tests** – 146 pytest tests cover hardware control, recognition storage, liveness, "
   "visitor state, schedules, the Telegram bot, commands, messages in all three languages, AI "
   "fallbacks, the agent and the panel. They are run after every change.",
   "**Hardware self-test** – hwtest.py exercises each LED, the buzzer, the relay, the sensor, the "
   "button and the camera on the assembled prototype.",
   "**Scenario testing on the device** – the twelve real-world scenarios in Table 8.1 were performed "
   "at the door with residents, unknown visitors, printed photos, phone pictures, voice notes in each "
   "language, network disconnection and power removal."])
P("Observations from these trials fed directly into the improvements in Table 7.1, notably the "
  "head-turn mode, the stale-message filter, configurable relay polarity and voice replies.")

# =============================================================================
# 10. CONCLUSION
# =============================================================================
H1("10. Conclusion")
H2("10.1 Summary")
P("This project addressed the weakness, inflexibility and inaccessibility of conventional door locks "
  "by building FaceKey, a Raspberry Pi smart lock with on-device face recognition, blink-based "
  "liveness detection, remote visitor approval and a multilingual voice assistant. All primary and "
  "secondary objectives were met: residents are admitted quickly, photographs are rejected, visitors "
  "are handled remotely, the system speaks English, Kannada and Hindi, and the door stays locked "
  "under every fault. The prototype passed all scenario tests on the device and 146 automated tests, "
  "and it can be reproduced from commodity parts with a single installation script. FaceKey "
  "demonstrates that safe and inclusive home security, in line with SDG 11, can be affordable.")
H2("10.2 Personal Reflection")
for who in ("Abhinav Srirangam", "<Student 2 name>", "<Student 3 name>"):
    H3(who)
    P("Working on FaceKey showed how a real product is more than a working algorithm. Getting face "
      "recognition to run was only the first step; making it safe against photographs, usable by "
      "someone who speaks only Kannada or Hindi, and dependable during a power cut required thinking "
      "about the people who use it and about every way it could fail. The project strengthened my "
      "understanding of embedded systems, computer vision and software design, and taught me the value "
      "of testing, iteration and teamwork when building something others will rely on.")

# =============================================================================
# 11. VISUALS
# =============================================================================
H1("11. Visuals")
P("The figures below complement the architecture, flowchart, pipeline, timeline and test charts "
  "presented in earlier chapters.")
FIG("fig_wiring.png", 16.0, "Figure 11.1: Wiring of the FaceKey prototype (BCM GPIO, physical pin)")
T(["Owner says or sends", "Result"], [
    ["status · /status", "Lock state, who is near, any waiting visitor, with lock / unlock buttons"],
    ["unlock · lock · \"darwaza kholo\" · Kannada \"close the door\"", "Open for 10 s / lock now"],
    ["photo · /photo", "Picture from the door camera with faces named"],
    ["yes / no (in any of the three languages)", "Answer a waiting visitor"],
    ["logs · \"who came today\"", "Access history"],
    ["add guest Ravi 5 · remove guest Ravi · list guests", "Guest passes"],
    ["/schedule Lakshmi mon-sat 08:00-10:00", "Recurring access"],
    ["enroll Priya", "Captures five samples of Priya's face at the door"],
    ["\"How often did Ravi come this week?\"", "AI assistant answers from the access log"],
], [8.0, 9.0], "Table 11.1: Telegram interaction examples")

# =============================================================================
# 12. OUTCOME
# =============================================================================
H1("12. Outcome of the Work")
P("**Product development.** The outcome of this work is a fully functional, deployable smart door "
  "lock product. The hardware can be assembled from commodity components, and the software installs "
  "on a Raspberry Pi with one command and runs as an auto-starting, self-restarting service. The "
  "product is suitable for homes, hostels, paying-guest accommodation and small offices.")
P("The following documents accompany the product:")
B(["Complete source code with configuration template and installer.",
   "User and deployment guide covering wiring, Telegram set-up, Raspberry Pi installation, daily use "
   "and troubleshooting.",
   "Automated test suite (146 tests) and hardware self-test script.",
   "Project poster and presentation."])
P("**Future scope.** An infrared or depth camera to stop video replay attacks; a multi-door version "
  "for apartment complexes with a shared visitor desk; an offline speech model so voice commands work "
  "without internet; and a dedicated mobile app. The novel combination of on-device recognition, "
  "liveness, human-in-the-loop AI actions and multilingual voice control also forms a basis for a "
  "conference publication.")

# =============================================================================
# REFERENCES
# =============================================================================
H1("References")
refs = [
    "P. Viola and M. Jones, \"Rapid object detection using a boosted cascade of simple features,\" in "
    "Proc. IEEE CVPR, 2001, pp. I-511–I-518.",
    "N. Dalal and B. Triggs, \"Histograms of oriented gradients for human detection,\" in Proc. IEEE "
    "CVPR, 2005, pp. 886–893.",
    "M. Turk and A. Pentland, \"Eigenfaces for recognition,\" J. Cognitive Neuroscience, vol. 3, no. 1, "
    "pp. 71–86, 1991.",
    "T. Ahonen, A. Hadid and M. Pietikäinen, \"Face description with local binary patterns: Application "
    "to face recognition,\" IEEE Trans. PAMI, vol. 28, no. 12, pp. 2037–2041, 2006.",
    "D. E. King, \"Dlib-ml: A machine learning toolkit,\" J. Machine Learning Research, vol. 10, "
    "pp. 1755–1758, 2009. Model documentation: dlib.net.",
    "F. Schroff, D. Kalenichenko and J. Philbin, \"FaceNet: A unified embedding for face recognition and "
    "clustering,\" in Proc. IEEE CVPR, 2015, pp. 815–823.",
    "K. He, X. Zhang, S. Ren and J. Sun, \"Deep residual learning for image recognition,\" in Proc. IEEE "
    "CVPR, 2016, pp. 770–778.",
    "V. Kazemi and J. Sullivan, \"One millisecond face alignment with an ensemble of regression trees,\" "
    "in Proc. IEEE CVPR, 2014, pp. 1867–1874.",
    "G. Pan, L. Sun, Z. Wu and S. Lao, \"Eyeblink-based anti-spoofing in face recognition from a generic "
    "webcamera,\" in Proc. IEEE ICCV, 2007.",
    "T. Soukupová and J. Čech, \"Real-time eye blink detection using facial landmarks,\" in Proc. 21st "
    "Computer Vision Winter Workshop, 2016.",
    "A. Radford, J. W. Kim, T. Xu, G. Brockman, C. McLeavey and I. Sutskever, \"Robust speech recognition "
    "via large-scale weak supervision,\" in Proc. ICML, 2023.",
    "T. Schick et al., \"Toolformer: Language models can teach themselves to use tools,\" in Proc. "
    "NeurIPS, 2023.",
    "S. Yao et al., \"ReAct: Synergizing reasoning and acting in language models,\" in Proc. ICLR, 2023.",
    "Telegram, \"Telegram Bot API,\" core.telegram.org/bots/api.",
    "Raspberry Pi Ltd, \"The Picamera2 library\" and \"gpiozero documentation,\" raspberrypi.com, "
    "gpiozero.readthedocs.io.",
    "United Nations, \"Goal 11: Make cities and human settlements inclusive, safe, resilient and "
    "sustainable,\" sdgs.un.org/goals/goal11.",
]
num = new_num(REF_ABS, restart=True)
for r_ in refs:
    p = _add_p()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.line_spacing = 1.15
    p.paragraph_format.space_after = Pt(4)
    ppr = p._p.get_or_add_pPr()
    numpr = OxmlElement("w:numPr")
    il = OxmlElement("w:ilvl"); il.set(qn("w:val"), "0")
    ni = OxmlElement("w:numId"); ni.set(qn("w:val"), str(num))
    numpr.append(il); numpr.append(ni)
    ppr.insert(0, numpr)
    _runs(p, r_)

doc.core_properties.title = TITLE
doc.core_properties.subject = "Experiential Learning Report, RV College of Engineering"
doc.save(OUT)
print("saved", OUT)
