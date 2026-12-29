# FaceKey: smart face-recognition door lock (SDG 11)

A door lock that opens for the faces it knows, asks the owner on **Telegram** about
everyone else, and understands **English, ಕನ್ನಡ and हिन्दी**, typed or spoken.
Built for a Raspberry Pi (5, 4 or Zero 2 W) with any Pi camera (v1.3, V2 or Module 3),
and fully runnable on a Mac with simulated hardware.

## What it does

| | |
|---|---|
| 🙂 **Face unlock** | The ultrasonic sensor wakes the camera when someone is within 50 cm. A known face, seen twice in a row and passing the **blink check**, unlocks the door for 10 s, then it re-locks. |
| 👁️ **Anti-spoofing** | The door won't open for a photo or phone picture: the person must blink (Pi Zero: turn their head slightly). If they don't, the owner decides. |
| 👤 **Visitor approval** | An unknown face sends the owner a photo with **✅ Let in / ❌ Deny** buttons, plus an AI one-line description ("a man in a blue shirt holding a parcel"). No answer in 2 min means the door stays locked and the buzzer beeps. |
| 🚨 **Alarm** | 3 failed or unknown attempts within 1 minute sound the buzzer alarm and send an alert with the photo. |
| 🗓️ **Guests & schedules** | Time-limited guest passes ("give Ravi access for 3 hours") and recurring access ("maid Lakshmi Mon–Sat 8–10 am"). Outside those times, the owner is asked. |
| 🎤 **Voice in, voice out** | Voice notes in Kannada, Hindi or English are transcribed (Whisper), carried out, and answered **with a voice note in the same language**. |
| 🤖 **AI assistant** | Free-form requests: "send me a photo of the door", "who's outside, describe them", "how many times did Ravi come this week?". Any unlock it decides on needs a ✅ tap. |
| 🛡️ **Fail-safe** | Crash, Ctrl+C, power cut or `systemctl stop`: the door locks. Commands sent while FaceKey was offline are never run later. Only owners' Telegram IDs are obeyed. |
| 📊 **Logs** | Every event goes to a local JSON file and, optionally, Firestore (`access_logs`, `users`, `guests`, `schedules`, `pending_approvals`). |
| 🖥️ **Door panel** | A live web page with the lock, LEDs, sensor, camera view with named face boxes, and the access log. |

```
 HC-SR04 ────wake──▶ camera ──▶ face_recognition ──▶ blink check ──▶ relay ▶ 12 V solenoid
  (< 50 cm)       (Pi camera)     (tolerance 0.5)                    LEDs, buzzer
                                       │ unknown / not allowed now
                                       ▼
 Telegram  ◀── photo + ✅/❌ + AI description ──  visitor desk (2-min timeout, 3-strike alarm)
   ▲  text / voice (kn·hi·en)
   └──▶ Whisper ──▶ intent / AI assistant (Groq) ──▶ door · logs · guests · schedules ──▶ reply (+ voice)
```

---

## 1. Run it on a Mac (no hardware needed)

```bash
cd ~/facekey
uv python install 3.11                 # the Pi runs 3.11, so match it
uv venv --python 3.11 --seed .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install --no-deps face_recognition==1.3.0   # it would otherwise try to compile dlib
cp .env.example .env                   # then fill in the Telegram + Groq keys (section 3)
python main.py
```

- Open **http://127.0.0.1:8000/panel** for the door panel (with buttons that simulate the sensor and exit button).
- Or type in the terminal: `n` someone walks up · `f` walks away · `w` wake camera · `b` exit button · `u`/`l` unlock/lock · `s` status · `q` quit.
- macOS asks for **camera access** the first time. If the log says `could not open webcam`, allow it under System Settings → Privacy & Security → Camera and restart.

## 2. Wiring (BCM numbers; physical pin numbers in brackets)

