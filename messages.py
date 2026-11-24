"""
Every text the Telegram bot sends, in English (en), Kannada (kn) and Hindi (hi).

The bot replies in the language the owner used. Any key missing in kn/hi falls
back to English. Keep the {placeholders} identical across languages
(tests/test_messages.py checks this).
"""

from __future__ import annotations

import logging

log = logging.getLogger("messages")

HELP_EN = """*FaceKey* 🔐 — what you can send:
• *status* — is the door locked?
• *unlock* / *lock*
• *logs* — last 5 events
• *who came today*
• *add guest <name> <hours>* — e.g. add guest Ravi 5
• *remove guest <name>* · *list guests*
• *yes* / *no* — answer a visitor at the door
• *photo* — picture from the door camera
• */schedule Lakshmi mon-sat 08:00-10:00* — recurring access
• Or just ask: "how many times did Ravi come this week?"
• *enroll <name>* — add a new face
Type or send a voice note, in English, ಕನ್ನಡ or हिन्दी.
Tip: type / for the command menu."""

HELP_KN = """*FaceKey* 🔐 — ನೀವು ಕಳುಹಿಸಬಹುದಾದವು:
• *ಸ್ಥಿತಿ* (status) — ಬಾಗಿಲು ಲಾಕ್ ಆಗಿದೆಯೇ?
• *ಬಾಗಿಲು ತೆರೆ* (unlock) / *ಬಾಗಿಲು ಮುಚ್ಚು* (lock)
• *logs* — ಕೊನೆಯ 5 ಘಟನೆಗಳು
• *ಇಂದು ಯಾರು ಬಂದರು*
• *ರವಿಗೆ 5 ಗಂಟೆ ಅತಿಥಿ ಪ್ರವೇಶ ಕೊಡು* (add guest Ravi 5)
• *remove guest <ಹೆಸರು>* · *list guests*
• *ಹೌದು* / *ಬೇಡ* — ಬಾಗಿಲಲ್ಲಿರುವ ಸಂದರ್ಶಕರಿಗೆ ಉತ್ತರ
• *ಫೋಟೋ* — ಬಾಗಿಲ ಕ್ಯಾಮೆರಾದ ಚಿತ್ರ
• */schedule Lakshmi mon-sat 08:00-10:00* — ನಿಯಮಿತ ಪ್ರವೇಶ
• ಅಥವಾ ಕೇಳಿ: "ಈ ವಾರ ರವಿ ಎಷ್ಟು ಬಾರಿ ಬಂದರು?"
• *enroll <ಹೆಸರು>* — ಹೊಸ ಮುಖ ಸೇರಿಸಿ
ಟೈಪ್ ಮಾಡಿ ಅಥವಾ ವಾಯ್ಸ್ ನೋಟ್ ಕಳುಹಿಸಿ — ಕನ್ನಡ, English ಅಥವಾ हिन्दी.
ಸಲಹೆ: ಕಮಾಂಡ್ ಮೆನುಗಾಗಿ / ಟೈಪ್ ಮಾಡಿ."""

HELP_HI = """*FaceKey* 🔐 — आप ये भेज सकते हैं:
• *स्थिति* (status) — दरवाज़ा लॉक है या नहीं?
• *दरवाज़ा खोलो* (unlock) / *दरवाज़ा बंद करो* (lock)
• *logs* — पिछली 5 घटनाएँ
• *आज कौन आया*
• *रवि को 5 घंटे के लिए मेहमान बनाओ* (add guest Ravi 5)
• *remove guest <नाम>* · *list guests*
• *हाँ* / *नहीं* — दरवाज़े पर आए व्यक्ति को जवाब
• *फ़ोटो* — दरवाज़े के कैमरे की तस्वीर
• */schedule Lakshmi mon-sat 08:00-10:00* — नियमित प्रवेश
• या बस पूछें: "इस हफ़्ते रवि कितनी बार आया?"
• *enroll <नाम>* — नया चेहरा जोड़ें
लिखकर या वॉइस नोट से — हिन्दी, English या ಕನ್ನಡ में।
सुझाव: कमांड मेनू के लिए / टाइप करें।"""

