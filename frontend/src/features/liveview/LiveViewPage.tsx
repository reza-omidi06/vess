import { useEffect, useRef, useState } from "react";
import {
  Box, Button, Card, CardActionArea, Chip, IconButton, List, ListItemButton,
  ListItemText, Paper, Stack, ToggleButton, ToggleButtonGroup, Tooltip, Typography,
} from "@mui/material";
import CloseFullscreenIcon from "@mui/icons-material/CloseFullscreen";
import VideocamOffIcon from "@mui/icons-material/VideocamOff";
import SlideshowIcon from "@mui/icons-material/Slideshow";
import FullscreenIcon from "@mui/icons-material/Fullscreen";
import FullscreenExitIcon from "@mui/icons-material/FullscreenExit";
import PhotoCameraIcon from "@mui/icons-material/PhotoCamera";
import { useTranslation } from "react-i18next";

import { useCamerasQuery, usePtzMutation } from "../../api/endpoints";
import type { Camera } from "../../api/types";
import { useAppSelector } from "../../app/hooks";
import { hasPerm } from "../auth/authSlice";
import VideoPlayer from "../../components/VideoPlayer";
import CameraStatusDot from "../cameras/CameraStatusDot";
import { authedDownload } from "../../utils/download";
import PtzPad from "./PtzPad";

const LAYOUTS = [
  { count: 1, cols: 1 }, { count: 4, cols: 2 },
  { count: 9, cols: 3 }, { count: 16, cols: 4 },
];

function LiveTile({ camera, focused, onFocus, onFullscreen }: {
  camera: Camera;
  focused: boolean;
  onFocus: (id: number) => void;
  onFullscreen: (id: number) => void;
}) {
  const { t } = useTranslation();
  const [playing, setPlaying] = useState(false);
  const status = playing ? "online" : camera.status;
  return (
    <Card sx={{ position: "relative", minWidth: 0, border: "1px solid", borderColor: "divider", bgcolor: "black" }}>
      <CardActionArea
        component="div"
        disabled={focused}
        onClick={() => onFocus(camera.id)}
        aria-label={focused ? undefined : t("liveview.enlarge", { name: camera.name })}
        sx={{ height: "100%", display: "block", aspectRatio: "16 / 9", ".MuiCardActionArea-focusHighlight": { opacity: 0 } }}
      >
        <VideoPlayer playback={camera.playback} label={camera.name} onPlaybackChange={setPlaying} />
      </CardActionArea>
      <Chip
        size="small"
        icon={<CameraStatusDot status={status} />}
        label={t('status.' + status)}
        sx={{ position: "absolute", bottom: 8, insetInlineStart: 8, bgcolor: "rgba(0,0,0,0.72)", pointerEvents: "none" }}
      />
      {!focused && (
        <Tooltip title={t("liveview.fullscreenCamera", { name: camera.name })}>
          <IconButton
            size="small"
            aria-label={t("liveview.fullscreenCamera", { name: camera.name })}
            onClick={() => onFullscreen(camera.id)}
            sx={{ position: "absolute", bottom: 5, insetInlineEnd: 5, bgcolor: "rgba(0,0,0,0.72)", color: "white" }}
          >
            <FullscreenIcon fontSize="small" />
          </IconButton>
        </Tooltip>
      )}
    </Card>
  );
}