| Part | Connect | Notes |
|---|---|---|
| **RCWL-1601** sensor | VCC → 3.3 V [1], GND → GND [9], TRIG → GPIO5 [29], ECHO → GPIO6 [31] | Powered from 3.3 V, so ECHO is safe for the Pi. Don't use a 5 V HC-SR04 without a voltage divider. |
| **HC-SR04** sensor (instead of the RCWL-1601) | VCC → 5 V [4], GND → GND [9], TRIG → GPIO5 [29], ECHO → divider → GPIO6 [31] | ECHO outputs 5 V. Divider from three equal resistors (1–10 kΩ): ECHO →R→ GPIO6, then GPIO6 →R→R→ GND. Never wire ECHO straight to the Pi. |
| **Relay module** | VCC → 5 V [2], GND → GND [6], IN → GPIO17 [11] | Jumper on **L** = `RELAY_ACTIVE_LOW=true` (default); on **H** = `false`. OFF lets go of the pin, so 5 V boards that ignore a 3.3 V HIGH still release. |
| Relay contacts | 12 V adapter **+** → COM; NO → solenoid **+**; solenoid **−** → 12 V adapter **−** | 12 V never touches the Pi. |
| **1N4007 diode** | Across the solenoid: stripe → solenoid **+**, other end → **−** | Absorbs the voltage spike when the solenoid switches off. Don't skip it. |
| **Green LED** | GPIO27 [13] → 330 Ω → long leg; short leg → GND [14] | On = unlocked |
| **Red LED** | GPIO22 [15] → 330 Ω → long leg; short leg → GND [20] | On = locked |
| **Active buzzer** | VCC → 3.3 V [17] (or 5 V for 3-pin transistor modules), GND [25], signal → GPIO23 [16] | Beeps when idle? Set `BUZZER_ACTIVE_LOW=true`. |
| **Exit button** | One leg → GPIO24 [18], other leg → GND [30] | Uses the Pi's internal pull-up. A 3-pin button module: OUT → GPIO24, VCC → 3.3 V. |
| **Pi camera** (v1.3, V2 or 3) | Ribbon into the CAMERA port | **Pi 4:** the port between HDMI and the audio jack; lift the latch, silver contacts facing the HDMI ports, press the latch down. The camera's own cable fits. Pi 5 and Zero need the 22-to-15-pin **CSI** cable. Power off before plugging in. |

The Pi gets its own USB power supply (Pi 5: 27 W, Pi 4: 15 W, Zero: 2.5 A micro-USB);
the solenoid gets the 12 V adapter. The solenoid should be **fail-secure**: locked when unpowered.

## 3. Telegram + AI keys

1. **Bot:** in Telegram, @BotFather → `/newbot` → put the token in `.env` as `TELEGRAM_BOT_TOKEN`.
2. **Owner:** start FaceKey with `OWNER_TELEGRAM_IDS` empty and message the bot. It replies with
   your numeric ID (setup mode, obeys nobody). Put it in `.env` (several: `111,222`) and restart.
