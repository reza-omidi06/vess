---
name: persiansecure-webrtc
description: Maintain WHEP live playback, ICE and HLS fallback in PersianSecure.
---

Start with `frontend/src/components/VideoPlayer.tsx` and the URL construction in `backend/apps/mediactl/client.py`. Test browser reachability and ICE independently of a successful SDP response. Check that camera changes and unmounts release peer connections and HLS instances. Confirm both live fallback and native HLS behavior when changing playback.

References: [WebRTC API](https://developer.mozilla.org/en-US/docs/Web/API/WebRTC_API), [hls.js](https://github.com/video-dev/hls.js).
