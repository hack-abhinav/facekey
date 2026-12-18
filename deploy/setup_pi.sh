#!/usr/bin/env bash
# FaceKey: one-time setup on a Raspberry Pi (Pi 5, Pi 4 or Pi Zero 2 W)
# running 64-bit Raspberry Pi OS (Bookworm/Python 3.11, or newer).
#
#   cd ~/facekey && bash deploy/setup_pi.sh
#
# Safe to run again: every step checks what's already done.
set -euo pipefail

cd "$(dirname "$0")/.."
APP_DIR="$(pwd)"
APP_USER="${SUDO_USER:-$(whoami)}"
say()  { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
ok()   { printf '    \033[32m✓\033[0m %s\n' "$*"; }
warn() { printf '    \033[33m!\033[0m %s\n' "$*"; }
die()  { printf '\n\033[31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }

# --- 0. checks ------------------------------------------------------------------------------
say "Checking this Pi"
# dpkg, not uname: a Pi 4 often runs a 64-bit kernel (uname says aarch64) under a 32-bit OS.
ARCH="$(dpkg --print-architecture)"
case "$ARCH" in
    arm64) ;;
    armhf) warn "32-bit OS (armhf): using 32-bit builds from piwheels.org. Works, but a 64-bit OS is faster." ;;
    *)     die "Unsupported OS architecture: $ARCH. Flash the 64-bit Raspberry Pi OS with Raspberry Pi Imager." ;;
esac
MODEL="$(tr -d '\0' < /proc/device-tree/model 2>/dev/null || echo unknown)"
RAM_MB=$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo)
PY="$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
ok "$MODEL, ${RAM_MB} MB RAM, Python $PY, user $APP_USER, folder $APP_DIR"
IS_ZERO=0; [[ "$MODEL" == *"Zero"* ]] && IS_ZERO=1

# --- 1. system packages ---------------------------------------------------------------------
say "Installing system packages (camera, GPIO, numpy, OpenCV) — a few minutes"
sudo apt-get update -qq
sudo apt-get install -y -qq --no-install-recommends \
    python3-venv python3-pip python3-picamera2 python3-opencv python3-numpy \
    python3-lgpio python3-gpiozero > /dev/null
sudo apt-get install -y -qq --no-install-recommends rpicam-apps-lite > /dev/null 2>&1 \
    || sudo apt-get install -y -qq --no-install-recommends rpicam-apps > /dev/null 2>&1 \
    || warn "rpicam-apps not installed (only needed for the camera self-test)"
if [ "$ARCH" = armhf ]; then
    # 32-bit: PyAV from apt (piwheels' newer PyAV is built for a newer Debian), plus the
    # libraries piwheels' dlib wheel links against.
    sudo apt-get install -y -qq --no-install-recommends \
        python3-av libopenblas0-pthread libgfortran5 libgif7 > /dev/null
fi
ok "system packages ready"

# --- 2. swap for small boards ------------------------------------------------------------------
if [ "$RAM_MB" -lt 1500 ]; then
    say "Small RAM: making sure there is 1 GB of swap so installs don't run out of memory"
    if [ -f /etc/dphys-swapfile ]; then
        if ! grep -q '^CONF_SWAPSIZE=1024' /etc/dphys-swapfile; then
            sudo sed -i 's/^#\?CONF_SWAPSIZE=.*/CONF_SWAPSIZE=1024/' /etc/dphys-swapfile
            sudo systemctl restart dphys-swapfile || true
        fi
        ok "swap: $(free -m | awk '/Swap/ {print $2}') MB"
    else
        warn "no dphys-swapfile on this OS; current swap: $(free -m | awk '/Swap/ {print $2}') MB"
    fi
fi

# --- 3. permissions ---------------------------------------------------------------------------
say "Giving $APP_USER access to GPIO and the camera"
sudo usermod -aG gpio,video "$APP_USER" && ok "added to groups gpio, video"