export default function LiveViewPage() {
  const { t } = useTranslation();
  const { data: cameras = [] } = useCamerasQuery(undefined, { pollingInterval: 10000 });
  const user = useAppSelector((s) => s.auth.user);
  const token = useAppSelector((s) => s.auth.access);
  const canPtz = hasPerm(user, "ptz.control");
  const [ptz] = usePtzMutation();
  const [layout, setLayout] = useState(4);
  const [focusedId, setFocusedId] = useState<number | null>(null);
  const [tour, setTour] = useState(false);
  const [offset, setOffset] = useState(0);
  const [fullscreen, setFullscreen] = useState(false);
  const [actionError, setActionError] = useState(false);
  const wallRef = useRef<HTMLDivElement>(null);

  const allEnabled = cameras.filter((camera) => camera.enabled);
  const focused = allEnabled.find((camera) => camera.id === focusedId);
  const { count, cols } = LAYOUTS.find((option) => option.count === layout) ?? LAYOUTS[1];
  const start = allEnabled.length ? offset % allEnabled.length : 0;
  const visible = focused ? [focused] : [...allEnabled.slice(start), ...allEnabled.slice(0, start)].slice(0, count);
  const active = focused || visible[0];

  useEffect(() => {
    if (!tour || focused || allEnabled.length <= count) return;
    const id = window.setInterval(() => setOffset((previous) => previous + count), 8000);
    return () => window.clearInterval(id);
  }, [tour, focused?.id, allEnabled.length, count]);

  useEffect(() => {
    const onFullscreen = () => setFullscreen(document.fullscreenElement === wallRef.current);
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !document.fullscreenElement && !event.defaultPrevented) {
        setFocusedId(null);
      }
    };
    document.addEventListener("fullscreenchange", onFullscreen);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("fullscreenchange", onFullscreen);
      document.removeEventListener("keydown", onKey);
    };
  }, []);

  const focus = (id: number) => {
    setTour(false);
    setActionError(false);
    setFocusedId(id);
  };

  const toggleFullscreen = async () => {
    setActionError(false);
    try {
      if (document.fullscreenElement === wallRef.current) await document.exitFullscreen();
      else await wallRef.current?.requestFullscreen();
    } catch {
      setActionError(true);
    }
  };
  const fullscreenCamera = (id: number) => {
    focus(id);
    if (document.fullscreenElement !== wallRef.current) void toggleFullscreen();
  };

  const snapshot = async () => {
    if (!active) return;
    setActionError(false);
    try {
      await authedDownload("/api/cameras/" + active.id + "/snapshot/", active.name + ".jpg", token, "POST");
    } catch {
      setActionError(true);
    }
  };

  return (
    <Box>
      <Typography variant="h4" sx={{ mb: 2 }}>{t("liveview.title")}</Typography>
      <Box sx={{
        display: "grid", gap: 1.5, alignItems: "start",
        gridTemplateColumns: { xs: "minmax(0, 1fr)", md: "185px minmax(0, 1fr)", xl: "205px minmax(0, 1fr) 205px" },
      }}>
        <Paper variant="outlined" sx={{ overflow: "hidden" }}>
          <Typography variant="subtitle2" sx={{ px: 1.5, py: 1.25, borderBottom: "1px solid", borderColor: "divider" }}>
            {t("liveview.selectCamera")}
          </Typography>
          <List dense disablePadding sx={{ maxHeight: { xs: 155, md: "min(64vh, 620px)" }, overflow: "auto" }}>
            {allEnabled.map((camera) => (
              <ListItemButton key={camera.id} selected={focused?.id === camera.id} onClick={() => focus(camera.id)}>
                <CameraStatusDot status={camera.status} />
                <ListItemText primary={camera.name} primaryTypographyProps={{ noWrap: true, dir: "auto" }} />
              </ListItemButton>
            ))}
          </List>
        </Paper>

        <Paper
          ref={wallRef}
          variant="outlined"
          sx={{
            minWidth: 0, overflow: "hidden", display: "flex", flexDirection: "column",
            "&:fullscreen": {
              backgroundColor: "black", borderRadius: 0,
              "& .MuiCardActionArea-root": { aspectRatio: "auto" },
            },
          }}
        >
          <Box sx={{
            flex: 1, minHeight: 0, display: "grid", gap: 0.75, p: 0.75, bgcolor: "background.default",
            gridTemplateColumns: "repeat(" + (focused ? 1 : cols) + ", minmax(0, 1fr))",
            ...(fullscreen ? { gridTemplateRows: "repeat(" + (focused ? 1 : cols) + ", minmax(0, 1fr))" } : {}),
          }}>
            {visible.map((camera) => (
              <LiveTile key={camera.id} camera={camera} focused={focused?.id === camera.id}
                onFocus={focus} onFullscreen={fullscreenCamera} />
            ))}
            {!focused && Array.from({ length: count - visible.length }, (_, i) => (
              <Box key={i} sx={{
                aspectRatio: "16 / 9", display: "grid", placeItems: "center",
                bgcolor: "action.hover", color: "text.disabled", borderRadius: 1,
              }}><VideocamOffIcon /></Box>
            ))}
          </Box>

          <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap sx={{ p: 1 }}>
            <ToggleButtonGroup size="small" exclusive value={focused ? null : layout} aria-label={t("liveview.layout")}
              onChange={(_, value: number | null) => {
                if (value === null) return;
                setLayout(value);
                setFocusedId(null);
                setOffset(0);
              }}>
              {LAYOUTS.map(({ count: panels }) => (
                <ToggleButton value={panels} key={panels}>{panels}</ToggleButton>
              ))}
            </ToggleButtonGroup>
            <ToggleButton size="small" value="tour" selected={tour} aria-label={t("liveview.tour")}
              onChange={() => { setFocusedId(null); setTour((running) => !running); }}>
              <SlideshowIcon fontSize="small" />
            </ToggleButton>
            {focused && <Button size="small" startIcon={<CloseFullscreenIcon />} onClick={() => setFocusedId(null)}>
              {t("liveview.backToGrid")}
            </Button>}
            <Box sx={{ flexGrow: 1 }} />
            {actionError && <Typography role="alert" variant="caption" color="error">{t("liveview.actionError")}</Typography>}
            <Tooltip title={t("liveview.snapshot")}>
              <span><IconButton aria-label={t("liveview.snapshot")} onClick={snapshot} disabled={!active}>
                <PhotoCameraIcon fontSize="small" />
              </IconButton></span>
            </Tooltip>
            <Tooltip title={t(fullscreen ? "liveview.exitFullscreen" : "liveview.wall")}>
              <IconButton aria-label={t(fullscreen ? "liveview.exitFullscreen" : "liveview.wall")} onClick={toggleFullscreen}>
                {fullscreen ? <FullscreenExitIcon /> : <FullscreenIcon />}
              </IconButton>
            </Tooltip>
          </Stack>
        </Paper>

        {canPtz && active && (
          <Stack spacing={1} sx={{ gridColumn: { md: "2", xl: "3" } }}>
            {active.ptz_enabled ? (
              <>
                <PtzPad cameraId={active.id} />
                {active.ptz_presets.length > 0 && (
                  <Paper variant="outlined">
                    <List dense>
                      {active.ptz_presets.map((preset) => (
                        <ListItemButton key={preset.id}
                          onClick={() => ptz({ id: active.id, action: "preset", token: preset.token })}>
                          <ListItemText primary={preset.name} />
                        </ListItemButton>
                      ))}
                    </List>
                  </Paper>
                )}
              </>
            ) : (
              <Paper variant="outlined" sx={{ p: 1.5 }}>
                <Typography variant="subtitle2">{t("liveview.ptz")}</Typography>
                <Typography variant="caption" color="text.secondary">{t("liveview.noPtz")}</Typography>
              </Paper>
            )}
          </Stack>
        )}
      </Box>
    </Box>
  );
}
