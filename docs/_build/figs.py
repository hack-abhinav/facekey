"""Report figures for FaceKey (matplotlib)."""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Polygon

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
NAVY, GOLD, ICE, CREAM = "#002060", "#FFC000", "#DEEAF6", "#FFF2CC"
GREEN_F, GREEN_L, RED_F, RED_L, GREY = "#E2F0D9", "#38761D", "#FBE4E4", "#A61B1B", "#5A6270"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})


def canvas(w, h):
    fig, ax = plt.subplots(figsize=(w, h), dpi=200)
    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.axis("off")
    return fig, ax


def rbox(ax, x, y, w, h, text, fill=ICE, edge=NAVY, size=9.5, bold=False, color="#111"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.08",
                                fc=fill, ec=edge, lw=1.3))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=size,
            fontweight="bold" if bold else "normal", color=color, wrap=True)


def diamond(ax, cx, cy, w, h, text, size=9):
    ax.add_patch(Polygon([(cx, cy + h / 2), (cx + w / 2, cy), (cx, cy - h / 2), (cx - w / 2, cy)],
                         closed=True, fc=CREAM, ec=NAVY, lw=1.3))
    ax.text(cx, cy, text, ha="center", va="center", fontsize=size)


def arrow(ax, x1, y1, x2, y2, label=None, lc=NAVY, lpos=None):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                arrowprops=dict(arrowstyle="-|>", color=NAVY, lw=1.4, shrinkA=0, shrinkB=0))
    if label:
        lx, ly = lpos or ((x1 + x2) / 2 + 0.12, (y1 + y2) / 2)
        ax.text(lx, ly, label, fontsize=8.5, fontweight="bold", color=lc, ha="left", va="center")


def save(fig, name):
    fig.savefig(OUT / name, bbox_inches="tight", pad_inches=0.08, facecolor="white")
    plt.close(fig)


# ---------------------------------------------------------------- architecture
fig, ax = canvas(9, 5.6)
def group(x, y, w, h, title):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.12",
                                fc="#F7F9FC", ec=GREY, lw=1, ls="--"))
    ax.text(x + 0.12, y + h - 0.22, title, fontsize=10, fontweight="bold", color=NAVY, va="center")

group(0.1, 0.1, 2.7, 5.4, "Door hardware")
for i, t in enumerate(["RCWL-1601\nultrasonic sensor", "Pi Camera\nModule 3", "Exit button",
                       "Relay + 12 V\nsolenoid lock", "LEDs + buzzer"]):
    rbox(ax, 0.3, 4.35 - i * 0.98, 2.3, 0.78, t)
group(3.1, 0.1, 3.0, 5.4, "Raspberry Pi – FaceKey")
for i, t in enumerate(["hardware.py – GPIO, Door\nlock / unlock, fail-secure",
                       "watcher.py – sensor → camera\n→ recognise → liveness",
                       "recognizer.py + liveness.py\n128-D encodings, EAR blink",
                       "visitors.py + state.py\napproval, timeout, alarm",
                       "bot.py · agent.py · ai.py\nTelegram, intents, AI tools"]):
    rbox(ax, 3.3, 4.35 - i * 0.98, 2.6, 0.78, t, size=8.6)
group(6.4, 0.1, 2.5, 5.4, "Cloud services")
for i, t in enumerate(["Telegram Bot API\n(owner phones)", "Groq Whisper\nspeech-to-text",
                       "Groq LLM + Qwen-VL\nintent, agent, vision", "gTTS voice replies",
                       "Firebase Firestore\naccess logs"]):
    rbox(ax, 6.6, 4.35 - i * 0.98, 2.1, 0.78, t, fill=CREAM)
for i in range(5):
    y = 4.74 - i * 0.98
    ax.annotate("", xy=(3.3, y), xytext=(2.6, y),
                arrowprops=dict(arrowstyle="<|-|>", color=NAVY, lw=1.2))
    ax.annotate("", xy=(6.6, y), xytext=(5.9, y),
                arrowprops=dict(arrowstyle="<|-|>", color=NAVY, lw=1.2))
save(fig, "fig_architecture.png")