3. **AI (free):** [console.groq.com](https://console.groq.com) → API Keys → `GROQ_API_KEY`. FaceKey
   picks the models your account has: Whisper for voice, gpt-oss for commands and the assistant,
   Qwen for visitor photos. Without a key, the keyword commands still work in all three languages.
4. **Firestore (optional):** Firebase console → Firestore → create database; Project settings →
   Service accounts → Generate new private key → save as `serviceAccountKey.json`, set
   `FIREBASE_KEY_PATH=serviceAccountKey.json`.

## 4. Move it to the Raspberry Pi

1. **Flash the SD card** with Raspberry Pi Imager → *Raspberry Pi OS Lite (64-bit)*. In the
   settings (⚙️): hostname `facekey`, your username and password, **Wi-Fi** (2.4 GHz; a phone
   hotspot is easiest for demos), **enable SSH**.
2. **Copy the project** from the Mac. This also copies `.env` and anyone enrolled on the Mac:
   ```bash
   rsync -av --exclude .venv --exclude __pycache__ ~/facekey/ <user>@facekey.local:~/facekey/
   ```
3. **Install everything** (10–20 min; it handles Pi 5, 4 and Zero 2 W):
   ```bash
   ssh <user>@facekey.local
   cd ~/facekey && bash deploy/setup_pi.sh
   sudo reboot
   ```
4. **Test the wiring:** `cd ~/facekey && .venv/bin/python hwtest.py`, which checks the LEDs, buzzer, relay, sensor, button and camera.
5. **Start it:** `sudo systemctl start facekey`, then watch the log with `journalctl -u facekey -f`.
   It now starts by itself on every boot and restarts within 3 s if it crashes.
6. **Stop the Mac copy.** One bot token can only be used by one running FaceKey.
7. **Re-enrol faces on the Pi camera** (`enroll <name>` on Telegram) for the best accuracy.
8. **Panel from your laptop (optional):** in `.env` set `FLASK_HOST=0.0.0.0` and `PANEL_KEY=<secret>`,
   restart, then open `http://facekey.local:8000/panel?key=<secret>`.

On a **Pi Zero 2 W**, setup adds swap and sets `LIVENESS=turn`, because it runs at about 1 frame/s, too
slow to catch a blink.

## 5. Using it (Telegram)

Type, use the `/` menu, or send a voice note in English, ಕನ್ನಡ or हिन्दी:

| Say / send | Does |
|---|---|
| `status` · `/status` | Lock state, who's near, a waiting visitor, with 🔓/🔒 buttons |
| `unlock` · `lock` · `darwaza kholo` · `ಬಾಗಿಲು ಮುಚ್ಚು` | Open for 10 s / lock now |
| `photo` · `ಫೋಟೋ ಕಳುಹಿಸು` · `/photo` | A picture from the door camera, faces named |
| `yes` / `no` · `ಹೌದು` / `ಬೇಡ` · `हाँ` / `नहीं` | Answer a waiting visitor (or tap ✅/❌) |
| `logs` · `who came today` | History |
| `add guest Ravi 5` · `remove guest Ravi` · `list guests` | Guest passes |
| `/schedule Lakshmi mon-sat 08:00-10:00` · `/schedules` · `/unschedule Lakshmi` | Recurring access |
| `enroll Priya` | Next time Priya stands at the camera, her face is added (5 samples) |
| anything else | The AI assistant: "how often did Ravi come this week?", "who's outside, describe them" |

**Command line:** `python enroll.py add|remove|list|test` manages faces without Telegram
(`--guest`, `--images a.jpg b.jpg`).

## 6. Files

| File | Role |
|---|---|
| `main.py` | Wires everything; locks the door on any exit or crash |
| `config.py` | All settings from `.env` (`auto` detects Mac vs Pi) |
| `hardware.py` | gpiozero relay, LEDs, buzzer, button, sensor; `Door.unlock()/lock()` |
| `camera.py` | `WebcamCamera` (OpenCV) / `PiCamera` (picamera2), same methods; snapshots |
| `recognizer.py` | Known-face store (JSON) + face_recognition matching + landmarks |
| `liveness.py` | Blink (eye aspect ratio) and head-turn checks |
| `watcher.py` | Sensor → camera → recognise → liveness → door; enrolment; photos on request |
| `visitors.py` · `state.py` | Owner approval flow (✅/❌, timeout), failed-attempt alarm |
| `bot.py` | Telegram bot (polling: no public URL), buttons, voice; local web server |
| `ai.py` · `agent.py` | Whisper, intent parsing, keyword fallback, vision; tool-using assistant |
| `commands.py` · `messages.py` | Fixed commands; every reply in en / kn / hi |
| `tts.py` | Voice replies (gTTS → OGG/Opus) |
| `db.py` | Local JSON + Firestore mirror; guests, schedules, access rules |
| `panel.py` | The door panel web page |
| `simulator.py` · `hwtest.py` · `enroll.py` | Keyboard simulator · wiring self-test · face CLI |
| `deploy/` | `setup_pi.sh`, `facekey.service`, `requirements-pi.txt` |
| `tests/` | `pytest -q`: 147 tests, mock pins and fake Telegram/AI, nothing goes online |

## 7. Troubleshooting

| Problem | Fix |
|---|---|
| Pi doesn't join the phone hotspot | Turn the hotspot on **before** powering the Pi. If the network is missing at boot, the Pi gives up (`journalctl -u NetworkManager` shows `ssid-not-found`). On an iPhone, keep the Personal Hotspot screen open. |
| Relay never switches off | Many 5 V relay boards don't release with a 3.3 V signal. FaceKey handles this by default (`RELAY_OPEN_DRAIN=true`: OFF lets go of the pin, so the board pulls IN to 5 V itself). If it still sticks, move the jumper to **H** and set `RELAY_ACTIVE_LOW=false`, or use a 3.3 V relay / MOSFET module. |
| `Telegram: another program is using this bot token` | FaceKey is running twice (Mac + Pi, or a terminal + the service). Stop one. |
| Bot doesn't answer you | Check `OWNER_TELEGRAM_IDS`; the log shows `ignored message from non-owner … (Telegram ID …)`. |
| Distance always 200 cm | TRIG/ECHO swapped, or the sensor isn't on 3.3 V. Run `hwtest.py`. |
| No camera | `rpicam-hello --list-cameras`; reseat the ribbon (contacts the right way, latch closed). Still nothing with a v1.3: check `/boot/firmware/config.txt` has `camera_auto_detect=1`, or add `dtoverlay=ov5647` and reboot. |
| Faces blurry (v1.3 / V2) | These cameras are fixed focus. Stand 40-60 cm away (`DISTANCE_THRESHOLD_CM`) and give the door good light; the v1.3 is weak in the dark. |
| Picture is pink or purple | Usually a **NoIR** v1.3 clone (no infrared filter). Face unlock still works; only the colours in photos and AI descriptions are off. |
| Known face keeps asking the owner "didn't blink" | Better light, look straight at the camera, or try `LIVENESS=turn` (Zero) / `LIVENESS_SECONDS=8`. |
| Strangers recognised as someone | Lower `FACE_TOLERANCE` (e.g. 0.45) and re-enrol in the door's lighting. |
| AI errors / 429 | The free Groq limit was hit for a minute; keyword commands keep working. |

## 8. Honest limitations (for the report)

- The blink check stops photos and still phone pictures, but a **video** of an enrolled person could still pass.
- Telegram, AI and voice replies need **internet**. Face unlock, the exit button and the fail-safe lock work offline.
- Faces are recognised **on the device**. Snapshots are deleted after 24 h. AI descriptions send the visitor photo to Groq.
- The free Groq and gTTS services have rate limits; both fail over gracefully.