# --- 4. Python environment ------------------------------------------------------------------------
say "Creating the Python environment (.venv, sees the apt packages)"
[ -x .venv/bin/python ] || python3 -m venv --system-site-packages .venv
.venv/bin/pip install -q --upgrade pip
NUMPY_VER="$(python3 -c 'import numpy; print(numpy.__version__)')"
echo "numpy==$NUMPY_VER" > /tmp/facekey-constraints.txt
say "Installing FaceKey's Python packages (numpy pinned to the system's $NUMPY_VER)"
REQS=deploy/requirements-pi.txt
PIP_EXTRA=()
if [ "$ARCH" = armhf ]; then
    # dlib-bin has no 32-bit build: use piwheels' prebuilt dlib; PyAV already came from apt.
    sed -e 's/^dlib-bin[^ ]*/dlib>=19.24/' -e '/^av[>=]/d' deploy/requirements-pi.txt > /tmp/facekey-requirements.txt
    REQS=/tmp/facekey-requirements.txt
    PIP_EXTRA=(--extra-index-url https://www.piwheels.org/simple --prefer-binary)
fi
.venv/bin/pip install -q "${PIP_EXTRA[@]}" -r "$REQS" -c /tmp/facekey-constraints.txt
.venv/bin/pip install -q --no-deps face_recognition==1.3.0
.venv/bin/python - <<'PY'
import warnings; warnings.filterwarnings("ignore")
import cv2, numpy, dlib, face_recognition, picamera2, gpiozero, av, gtts, openai, flask
print(f"    \033[32m✓\033[0m cv2 {cv2.__version__}, numpy {numpy.__version__}, dlib {dlib.__version__}, "
      f"face_recognition, picamera2, gpiozero {getattr(gpiozero, '__version__', '')}, PyAV, gTTS, openai, flask")
PY

# --- 5. settings -------------------------------------------------------------------------------
say "Settings (.env)"
if [ ! -f .env ]; then
    cp .env.example .env
    warn "created .env from .env.example: add TELEGRAM_BOT_TOKEN, OWNER_TELEGRAM_IDS, GROQ_API_KEY"
fi
chmod 600 .env
if [ "$IS_ZERO" = 1 ] && ! grep -q '^LIVENESS=' .env; then
    printf '\n# Pi Zero 2 W: too slow to catch a blink reliably, check a head turn instead\nLIVENESS=turn\n' >> .env
    ok "Pi Zero detected: LIVENESS=turn"
elif [ "$IS_ZERO" = 1 ] && grep -q '^LIVENESS=blink' .env; then
    warn "Pi Zero detected but LIVENESS=blink in .env: consider LIVENESS=turn (blinks are too quick at ~1 fps)"
fi
.venv/bin/python -c "import config; print(config.summary())"

# --- 6. camera -----------------------------------------------------------------------------------
say "Looking for the camera"
if command -v rpicam-hello > /dev/null; then
    if rpicam-hello --list-cameras 2>&1 | grep -q "imx\|ov5647"; then
        ok "$(rpicam-hello --list-cameras 2>&1 | grep -m1 -E 'imx|ov5647' | sed 's/^ *//')"
        if rpicam-hello --list-cameras 2>&1 | grep -q "ov5647"; then
            ok "Camera v1.3 (OV5647): fixed focus, so faces are sharpest at 40-60 cm in good light"
        fi
    else
        warn "no camera found: check the ribbon cable (contacts the right way round, latch closed)"
    fi
fi

# --- 7. auto-start service ------------------------------------------------------------------------
say "Installing the auto-start service (facekey.service)"
sed -e "s#__USER__#$APP_USER#g" -e "s#__DIR__#$APP_DIR#g" deploy/facekey.service \
    | sudo tee /etc/systemd/system/facekey.service > /dev/null
sed -e "s#__DIR__#$APP_DIR#g" deploy/facekey-camera.service \
    | sudo tee /etc/systemd/system/facekey-camera.service > /dev/null
sudo systemctl daemon-reload
sudo systemctl enable facekey > /dev/null 2>&1 && ok "enabled: FaceKey starts on every boot"
sudo systemctl enable facekey-camera > /dev/null 2>&1 \
    && ok "enabled: camera retry at boot (for cameras that aren't ready in time)"

cat <<EOF

$(printf '\033[1;32m')FaceKey is installed.$(printf '\033[0m') Next steps:
  1. Log out and back in (or reboot) once, so the new GPIO/camera groups apply.
  2. Test the wiring:            .venv/bin/python hwtest.py
  3. Start the lock:             sudo systemctl start facekey
  4. Watch it:                   journalctl -u facekey -f
  5. On Telegram: "enroll <your name>", then stand in front of the camera.
EOF
