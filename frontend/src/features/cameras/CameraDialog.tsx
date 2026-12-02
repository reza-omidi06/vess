import { useState } from "react";
import {
  Alert, Box, Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle,
  FormControlLabel, Grid, MenuItem, Stack, Switch, Tab, Tabs, TextField, Typography, useMediaQuery,
} from "@mui/material";
import type { Theme } from "@mui/material/styles";
import TravelExploreIcon from "@mui/icons-material/TravelExplore";
import WifiFindIcon from "@mui/icons-material/WifiFind";
import { useTranslation } from "react-i18next";

import {
  useCreateCameraMutation, useCreateScheduleMutation, useIdentifyCameraMutation,
  useSchedulesQuery, useTestCameraMutation, useUpdateCameraMutation, useUpdateScheduleMutation,
} from "../../api/endpoints";
import type { Camera, RecordingSchedule } from "../../api/types";
import CameraStatusDot from "./CameraStatusDot";

interface Props {
  open: boolean;
  camera: Camera | null;
  cameras: Camera[];
  onCameraChange: (camera: Camera) => void;
  onClose: () => void;
}

const emptyForm = {
  name: "", location: "", rtsp_url: "", host: "", port: 554, path: "/",
  username: "", password: "", onvif_host: "", onvif_port: 80,
  enabled: true, ptz_enabled: false,
};

const MODES: RecordingSchedule["mode"][] = ["off", "continuous", "motion", "scheduled"];
const SECTIONS = ["cameras.general", "cameras.connection", "cameras.recording"];

export default function CameraDialog({ open, camera, cameras, onCameraChange, onClose }: Props) {
  const { t } = useTranslation();
  const [section, setSection] = useState(0);
  const { data: schedules, isFetching } = useSchedulesQuery(undefined, { skip: !open });
  const close = () => {
    setSection(0);
    onClose();
  };

  return (
    <Dialog open={open} onClose={close} maxWidth="md" fullWidth>
      <DialogTitle>{camera ? t("cameras.edit") : t("cameras.add")}</DialogTitle>
      {open && (
        <CameraForm
          key={camera?.id ?? "new"}
          camera={camera}
          cameras={cameras}
          schedule={schedules?.find(({ camera: id }) => id === camera?.id)}
          loadingSchedule={isFetching && !schedules}
          section={section}
          onSectionChange={setSection}
          onCameraChange={onCameraChange}
          onClose={close}
        />
      )}
    </Dialog>
  );
}