# ---------------------------------------------------------------- flowchart
fig, ax = canvas(8.2, 10.6)
L, LW, R, RW = 0.3, 3.6, 4.5, 3.4
lc, rc = L + LW / 2, R + RW / 2
rbox(ax, L, 9.85, LW, 0.6, "Idle: locked, red LED on, sensor polling", fill="#EEF1F5")
arrow(ax, lc, 9.85, lc, 9.55)
diamond(ax, lc, 9.0, 3.0, 1.1, "Person within\n50 cm?")
ax.plot([lc - 1.5, 0.12, 0.12], [9.0, 9.0, 10.15], color=NAVY, lw=1.4); arrow(ax, 0.12, 10.15, L, 10.15)
ax.text(0.2, 9.15, "No", fontsize=8.5, color=RED_L, fontweight="bold")
arrow(ax, lc, 8.45, lc, 8.15, "Yes", GREEN_L)
rbox(ax, L, 7.55, LW, 0.6, "Wake camera, capture frames (≤ 5 fps)")
arrow(ax, lc, 7.55, lc, 7.25)
rbox(ax, L, 6.45, LW, 0.8, "Detect face, compute 128-D encoding,\ncompare with enrolled faces (≤ 0.5)")
arrow(ax, lc, 6.45, lc, 6.15)
diamond(ax, lc, 5.6, 3.3, 1.1, "Same known face\n2 frames & allowed now?")
arrow(ax, lc, 5.05, lc, 4.75, "Yes", GREEN_L)
rbox(ax, L, 4.05, LW, 0.7, "Liveness: wait up to 6 s for a blink\n(EAR < 0.21 → > 0.25) or head turn")
arrow(ax, lc, 4.05, lc, 3.75)
diamond(ax, lc, 3.2, 2.6, 1.1, "Live person?")
arrow(ax, lc, 2.65, lc, 2.35, "Yes", GREEN_L)
rbox(ax, L, 1.6, LW, 0.75, "Unlock: relay on for 10 s, green LED,\nowner notified, event logged", fill=GREEN_F, edge=GREEN_L)
arrow(ax, lc, 1.6, lc, 1.3)
rbox(ax, L, 0.6, LW, 0.7, "Re-lock automatically; camera sleeps\nwhen nobody is near")
# right lane
rbox(ax, R, 5.15, RW, 0.9, "Notify owner on Telegram: photo,\nAI one-line description,\n'Let in' / 'Deny' buttons", fill=CREAM)
arrow(ax, lc + 1.65, 5.6, R, 5.6, "No", RED_L, (lc + 1.75, 5.78))
ax.plot([lc + 1.3, 4.2, 4.2], [3.2, 3.2, 5.35], color=NAVY, lw=1.4)
arrow(ax, 4.2, 5.35, R, 5.35)
ax.text(lc + 1.35, 3.33, "No", fontsize=8.5, color=RED_L, fontweight="bold")
arrow(ax, rc, 5.15, rc, 4.6)
diamond(ax, rc, 4.0, 3.1, 1.2, "Owner taps Let in\nwithin 2 minutes?")
ax.plot([rc, rc], [3.4, 1.98], color=NAVY, lw=1.4)
arrow(ax, rc, 1.98, L + LW, 1.98)
ax.text(rc - 0.45, 2.9, "Yes", fontsize=8.5, color=GREEN_L, fontweight="bold")
ax.plot([rc + 1.55, 7.95], [4.0, 4.0], color=NAVY, lw=1.4)
arrow(ax, 7.95, 4.0, 7.95, 3.0)
ax.text(rc + 1.05, 4.35, "Deny /\ntimeout", fontsize=8.5, color=RED_L, fontweight="bold")
rbox(ax, 6.5, 0.6, 1.65, 2.4, "Stay locked,\nbuzzer beeps.\n\n3 failures in\n1 minute →\nalarm + photo\nalert", fill=RED_F, edge=RED_L, size=9)
save(fig, "fig_flowchart.png")

# ---------------------------------------------------------------- command pipeline
fig, ax = canvas(10.6, 2.6)
steps = [("Owner message", "text or voice note in\nEnglish, Kannada\nor Hindi"),
         ("Speech-to-text", "Groq Whisper\n(voice notes only)"),
         ("Understand", "keyword rules first,\nthen LLM intent / agent"),
         ("Act", "door · photo · logs\nguests · schedules"),
         ("Reply", "text + voice note in\nthe same language")]
w, g = 1.9, 0.25
for i, (h, s) in enumerate(steps):
    x = 0.05 + i * (w + g)
    ax.add_patch(FancyBboxPatch((x, 0.3), w, 1.9, boxstyle="round,pad=0,rounding_size=0.1",
                                fc=ICE if i % 2 == 0 else CREAM, ec=NAVY, lw=1.3))
    ax.text(x + w / 2, 1.75, h, ha="center", fontsize=10.5, fontweight="bold", color=NAVY)
    ax.text(x + w / 2, 1.0, s, ha="center", va="center", fontsize=8.8)
    if i < 4:
        arrow(ax, x + w, 1.25, x + w + g, 1.25)
ax.text(5.3, 0.08, "Unlock requests chosen by the AI assistant always wait for an owner tap; "
        "messages older than 2 minutes are ignored.", ha="center", fontsize=8.5, style="italic", color=GREY)
save(fig, "fig_pipeline.png")

