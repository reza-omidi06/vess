import { useEffect, useRef, useState } from "react";
import { Box, CircularProgress, Typography } from "@mui/material";
import VideocamOffIcon from "@mui/icons-material/VideocamOff";
import Hls from "hls.js";

import type { PlaybackUrls } from "../api/types";

interface Props {
  playback: PlaybackUrls;
  muted?: boolean;
  label?: string;
  onPlaybackChange?: (playing: boolean) => void;
}

type State = "connecting" | "playing" | "error";

/**
 * Live player: tries MediaMTX WebRTC (WHEP) for low latency, falls back to
 * HLS (hls.js / native) if the WebRTC negotiation fails.
 */
export default function VideoPlayer({ playback, muted = true, label, onPlaybackChange }: Props) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [state, setState] = useState<State>("connecting");

  useEffect(() => {
    onPlaybackChange?.(state === "playing");
  }, [state, onPlaybackChange]);

  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;
    let pc: RTCPeerConnection | null = null;
    let hls: Hls | null = null;
    let cancelled = false;
    let usingHls = false;
    let retryTimer: number | undefined;
    let fallbackTimer: number | undefined;
    let request: AbortController | undefined;

    const reconnect = () => {
      if (cancelled || retryTimer !== undefined) return;
      clearTimeout(fallbackTimer);
      setState("error");
      retryTimer = window.setTimeout(() => {
        retryTimer = undefined;
        usingHls = false;
        hls?.destroy();
        hls = null;
        video.removeAttribute("src");
        startWebRtc();
      }, 8000);
    };

    const startHls = () => {
      if (cancelled || usingHls) return;
      usingHls = true;
      clearTimeout(fallbackTimer);
      request?.abort();
      pc?.close();
      pc = null;
      video.srcObject = null;
      setState("connecting");
      fallbackTimer = window.setTimeout(reconnect, 18000);
      if (Hls.isSupported()) {
        hls = new Hls({ lowLatencyMode: true, liveSyncDurationCount: 2 });
        hls.loadSource(playback.hls);
        hls.attachMedia(video);
        hls.on(Hls.Events.MANIFEST_PARSED, () => {
          video.play().catch(() => {});
        });
        hls.on(Hls.Events.ERROR, (_e, data) => {
          if (data.fatal) reconnect();
        });
      } else if (video.canPlayType("application/vnd.apple.mpegurl")) {
        video.src = playback.hls;
        video.play().catch(() => {});
      } else {
        reconnect();
      }
    };

    const startWebRtc = async () => {
      setState("connecting");
      const controller = new AbortController();
      request = controller;
      fallbackTimer = window.setTimeout(startHls, 12000);
      try {
        pc = new RTCPeerConnection();
        const peer = pc;
        peer.addTransceiver("video", { direction: "recvonly" });
        peer.addTransceiver("audio", { direction: "recvonly" });
        peer.onconnectionstatechange = () => {
          if (peer.connectionState === "failed") startHls();
        };
        peer.ontrack = (ev) => {
          if (!cancelled && pc === peer && ev.track.kind === "video") {
            video.srcObject = ev.streams[0];
            video.play().catch(() => {});
          }
        };
        const offer = await peer.createOffer();
        await peer.setLocalDescription(offer);
        const res = await fetch(playback.webrtc, {
          method: "POST",
          headers: { "Content-Type": "application/sdp" },
          body: offer.sdp,
          signal: controller.signal,
        });
        if (!res.ok) throw new Error("whep failed");
        const answer = await res.text();
        if (!cancelled && pc === peer) await peer.setRemoteDescription({ type: "answer", sdp: answer });
      } catch {
        if (!controller.signal.aborted) startHls();
      }
    };

    const onPlaying = () => {
      clearTimeout(fallbackTimer);
      clearTimeout(retryTimer);
      retryTimer = undefined;
      setState("playing");
    };
    const onError = () => usingHls ? reconnect() : startHls();
    video.addEventListener("playing", onPlaying);
    video.addEventListener("error", onError);
    startWebRtc();

    return () => {
      cancelled = true;
      request?.abort();
      clearTimeout(fallbackTimer);
      clearTimeout(retryTimer);
      pc?.close();
      hls?.destroy();
      video.removeEventListener("playing", onPlaying);
      video.removeEventListener("error", onError);
      video.srcObject = null;
      video.removeAttribute("src");
    };
  }, [playback.webrtc, playback.hls]);

  return (
    <Box
      sx={{
        position: "relative",
        width: "100%",
        height: "100%",
        bgcolor: "#000",
        borderRadius: 2,
        overflow: "hidden",
      }}
    >
      <video
        ref={videoRef}
        muted={muted}
        autoPlay
        playsInline
        style={{ width: "100%", height: "100%", objectFit: "contain", display: "block" }}
      />
      {state !== "playing" && (
        <Box
          sx={{
            position: "absolute",
            inset: 0,
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            justifyContent: "center",
            gap: 1,
            color: "text.secondary",
          }}
        >
          {state === "connecting" ? (
            <CircularProgress size={28} />
          ) : (
            <>
              <VideocamOffIcon />
              <Typography variant="caption">بدون سیگنال</Typography>
            </>
          )}
        </Box>
      )}
      {label && (
        <Box
          sx={{
            position: "absolute",
            top: 0,
            insetInline: 0,
            px: 1.25,
            py: 0.75,
            display: "flex",
            alignItems: "center",
            gap: 1,
            fontSize: 12.5,
            fontWeight: 700,
            background: "linear-gradient(180deg, rgba(0,0,0,0.75), transparent)",
          }}
        >
          {label}
          <Box sx={{ flexGrow: 1 }} />
          {state === "playing" && (
            <Box
              sx={{
                display: "flex",
                alignItems: "center",
                gap: 0.6,
                px: 0.9,
                py: 0.2,
                borderRadius: 1,
                bgcolor: "rgba(45,180,110,0.22)",
                border: "1px solid rgba(45,180,110,0.55)",
                color: "#8be0b2",
                fontSize: 10.5,
                letterSpacing: "0.1em",
              }}
            >
              <Box
                sx={{
                  width: 7,
                  height: 7,
                  borderRadius: "50%",
                  bgcolor: "#59d798",
                  animation: "psPulse 1.6s infinite",
                }}
              />
              LIVE
            </Box>
          )}
        </Box>
      )}
    </Box>
  );
}
