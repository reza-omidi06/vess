---
name: persiansecure-onvif
description: Maintain ONVIF discovery, authenticated device probing, and PTZ for configured PersianSecure cameras.
---

Trace `backend/apps/cameras/onvif.py`, camera views, and `frontend/src/features/liveview/PtzPad.tsx`. Keep discovery, ONVIF profile selection, RTSP playback URI, and PTZ compatibility separate when diagnosing issues. Exercise unsupported PTZ and unreachable devices on authorized test equipment and redact credentials.

References: [ONVIF profiles](https://www.onvif.org/profiles/), [Python ONVIF Zeep](https://github.com/FalkTannhaeuser/python-onvif-zeep).