TEXTS: dict[str, dict[str, str]] = {
    "en": {
        "help": HELP_EN,
        "unknown": "🤔 Sorry, I didn't understand that. Send *help* to see what I can do.",
        "status_locked": "🔒 Door is *LOCKED*.",
        "status_unlocked": "🔓 Door is *UNLOCKED* — re-locks in {secs} s.",
        "presence_yes": "👤 Someone is at the door ({cm} cm away).",
        "presence_no": "Nobody is at the door right now.",
        "last_event": "Last event: {event}",
        "unlocked": "🔓 Unlocked for {secs} s. It will re-lock automatically.",
        "locked": "🔒 Door locked.",
        "already_locked": "🔒 The door was already locked.",
        "logs_header": "🗒️ *Last {n} event(s)*",
        "logs_empty": "No events logged yet.",
        "today_header": "📅 *Today* — {n} event(s)",
        "today_empty": "Nobody has come to the door today.",
        "guest_added": "✅ Guest *{name}* can enter until {until}.\n"
                       "Their face must be enrolled first: send *enroll {name}*.",
        "guest_need_name": "Tell me who and for how long, e.g. *add guest Ravi 5* (5 hours).",
        "guest_removed": "🗑️ Guest *{name}* removed.",
        "guest_not_found": "There is no guest called *{name}*.",
        "guests_header": "👥 *Active guests*",
        "guests_empty": "No active guests.",
        "guest_line": "• {name} — until {until}",
        "no_pending": "No visitor is waiting for approval right now.",
        "enroll_need_name": "Tell me the name, e.g. *enroll Abhinav*.",
        "heard": "🎤 Heard: “{text}”",
        "voice_failed": "🎤 I couldn't understand that voice note. Please try again or type it.",
        "voice_needs_ai": "🎤 Voice notes need an AI key (GROQ_API_KEY in .env). Please type for now.",
        "setup_id": "👋 FaceKey isn't set up yet. Your Telegram ID is *{id}*.\nPut OWNER_TELEGRAM_IDS={id} in .env and restart FaceKey.",
        "stale": "⏰ I was offline when you sent that, so I didn't do it. Please send it again.",
        "btn_unlock": "🔓 Unlock",
        "btn_lock": "🔒 Lock",
        "enroll_started": "📷 OK! Ask *{name}* to stand in front of the door camera (within 50 cm) in the next {minutes} minutes. I'll message you when it's done.",
        "enroll_done_resident": "✅ *{name}* is enrolled ({n} samples). The door will open for them from now on.",
        "enroll_done_guest": "✅ Guest *{name}* is enrolled ({n} samples). The door opens for them only while their guest pass is valid.",
        "enroll_duplicate": "⚠️ That face is already enrolled as *{other}*, so I didn't add *{name}*.",
        "enroll_expired": "⌛ Nobody came to the camera to enroll *{name}*. Send *enroll {name}* to try again.",
        "enroll_unavailable": "📷 The camera isn't running right now, so I can't enroll anyone.",
        "known_entered": "🔓 *{name}* came in (face recognised).",
        "guest_entered": "🔓 Guest *{name}* came in.",
        "guest_expired_denied": "⛔ *{name}* was at the door, but their guest pass has expired, so the door stayed locked.",
        "unknown_visitor": "👤 Unknown visitor at the door ({time}).",
        "visitor_ask_unknown": "👤 Unknown visitor at the door ({time}).\nLet them in? Tap a button, or reply YES / NO. I'll wait {minutes} min.",
        "visitor_ask_guest_expired": "⛔ *{name}* is at the door, but their guest pass has expired.\nLet them in anyway? Tap a button or reply YES / NO ({minutes} min).",
        "visitor_ask_outside_hours": "🕒 *{name}* is at the door outside their allowed hours.\nLet them in? Tap a button or reply YES / NO ({minutes} min).",
        "visitor_ask_no_liveness": "⚠️ This face looks like *{name}*, but they didn't blink or move: it could be a photo.\nLet them in? Tap a button or reply YES / NO ({minutes} min).",
        "visitor_description": "🤖 {text}",
        "visitor_let_in": "✅ *{by}* let the visitor in. The door is open for {secs} s.",
        "visitor_denied": "❌ *{by}* denied the visitor. The door stays locked.",
        "visitor_timeout": "⌛ No answer within {minutes} min, so the visitor was not let in.",
        "visitor_already": "That visitor was already answered ({decision}).",
        "decision_ack_approve": "✅ Letting them in…",
        "decision_ack_deny": "❌ OK, the door stays locked.",
        "alarm_attempts": "🚨 {n} failed attempts at the door within {seconds} s! The alarm is sounding.",
        "btn_let_in": "✅ Let in",
        "btn_deny": "❌ Deny",
        "btn_confirm_unlock": "✅ Unlock",
        "btn_cancel": "❌ Cancel",
        "confirm_unlock": "🔐 Unlock the door for {secs} s? Tap to confirm.",
        "unlock_cancelled": "OK, the door stays locked.",
        "photo_caption": "📸 Door camera, {time}. {faces}",
        "photo_faces": "In view: {names}.",
        "photo_faces_none": "Nobody in view.",
        "photo_failed": "📷 I couldn't get a picture from the camera right now.",
        "schedule_set": "🗓️ *{name}* can come in {days}, {start}–{end}. Their face must be enrolled: send *enroll {name}*.",
        "schedule_removed": "🗑️ *{name}*'s recurring access removed.",
        "schedule_not_found": "*{name}* has no recurring access.",
        "schedules_header": "🗓️ *Recurring access*",
        "schedules_empty": "No recurring access set.",
        "schedule_line": "• {name}: {days}, {start}–{end}",
        "schedule_usage": "Example: */schedule Lakshmi mon-sat 08:00-10:00*",
        "assistant_unavailable": "🤖 I can't answer that right now (the AI assistant isn't available). Send *help* to see the commands I know.",
        "status_visitor_waiting": "👤 A visitor is waiting for your answer (YES / NO).",
        "enroll_done_scheduled": "✅ *{name}* is enrolled ({n} samples). The door opens for them only during their scheduled hours.",
        "error": "⚠️ Something went wrong. The door is safe. Please try again.",
    },
    "kn": {
        "help": HELP_KN,
        "unknown": "🤔 ಕ್ಷಮಿಸಿ, ನನಗೆ ಅರ್ಥವಾಗಲಿಲ್ಲ. ಏನು ಮಾಡಬಹುದು ಎಂದು ತಿಳಿಯಲು *ಸಹಾಯ* ಎಂದು ಕಳುಹಿಸಿ.",
        "status_locked": "🔒 ಬಾಗಿಲು *ಲಾಕ್* ಆಗಿದೆ.",
        "status_unlocked": "🔓 ಬಾಗಿಲು *ತೆರೆದಿದೆ* — {secs} ಸೆಕೆಂಡುಗಳಲ್ಲಿ ಮತ್ತೆ ಲಾಕ್ ಆಗುತ್ತದೆ.",
        "presence_yes": "👤 ಬಾಗಿಲ ಬಳಿ ಯಾರೋ ಇದ್ದಾರೆ ({cm} ಸೆಂ.ಮೀ ದೂರ).",
        "presence_no": "ಈಗ ಬಾಗಿಲ ಬಳಿ ಯಾರೂ ಇಲ್ಲ.",
        "last_event": "ಕೊನೆಯ ಘಟನೆ: {event}",
        "unlocked": "🔓 ಬಾಗಿಲು {secs} ಸೆಕೆಂಡುಗಳ ಕಾಲ ತೆರೆದಿದೆ. ನಂತರ ತಾನಾಗಿಯೇ ಲಾಕ್ ಆಗುತ್ತದೆ.",
        "locked": "🔒 ಬಾಗಿಲು ಲಾಕ್ ಮಾಡಲಾಗಿದೆ.",
        "already_locked": "🔒 ಬಾಗಿಲು ಈಗಾಗಲೇ ಲಾಕ್ ಆಗಿದೆ.",
        "logs_header": "🗒️ *ಕೊನೆಯ {n} ಘಟನೆ(ಗಳು)*",
        "logs_empty": "ಇನ್ನೂ ಯಾವುದೇ ಘಟನೆ ದಾಖಲಾಗಿಲ್ಲ.",
        "today_header": "📅 *ಇಂದು* — {n} ಘಟನೆ(ಗಳು)",
        "today_empty": "ಇಂದು ಯಾರೂ ಬಾಗಿಲಿಗೆ ಬಂದಿಲ್ಲ.",
        "guest_added": "✅ ಅತಿಥಿ *{name}* {until} ರವರೆಗೆ ಒಳಗೆ ಬರಬಹುದು.\n"
                       "ಮೊದಲು ಅವರ ಮುಖ ಸೇರಿಸಿ: *enroll {name}* ಎಂದು ಕಳುಹಿಸಿ.",
        "guest_need_name": "ಯಾರು ಮತ್ತು ಎಷ್ಟು ಗಂಟೆ? ಉದಾ: *add guest Ravi 5* (5 ಗಂಟೆ).",
        "guest_removed": "🗑️ ಅತಿಥಿ *{name}* ಅವರನ್ನು ತೆಗೆದುಹಾಕಲಾಗಿದೆ.",
        "guest_not_found": "*{name}* ಎಂಬ ಹೆಸರಿನ ಅತಿಥಿ ಇಲ್ಲ.",
        "guests_header": "👥 *ಸಕ್ರಿಯ ಅತಿಥಿಗಳು*",
        "guests_empty": "ಯಾವುದೇ ಸಕ್ರಿಯ ಅತಿಥಿಗಳಿಲ್ಲ.",
        "guest_line": "• {name} — {until} ರವರೆಗೆ",
        "no_pending": "ಈಗ ಯಾವುದೇ ಸಂದರ್ಶಕರು ಅನುಮತಿಗಾಗಿ ಕಾಯುತ್ತಿಲ್ಲ.",
        "enroll_need_name": "ಹೆಸರು ತಿಳಿಸಿ, ಉದಾ: *enroll Abhinav*.",
        "heard": "🎤 ಕೇಳಿದ್ದು: “{text}”",
        "voice_failed": "🎤 ವಾಯ್ಸ್ ನೋಟ್ ಅರ್ಥವಾಗಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಮತ್ತೆ ಹೇಳಿ ಅಥವಾ ಟೈಪ್ ಮಾಡಿ.",
        "voice_needs_ai": "🎤 ವಾಯ್ಸ್ ನೋಟ್‌ಗಳಿಗೆ AI ಕೀ ಬೇಕು (.env ನಲ್ಲಿ GROQ_API_KEY). ಸದ್ಯಕ್ಕೆ ಟೈಪ್ ಮಾಡಿ.",
        "setup_id": "👋 FaceKey ಇನ್ನೂ ಸೆಟ್ ಆಗಿಲ್ಲ. ನಿಮ್ಮ Telegram ID *{id}*.\n.env ನಲ್ಲಿ OWNER_TELEGRAM_IDS={id} ಹಾಕಿ, FaceKey ಮರುಪ್ರಾರಂಭಿಸಿ.",
        "stale": "⏰ ನೀವು ಕಳುಹಿಸಿದಾಗ ನಾನು ಆಫ್‌ಲೈನ್ ಇದ್ದೆ, ಹಾಗಾಗಿ ಅದನ್ನು ಮಾಡಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಮತ್ತೆ ಕಳುಹಿಸಿ.",
        "btn_unlock": "🔓 ತೆರೆ",
        "btn_lock": "🔒 ಲಾಕ್",
        "enroll_started": "📷 ಸರಿ! ಮುಂದಿನ {minutes} ನಿಮಿಷಗಳಲ್ಲಿ *{name}* ಅವರನ್ನು ಬಾಗಿಲ ಕ್ಯಾಮೆರಾದ ಮುಂದೆ (50 ಸೆಂ.ಮೀ ಒಳಗೆ) ನಿಲ್ಲಲು ಹೇಳಿ. ಮುಗಿದಾಗ ನಾನು ತಿಳಿಸುತ್ತೇನೆ.",
        "enroll_done_resident": "✅ *{name}* ಅವರ ಮುಖ ಸೇರಿಸಲಾಗಿದೆ ({n} ಮಾದರಿಗಳು). ಇನ್ನು ಮುಂದೆ ಬಾಗಿಲು ಅವರಿಗೆ ತೆರೆಯುತ್ತದೆ.",
        "enroll_done_guest": "✅ ಅತಿಥಿ *{name}* ಅವರ ಮುಖ ಸೇರಿಸಲಾಗಿದೆ ({n} ಮಾದರಿಗಳು). ಅತಿಥಿ ಪಾಸ್ ಮಾನ್ಯವಾಗಿರುವವರೆಗೆ ಮಾತ್ರ ಬಾಗಿಲು ತೆರೆಯುತ್ತದೆ.",
        "enroll_duplicate": "⚠️ ಈ ಮುಖ ಈಗಾಗಲೇ *{other}* ಎಂದು ಸೇರಿಸಲಾಗಿದೆ, ಹಾಗಾಗಿ *{name}* ಅವರನ್ನು ಸೇರಿಸಲಿಲ್ಲ.",
        "enroll_expired": "⌛ *{name}* ಅವರನ್ನು ಸೇರಿಸಲು ಯಾರೂ ಕ್ಯಾಮೆರಾ ಮುಂದೆ ಬರಲಿಲ್ಲ. ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಲು *enroll {name}* ಕಳುಹಿಸಿ.",
        "enroll_unavailable": "📷 ಕ್ಯಾಮೆರಾ ಈಗ ಚಾಲನೆಯಲ್ಲಿಲ್ಲ, ಹಾಗಾಗಿ ಯಾರನ್ನೂ ಸೇರಿಸಲು ಸಾಧ್ಯವಿಲ್ಲ.",
        "known_entered": "🔓 *{name}* ಒಳಗೆ ಬಂದರು (ಮುಖ ಗುರುತಿಸಲಾಗಿದೆ).",
        "guest_entered": "🔓 ಅತಿಥಿ *{name}* ಒಳಗೆ ಬಂದರು.",
        "guest_expired_denied": "⛔ *{name}* ಬಾಗಿಲಲ್ಲಿದ್ದರು, ಆದರೆ ಅವರ ಅತಿಥಿ ಪಾಸ್ ಅವಧಿ ಮುಗಿದಿದೆ, ಹಾಗಾಗಿ ಬಾಗಿಲು ಲಾಕ್ ಆಗಿಯೇ ಇದೆ.",
        "unknown_visitor": "👤 ಬಾಗಿಲಲ್ಲಿ ಅಪರಿಚಿತ ವ್ಯಕ್ತಿ ({time}).",
        "visitor_ask_unknown": "👤 ಬಾಗಿಲಲ್ಲಿ ಅಪರಿಚಿತ ವ್ಯಕ್ತಿ ({time}).\nಒಳಗೆ ಬಿಡಬೇಕೆ? ಬಟನ್ ಒತ್ತಿ, ಅಥವಾ ಹೌದು / ಬೇಡ ಎಂದು ಉತ್ತರಿಸಿ. ನಾನು {minutes} ನಿಮಿಷ ಕಾಯುತ್ತೇನೆ.",
        "visitor_ask_guest_expired": "⛔ *{name}* ಬಾಗಿಲಲ್ಲಿದ್ದಾರೆ, ಆದರೆ ಅವರ ಅತಿಥಿ ಪಾಸ್ ಅವಧಿ ಮುಗಿದಿದೆ.\nಆದರೂ ಒಳಗೆ ಬಿಡಬೇಕೆ? ಬಟನ್ ಒತ್ತಿ ಅಥವಾ ಹೌದು / ಬೇಡ ಎಂದು ಉತ್ತರಿಸಿ ({minutes} ನಿಮಿಷ).",
        "visitor_ask_outside_hours": "🕒 *{name}* ಅವರಿಗೆ ಅನುಮತಿ ಇರುವ ಸಮಯದ ಹೊರಗೆ ಬಾಗಿಲಲ್ಲಿದ್ದಾರೆ.\nಒಳಗೆ ಬಿಡಬೇಕೆ? ಬಟನ್ ಒತ್ತಿ ಅಥವಾ ಹೌದು / ಬೇಡ ಎಂದು ಉತ್ತರಿಸಿ ({minutes} ನಿಮಿಷ).",
        "visitor_ask_no_liveness": "⚠️ ಈ ಮುಖ *{name}* ಅವರಂತೆ ಕಾಣುತ್ತದೆ, ಆದರೆ ಕಣ್ಣು ಮಿಟುಕಿಸಲಿಲ್ಲ ಅಥವಾ ಅಲುಗಾಡಲಿಲ್ಲ: ಇದು ಫೋಟೋ ಆಗಿರಬಹುದು.\nಒಳಗೆ ಬಿಡಬೇಕೆ? ಬಟನ್ ಒತ್ತಿ ಅಥವಾ ಹೌದು / ಬೇಡ ಎಂದು ಉತ್ತರಿಸಿ ({minutes} ನಿಮಿಷ).",
        "visitor_description": "🤖 {text}",
        "visitor_let_in": "✅ *{by}* ಅವರು ಸಂದರ್ಶಕರನ್ನು ಒಳಗೆ ಬಿಟ್ಟರು. ಬಾಗಿಲು {secs} ಸೆಕೆಂಡು ತೆರೆದಿದೆ.",
        "visitor_denied": "❌ *{by}* ಅವರು ಸಂದರ್ಶಕರನ್ನು ನಿರಾಕರಿಸಿದರು. ಬಾಗಿಲು ಲಾಕ್ ಆಗಿಯೇ ಇದೆ.",
        "visitor_timeout": "⌛ {minutes} ನಿಮಿಷದಲ್ಲಿ ಉತ್ತರ ಬರಲಿಲ್ಲ, ಹಾಗಾಗಿ ಸಂದರ್ಶಕರನ್ನು ಒಳಗೆ ಬಿಡಲಿಲ್ಲ.",
        "visitor_already": "ಆ ಸಂದರ್ಶಕರಿಗೆ ಈಗಾಗಲೇ ಉತ್ತರಿಸಲಾಗಿದೆ ({decision}).",
        "decision_ack_approve": "✅ ಒಳಗೆ ಬಿಡುತ್ತಿದ್ದೇನೆ…",
        "decision_ack_deny": "❌ ಸರಿ, ಬಾಗಿಲು ಲಾಕ್ ಆಗಿಯೇ ಇರುತ್ತದೆ.",
        "alarm_attempts": "🚨 {seconds} ಸೆಕೆಂಡುಗಳಲ್ಲಿ ಬಾಗಿಲಲ್ಲಿ {n} ವಿಫಲ ಪ್ರಯತ್ನಗಳು! ಅಲಾರ್ಮ್ ಮೊಳಗುತ್ತಿದೆ.",
        "btn_let_in": "✅ ಒಳಗೆ ಬಿಡು",
        "btn_deny": "❌ ಬೇಡ",
        "btn_confirm_unlock": "✅ ತೆರೆ",
        "btn_cancel": "❌ ರದ್ದು",
        "confirm_unlock": "🔐 ಬಾಗಿಲನ್ನು {secs} ಸೆಕೆಂಡು ತೆರೆಯಬೇಕೆ? ಖಚಿತಪಡಿಸಲು ಒತ್ತಿ.",
        "unlock_cancelled": "ಸರಿ, ಬಾಗಿಲು ಲಾಕ್ ಆಗಿಯೇ ಇರುತ್ತದೆ.",
        "photo_caption": "📸 ಬಾಗಿಲ ಕ್ಯಾಮೆರಾ, {time}. {faces}",
        "photo_faces": "ಕಾಣುತ್ತಿರುವವರು: {names}.",
        "photo_faces_none": "ಯಾರೂ ಕಾಣುತ್ತಿಲ್ಲ.",
        "photo_failed": "📷 ಈಗ ಕ್ಯಾಮೆರಾದಿಂದ ಫೋಟೋ ಸಿಗಲಿಲ್ಲ.",
        "schedule_set": "🗓️ *{name}* ಅವರು {days}, {start}–{end} ಒಳಗೆ ಬರಬಹುದು. ಅವರ ಮುಖ ಸೇರಿಸಿರಬೇಕು: *enroll {name}* ಕಳುಹಿಸಿ.",
        "schedule_removed": "🗑️ *{name}* ಅವರ ನಿಯಮಿತ ಪ್ರವೇಶ ತೆಗೆದುಹಾಕಲಾಗಿದೆ.",
        "schedule_not_found": "*{name}* ಅವರಿಗೆ ನಿಯಮಿತ ಪ್ರವೇಶ ಇಲ್ಲ.",
        "schedules_header": "🗓️ *ನಿಯಮಿತ ಪ್ರವೇಶ*",
        "schedules_empty": "ಯಾವುದೇ ನಿಯಮಿತ ಪ್ರವೇಶ ಇಲ್ಲ.",
        "schedule_line": "• {name}: {days}, {start}–{end}",
        "schedule_usage": "ಉದಾ: */schedule Lakshmi mon-sat 08:00-10:00*",
        "assistant_unavailable": "🤖 ಈಗ ಅದಕ್ಕೆ ಉತ್ತರಿಸಲು ಸಾಧ್ಯವಿಲ್ಲ (AI ಸಹಾಯಕ ಲಭ್ಯವಿಲ್ಲ). ನನಗೆ ತಿಳಿದಿರುವ ಕಮಾಂಡ್‌ಗಳಿಗಾಗಿ *ಸಹಾಯ* ಕಳುಹಿಸಿ.",
        "status_visitor_waiting": "👤 ಒಬ್ಬ ಸಂದರ್ಶಕರು ನಿಮ್ಮ ಉತ್ತರಕ್ಕಾಗಿ ಕಾಯುತ್ತಿದ್ದಾರೆ (ಹೌದು / ಬೇಡ).",
        "enroll_done_scheduled": "✅ *{name}* ಅವರ ಮುಖ ಸೇರಿಸಲಾಗಿದೆ ({n} ಮಾದರಿಗಳು). ಅವರ ನಿಗದಿತ ಸಮಯದಲ್ಲಿ ಮಾತ್ರ ಬಾಗಿಲು ತೆರೆಯುತ್ತದೆ.",
        "error": "⚠️ ಏನೋ ತಪ್ಪಾಗಿದೆ. ಬಾಗಿಲು ಸುರಕ್ಷಿತವಾಗಿದೆ. ದಯವಿಟ್ಟು ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.",
    },
    "hi": {
        "help": HELP_HI,
        "unknown": "🤔 माफ़ कीजिए, मैं समझ नहीं पाया। मैं क्या कर सकता हूँ, यह जानने के लिए *मदद* भेजें।",
        "status_locked": "🔒 दरवाज़ा *लॉक* है।",
        "status_unlocked": "🔓 दरवाज़ा *खुला* है — {secs} सेकंड में फिर से लॉक हो जाएगा।",
        "presence_yes": "👤 दरवाज़े पर कोई है ({cm} सेमी दूर)।",
        "presence_no": "अभी दरवाज़े पर कोई नहीं है।",
        "last_event": "पिछली घटना: {event}",
        "unlocked": "🔓 दरवाज़ा {secs} सेकंड के लिए खुला है। उसके बाद अपने-आप लॉक हो जाएगा।",
        "locked": "🔒 दरवाज़ा लॉक कर दिया गया।",
        "already_locked": "🔒 दरवाज़ा पहले से लॉक है।",
        "logs_header": "🗒️ *पिछली {n} घटना(एँ)*",
        "logs_empty": "अभी तक कोई घटना दर्ज नहीं हुई।",
        "today_header": "📅 *आज* — {n} घटना(एँ)",
        "today_empty": "आज दरवाज़े पर कोई नहीं आया।",
        "guest_added": "✅ मेहमान *{name}* {until} तक अंदर आ सकते हैं।\n"
                       "पहले उनका चेहरा जोड़ें: *enroll {name}* भेजें।",
        "guest_need_name": "किसे और कितने घंटे के लिए? जैसे *add guest Ravi 5* (5 घंटे)।",
        "guest_removed": "🗑️ मेहमान *{name}* को हटा दिया गया।",
        "guest_not_found": "*{name}* नाम का कोई मेहमान नहीं है।",
        "guests_header": "👥 *सक्रिय मेहमान*",
        "guests_empty": "कोई सक्रिय मेहमान नहीं है।",
        "guest_line": "• {name} — {until} तक",
        "no_pending": "अभी कोई भी आगंतुक अनुमति का इंतज़ार नहीं कर रहा है।",
        "enroll_need_name": "नाम बताइए, जैसे *enroll Abhinav*।",
        "heard": "🎤 सुना: “{text}”",
        "voice_failed": "🎤 वॉइस नोट समझ नहीं आया। कृपया फिर से बोलें या लिखकर भेजें।",
        "voice_needs_ai": "🎤 वॉइस नोट के लिए AI key चाहिए (.env में GROQ_API_KEY)। अभी लिखकर भेजें।",
        "setup_id": "👋 FaceKey अभी सेट नहीं है। आपका Telegram ID *{id}* है।\n.env में OWNER_TELEGRAM_IDS={id} डालें और FaceKey फिर से चालू करें।",
        "stale": "⏰ जब आपने यह भेजा तब मैं ऑफ़लाइन था, इसलिए यह नहीं किया। कृपया फिर से भेजें।",
        "btn_unlock": "🔓 खोलो",
        "btn_lock": "🔒 लॉक करो",
        "enroll_started": "📷 ठीक है! अगले {minutes} मिनट में *{name}* को दरवाज़े के कैमरे के सामने (50 सेमी के अंदर) खड़ा होने को कहें। पूरा होने पर मैं बता दूँगा।",
        "enroll_done_resident": "✅ *{name}* का चेहरा जोड़ दिया गया ({n} नमूने)। अब से दरवाज़ा उनके लिए खुलेगा।",
        "enroll_done_guest": "✅ मेहमान *{name}* का चेहरा जोड़ दिया गया ({n} नमूने)। दरवाज़ा उनके लिए सिर्फ़ तब तक खुलेगा जब तक उनका गेस्ट पास वैध है।",
        "enroll_duplicate": "⚠️ यह चेहरा पहले से *{other}* के नाम से जुड़ा है, इसलिए *{name}* को नहीं जोड़ा।",
        "enroll_expired": "⌛ *{name}* को जोड़ने के लिए कोई कैमरे के सामने नहीं आया। फिर से कोशिश करने के लिए *enroll {name}* भेजें।",
        "enroll_unavailable": "📷 कैमरा अभी चालू नहीं है, इसलिए किसी को जोड़ नहीं सकता।",
        "known_entered": "🔓 *{name}* अंदर आए (चेहरा पहचाना गया)।",
        "guest_entered": "🔓 मेहमान *{name}* अंदर आए।",
        "guest_expired_denied": "⛔ *{name}* दरवाज़े पर थे, लेकिन उनका गेस्ट पास खत्म हो चुका है, इसलिए दरवाज़ा बंद ही रहा।",
        "unknown_visitor": "👤 दरवाज़े पर अनजान व्यक्ति ({time})।",
        "visitor_ask_unknown": "👤 दरवाज़े पर अनजान व्यक्ति ({time})।\nअंदर आने दें? बटन दबाएँ, या हाँ / नहीं लिखें। मैं {minutes} मिनट इंतज़ार करूँगा।",
        "visitor_ask_guest_expired": "⛔ *{name}* दरवाज़े पर हैं, लेकिन उनका गेस्ट पास खत्म हो चुका है।\nफिर भी अंदर आने दें? बटन दबाएँ या हाँ / नहीं लिखें ({minutes} मिनट)।",
        "visitor_ask_outside_hours": "🕒 *{name}* अपने तय समय के बाहर दरवाज़े पर हैं।\nअंदर आने दें? बटन दबाएँ या हाँ / नहीं लिखें ({minutes} मिनट)।",
        "visitor_ask_no_liveness": "⚠️ यह चेहरा *{name}* जैसा दिखता है, लेकिन न पलक झपकी न सिर हिला: यह फ़ोटो हो सकती है।\nअंदर आने दें? बटन दबाएँ या हाँ / नहीं लिखें ({minutes} मिनट)।",
        "visitor_description": "🤖 {text}",
        "visitor_let_in": "✅ *{by}* ने आगंतुक को अंदर आने दिया। दरवाज़ा {secs} सेकंड के लिए खुला है।",
        "visitor_denied": "❌ *{by}* ने आगंतुक को मना कर दिया। दरवाज़ा बंद ही रहेगा।",
        "visitor_timeout": "⌛ {minutes} मिनट में कोई जवाब नहीं आया, इसलिए आगंतुक को अंदर नहीं आने दिया।",
        "visitor_already": "उस आगंतुक को पहले ही जवाब दिया जा चुका है ({decision})।",
        "decision_ack_approve": "✅ अंदर आने दे रहा हूँ…",
        "decision_ack_deny": "❌ ठीक है, दरवाज़ा बंद ही रहेगा।",
        "alarm_attempts": "🚨 {seconds} सेकंड में दरवाज़े पर {n} असफल कोशिशें! अलार्म बज रहा है।",
        "btn_let_in": "✅ अंदर आने दो",
        "btn_deny": "❌ मना करो",
        "btn_confirm_unlock": "✅ खोलो",
        "btn_cancel": "❌ रद्द करो",
        "confirm_unlock": "🔐 दरवाज़ा {secs} सेकंड के लिए खोलें? पुष्टि के लिए दबाएँ।",
        "unlock_cancelled": "ठीक है, दरवाज़ा बंद ही रहेगा।",
        "photo_caption": "📸 दरवाज़े का कैमरा, {time}। {faces}",
        "photo_faces": "दिख रहे हैं: {names}।",
        "photo_faces_none": "कोई नहीं दिख रहा।",
        "photo_failed": "📷 अभी कैमरे से फ़ोटो नहीं मिल पाई।",
        "schedule_set": "🗓️ *{name}* {days}, {start}–{end} अंदर आ सकते हैं। उनका चेहरा जुड़ा होना चाहिए: *enroll {name}* भेजें।",
        "schedule_removed": "🗑️ *{name}* का नियमित प्रवेश हटा दिया गया।",
        "schedule_not_found": "*{name}* के लिए कोई नियमित प्रवेश नहीं है।",
        "schedules_header": "🗓️ *नियमित प्रवेश*",
        "schedules_empty": "कोई नियमित प्रवेश तय नहीं है।",
        "schedule_line": "• {name}: {days}, {start}–{end}",
        "schedule_usage": "उदाहरण: */schedule Lakshmi mon-sat 08:00-10:00*",
        "assistant_unavailable": "🤖 अभी इसका जवाब नहीं दे सकता (AI सहायक उपलब्ध नहीं है)। मेरी कमांड देखने के लिए *मदद* भेजें।",
        "status_visitor_waiting": "👤 एक आगंतुक आपके जवाब का इंतज़ार कर रहा है (हाँ / नहीं)।",
        "enroll_done_scheduled": "✅ *{name}* का चेहरा जोड़ दिया गया ({n} नमूने)। दरवाज़ा उनके लिए सिर्फ़ तय समय में खुलेगा।",
        "error": "⚠️ कुछ गड़बड़ हो गई। दरवाज़ा सुरक्षित है। कृपया फिर से कोशिश करें।",
    },
}


def t(key: str, lang: str = "en", **kw) -> str:
    text = TEXTS.get(lang, {}).get(key) or TEXTS["en"].get(key) or key
    try:
        return text.format(**kw)
    except (KeyError, IndexError):
        log.exception("bad placeholders in message %r (%s)", key, lang)
        return text