# ---------------------------------------------------------------- wiring
fig, ax = canvas(9, 5.2)
rbox(ax, 3.4, 0.4, 2.2, 4.4, "", fill="#E8F0E8", edge="#2E5E2E")
ax.text(4.5, 4.5, "Raspberry Pi\n(BCM GPIO)", ha="center", va="center", fontsize=10.5, fontweight="bold", color="#2E5E2E")
left = [("RCWL-1601 TRIG", "GPIO5 [29]"), ("RCWL-1601 ECHO", "GPIO6 [31]"),
        ("Exit button", "GPIO24 [18]"), ("Pi Camera", "CSI port")]
right = [("Relay IN", "GPIO17 [11]"), ("Green LED (330 Ω)", "GPIO27 [13]"),
         ("Red LED (330 Ω)", "GPIO22 [15]"), ("Active buzzer", "GPIO23 [16]")]
for i, (n, pin) in enumerate(left):
    y = 3.7 - i * 0.95
    rbox(ax, 0.2, y - 0.3, 2.3, 0.6, n)
    ax.plot([2.5, 3.4], [y, y], color=NAVY, lw=1.4)
    ax.text(3.5, y, pin, fontsize=8.5, va="center", color="#2E5E2E")
for i, (n, pin) in enumerate(right):
    y = 3.7 - i * 0.95
    rbox(ax, 6.5, y - 0.3, 2.3, 0.6, n, fill=CREAM)
    ax.plot([5.6, 6.5], [y, y], color=NAVY, lw=1.4)
    ax.text(5.5, y, pin, fontsize=8.5, va="center", ha="right", color="#2E5E2E")
ax.text(4.5, 0.08, "Relay contacts switch a separate 12 V supply to the fail-secure solenoid "
        "(1N4007 diode across the coil); 12 V never reaches the Pi.", ha="center", fontsize=8.3,
        style="italic", color=GREY)
save(fig, "fig_wiring.png")

# ---------------------------------------------------------------- timeline
phases = [("Problem study & literature review", 1, 2), ("Requirements & system design", 2, 3),
          ("Hardware procurement & wiring", 3, 5), ("Face recognition & liveness", 4, 7),
          ("Telegram bot & visitor approval", 6, 9), ("AI assistant, voice, languages", 8, 11),
          ("Pi deployment & fail-safe service", 10, 12), ("Testing, validation & documentation", 11, 14)]
fig, ax = plt.subplots(figsize=(9, 3.6), dpi=200)
for i, (n, s, e) in enumerate(phases):
    ax.barh(i, e - s + 1, left=s - 0.5, color=NAVY if i % 2 == 0 else GOLD, height=0.6)
ax.set_yticks(range(len(phases)), [p[0] for p in phases], fontsize=9)
ax.invert_yaxis()
ax.set_xticks(range(1, 15), [f"W{i}" for i in range(1, 15)], fontsize=8.5)
ax.set_xlim(0.4, 14.6)
ax.set_xlabel("Week", fontsize=9)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
ax.grid(axis="x", color="#DDD", lw=0.6)
ax.set_axisbelow(True)
save(fig, "fig_timeline.png")

# ---------------------------------------------------------------- tests per module
tests = [("AI keyword fallback", 41), ("Telegram bot", 17), ("Agent, bot & panel", 15),
         ("Watcher pipeline", 11), ("AI intents & vision", 11), ("Liveness & schedules", 11),
         ("Visitor state", 10), ("Face store & DB", 9), ("Hardware & fail-safe", 8),
         ("Commands", 6), ("Messages (en/kn/hi)", 5), ("Pi camera", 2)]
fig, ax = plt.subplots(figsize=(8, 3.8), dpi=200)
names = [t[0] for t in tests][::-1]
vals = [t[1] for t in tests][::-1]
bars = ax.barh(names, vals, color=NAVY, height=0.62)
for b, v in zip(bars, vals):
    ax.text(v + 0.5, b.get_y() + b.get_height() / 2, str(v), va="center", fontsize=8.5, color="#222")
ax.set_xlabel("Automated tests (146 in total)", fontsize=9)
ax.tick_params(labelsize=8.5)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
ax.set_xlim(0, 46)
save(fig, "fig_tests.png")

fig, ax = plt.subplots(figsize=(5.2, 3.3), dpi=220)
top = tests[:6][::-1]
bars = ax.barh([t[0] for t in top], [t[1] for t in top], color=NAVY, height=0.6)
for b, v in zip(bars, [t[1] for t in top]):
    ax.text(v + 0.6, b.get_y() + b.get_height() / 2, str(v), va="center", fontsize=11)
ax.set_title("Automated tests – top modules (146 in total)", fontsize=12, color=NAVY, loc="left")
ax.tick_params(labelsize=11)
ax.set_xticks([])
for s_ in ("top", "right", "bottom"):
    ax.spines[s_].set_visible(False)
ax.set_xlim(0, 47)
save(fig, "fig_tests_slide.png")
print("ok")