function CameraForm({ camera, cameras, schedule, loadingSchedule, section, onSectionChange, onCameraChange, onClose }: {
  camera: Camera | null;
  cameras: Camera[];
  schedule?: RecordingSchedule;
  loadingSchedule: boolean;
  section: number;
  onSectionChange: (section: number) => void;
  onCameraChange: (camera: Camera) => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const desktop = useMediaQuery((theme: Theme) => theme.breakpoints.up("md"));
  const [initialForm] = useState(() => {
    if (!camera) return emptyForm;
    const { name, location, rtsp_url, host, port, path, username, onvif_host, onvif_port, enabled, ptz_enabled } = camera;
    return { name, location, rtsp_url, host, port, path, username, onvif_host, onvif_port, enabled, ptz_enabled, password: "" };
  });
  const [form, setForm] = useState(initialForm);
  const [current, setCurrent] = useState(camera);
  const [recordMode, setRecordMode] = useState<RecordingSchedule["mode"]>();
  const [retention, setRetention] = useState<number>();
  const [notice, setNotice] = useState<{ failed: boolean; message: string }>();
  const [saving, setSaving] = useState(false);
  const [createCamera] = useCreateCameraMutation();
  const [updateCamera] = useUpdateCameraMutation();
  const [testCamera, { isLoading: testing }] = useTestCameraMutation();
  const [identifyCamera, { isLoading: identifying }] = useIdentifyCameraMutation();
  const [createSchedule] = useCreateScheduleMutation();
  const [updateSchedule] = useUpdateScheduleMutation();

  const set = <K extends keyof typeof emptyForm>(key: K, value: (typeof emptyForm)[K]) =>
    setForm((previous) => ({ ...previous, [key]: value }));

  const changeCamera = (id: number) => {
    const next = cameras.find((item) => item.id === id);
    if (!next || next.id === current?.id) return;
    const editedFields = (Object.keys(initialForm) as (keyof typeof initialForm)[])
      .some((key) => form[key] !== initialForm[key]);
    const editedSchedule = (recordMode ?? schedule?.mode ?? "off") !== (schedule?.mode ?? "off")
      || (retention ?? schedule?.retention_days ?? 14) !== (schedule?.retention_days ?? 14);
    if ((editedFields || editedSchedule) && !window.confirm(t("cameras.discardCameraDraft"))) return;
    onCameraChange(next);
  };

  const save = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!form.name.trim()) return;
    setSaving(true);
    setNotice(undefined);
    try {
      const body = { ...form, password: form.password || undefined };
      const saved = current
        ? await updateCamera({ id: current.id, body }).unwrap()
        : await createCamera(body).unwrap();
      setCurrent(saved);
      const mode = recordMode ?? schedule?.mode ?? "off";
      const days = retention ?? schedule?.retention_days ?? 14;
      if (schedule && (mode !== schedule.mode || days !== schedule.retention_days)) {
        await updateSchedule({ id: schedule.id, body: { mode, retention_days: days } }).unwrap();
      } else if (!schedule && (mode !== "off" || days !== 14)) {
        await createSchedule({ camera: saved.id, mode, retention_days: days }).unwrap();
      }
      onClose();
    } catch {
      setNotice({ failed: true, message: t("cameras.saveError") });
    } finally {
      setSaving(false);
    }
  };

  const test = async () => {
    if (!current) return;
    try {
      const { reachable } = await testCamera(current.id).unwrap();
      setNotice({ failed: !reachable, message: t(reachable ? "cameras.reachable" : "cameras.unreachable") });
    } catch {
      setNotice({ failed: true, message: t("cameras.unreachable") });
    }
  };

  const identify = async () => {
    if (!current) return;
    try {
      const found = await identifyCamera(current.id).unwrap();
      setCurrent(found);
      setNotice({
        failed: !found.manufacturer,
        message: t(found.manufacturer ? "cameras.identifySuccess" : "cameras.identifyError"),
      });
    } catch {
      setNotice({ failed: true, message: t("cameras.identifyError") });
    }
  };

  return (
    <Box component="form" onSubmit={save}>
      <DialogContent dividers sx={{ p: 0 }}>
        {camera && (
          <Box sx={{ px: { xs: 2, sm: 3 }, py: 2, borderBottom: "1px solid", borderColor: "divider" }}>
            <TextField
              select
              id="camera-settings-picker"
              size="small"
              fullWidth
              label={t("cameras.selectCamera")}
              value={camera.id}
              disabled={saving || testing || identifying}
              onChange={(event) => changeCamera(Number(event.target.value))}
              SelectProps={{ MenuProps: { PaperProps: { sx: { maxHeight: 330 } } } }}
              sx={{ maxWidth: 345 }}
            >
              {[...cameras].sort((a, b) => (a.nvr_channel ?? Infinity) - (b.nvr_channel ?? Infinity))
                .map((item) => (
                  <MenuItem key={item.id} value={item.id}>
                    <span dir="auto">{item.name}</span>
                  </MenuItem>
                ))}
            </TextField>
          </Box>
        )}
        <Box sx={{ display: "flex", flexDirection: { xs: "column", md: "row" }, minHeight: 265 }}>
          <Tabs
            value={section}
            aria-label={t(camera ? "cameras.edit" : "cameras.add")}
            orientation={desktop ? "vertical" : "horizontal"}
            variant={desktop ? "standard" : "fullWidth"}
            onChange={(_, selected) => { onSectionChange(selected); setNotice(undefined); }}
            sx={{
              flexShrink: 0, width: { md: 167 }, bgcolor: "background.default",
              borderBottom: { xs: "1px solid", md: 0 },
              borderInlineEnd: { md: "1px solid" },
              borderColor: "divider",
              "& .MuiTab-root": { minWidth: 0, alignItems: desktop ? "flex-start" : "center" },
            }}
          >
            {SECTIONS.map((label, index) => (
              <Tab key={label} label={t(label)} id={"camera-settings-tab-" + index} aria-controls="camera-settings-panel" />
            ))}
          </Tabs>
          <Box role="tabpanel" id="camera-settings-panel" aria-labelledby={"camera-settings-tab-" + section}
            sx={{ flex: 1, minWidth: 0, p: { xs: 2, sm: 3 } }}>
              {section === 0 && (
                <Stack spacing={2.5}>
                  <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
                    <TextField label={t("cameras.name")} value={form.name} onChange={(e) => set("name", e.target.value)} fullWidth />
                    <TextField label={t("cameras.location")} value={form.location} onChange={(e) => set("location", e.target.value)} fullWidth />
                  </Stack>
                  {current && (
                    <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>
                      <CameraStatusDot status={current.status} />
                      <Typography>{t("status." + current.status)}</Typography>
                      <Chip variant="outlined" label={current.manufacturer || t("status.unknown")} />
                      {current.model && <Chip variant="outlined" label={current.model} />}
                      <Chip color="info" variant="outlined" label={current.device_protocol || "ONVIF"} />
                      {current.nvr_channel != null && <Chip label={t("cameras.nvrChannel", { channel: current.nvr_channel })} />}
                      <Box sx={{ flex: 1 }} />
                      <Button startIcon={<WifiFindIcon />} onClick={identify} disabled={identifying}>
                        {t("cameras.identify")}
                      </Button>
                    </Stack>
                  )}
                  <Stack direction="row" spacing={2}>
                    <FormControlLabel control={<Switch checked={form.enabled} onChange={(e) => set("enabled", e.target.checked)} />} label={t("cameras.enabled")} />
                    <FormControlLabel control={<Switch checked={form.ptz_enabled} onChange={(e) => set("ptz_enabled", e.target.checked)} />} label={t("cameras.ptzEnabled")} />
                  </Stack>
                </Stack>
              )}
              {section === 1 && (
                <Grid container spacing={2}>
                  <Grid item xs={12}>
                    <TextField label={t("cameras.rtspUrl")} value={form.rtsp_url} onChange={(e) => set("rtsp_url", e.target.value)}
                      type="password" autoComplete="off" fullWidth dir="ltr" />
                  </Grid>
                  <Grid item xs={8} sm={4}><TextField label={t("cameras.host")} value={form.host} onChange={(e) => set("host", e.target.value)} fullWidth dir="ltr" /></Grid>
                  <Grid item xs={4} sm={2}><TextField label={t("cameras.port")} type="number" value={form.port} onChange={(e) => set("port", Number(e.target.value))} fullWidth dir="ltr" /></Grid>
                  <Grid item xs={12} sm={6}><TextField label={t("cameras.path")} value={form.path} onChange={(e) => set("path", e.target.value)} fullWidth dir="ltr" /></Grid>
                  <Grid item xs={12} sm={6}><TextField label={t("cameras.username")} value={form.username} onChange={(e) => set("username", e.target.value)} autoComplete="off" fullWidth dir="ltr" /></Grid>
                  <Grid item xs={12} sm={6}><TextField label={t("cameras.password")} type="password" value={form.password} onChange={(e) => set("password", e.target.value)} autoComplete="new-password" fullWidth dir="ltr" /></Grid>
                  <Grid item xs={8} sm={4}><TextField label={t("cameras.onvifHost")} value={form.onvif_host} onChange={(e) => set("onvif_host", e.target.value)} fullWidth dir="ltr" /></Grid>
                  <Grid item xs={4} sm={2}><TextField label={t("cameras.onvifPort")} type="number" value={form.onvif_port} onChange={(e) => set("onvif_port", Number(e.target.value))} fullWidth dir="ltr" /></Grid>
                  {current && (
                    <Grid item xs={12} sm={6}><Button startIcon={<TravelExploreIcon />} onClick={test} disabled={testing}>{t("cameras.test")}</Button></Grid>
                  )}
                </Grid>
              )}
              {section === 2 && (
                <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
                  <TextField select label={t("cameras.recordMode")} value={recordMode ?? schedule?.mode ?? "off"}
                    onChange={(e) => setRecordMode(e.target.value as RecordingSchedule["mode"])} fullWidth disabled={loadingSchedule}>
                    {MODES.map((mode) => <MenuItem key={mode} value={mode}>{t("recordModes." + mode)}</MenuItem>)}
                  </TextField>
                  <TextField label={t("cameras.retention")} type="number" value={retention ?? schedule?.retention_days ?? 14}
                    onChange={(e) => setRetention(Number(e.target.value))} inputProps={{ min: 1 }} fullWidth disabled={loadingSchedule} />
                </Stack>
              )}
              {notice && <Alert severity={notice.failed ? "error" : "success"} sx={{ mt: 2 }}>{notice.message}</Alert>}
          </Box>
        </Box>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>{t("common.cancel")}</Button>
        <Box sx={{ flex: 1 }} />
        <Button type="submit" variant="contained" disabled={!form.name.trim() || saving || loadingSchedule}>{t("common.save")}</Button>
      </DialogActions>
    </Box>
  );
}
