---
name: persiansecure-playback-timeline
description: Change recorded playback, timeline seeking, date filtering, or export selection in PersianSecure.
---

Trace `frontend/src/features/playback/PlaybackPage.tsx` to the recording APIs in `backend/apps/recordings/views.py`. Keep the Jalali date input separate from API timestamp values. Validate segment boundaries, gaps, and clip ranges against persisted timestamps. Check the transition between sequential segments and camera changes with synthetic recordings.
