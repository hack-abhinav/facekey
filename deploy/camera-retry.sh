#!/bin/sh
# FaceKey: retry camera drivers that failed at boot.
#
# On some Pi 4 setups the kernel probes the camera (and Camera Module 3's focus
# motor) a moment too early: dmesg shows "failed to read chip id ... error -5"
# and rpicam-hello says "No cameras available", although the camera is fine.
# Asking the kernel to probe again once the Pi has started fixes it. Runs once
# at boot (facekey-camera.service), before FaceKey opens the camera.
#
#   sudo sh deploy/camera-retry.sh     # by hand

for attempt in 1 2 3 4 5; do
    missing=0
    for dev in /sys/bus/i2c/devices/*; do
        name="$(cat "$dev/name" 2>/dev/null)" || continue
        case "$name" in
            imx*|ov*|dw9807*) ;;          # camera sensors and Camera Module 3's focus motor
            *) continue ;;
        esac
        [ -e "$dev/driver" ] && continue  # already working
        echo "$(basename "$dev")" > /sys/bus/i2c/drivers_probe 2>/dev/null
        if [ -e "$dev/driver" ]; then
            echo "camera-retry: $name ($(basename "$dev")) is up on attempt $attempt"
        else
            missing=1
        fi
    done
    [ "$missing" = 0 ] && exit 0
    sleep 2
done
echo "camera-retry: camera still not answering after 5 attempts (check the ribbon cable)" >&2
exit 0
