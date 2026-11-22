import { useEffect, useState } from "react";
import {
  Alert,
  Box,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControlLabel,
  Grid,
  MenuItem,
  Stack,
  Switch,
  TextField,
  Typography,
} from "@mui/material";
import TravelExploreIcon from "@mui/icons-material/TravelExplore";
import WifiFindIcon from "@mui/icons-material/WifiFind";
import { useTranslation } from "react-i18next";

import {
  useCreateCameraMutation,
  useOnvifProbeMutation,
  useSchedulesQuery,
  useTestCameraMutation,
  useUpdateCameraMutation,
  useUpdateScheduleMutation,
} from "../../api/endpoints";
import type { Camera } from "../../api/types";

interface Props {
  open: boolean;
  camera: Camera | null;
  onClose: () => void;
}

const emptyForm = {
  name: "",
  location: "",
  rtsp_url: "",
  host: "",
  port: 554,
  path: "/",
  username: "",
  password: "",
  onvif_host: "",
  onvif_port: 80,
  enabled: true,
  ptz_enabled: false,
};

export default function CameraDialog({ open, camera, onClose }: Props) {
  const { t } = useTranslation();
  const [form, setForm] = useState<any>(emptyForm);
  const [recordMode, setRecordMode] = useState("off");
  const [retention, setRetention] = useState(14);
  const [testResult, setTestResult] = useState<string | null>(null);

  const [createCamera, { isLoading: creating }] = useCreateCameraMutation();
  const [updateCamera, { isLoading: updating }] = useUpdateCameraMutation();
  const [testCamera, { isLoading: testing }] = useTestCameraMutation();
  const [onvifProbe, { isLoading: probing }] = useOnvifProbeMutation();
  const { data: schedules } = useSchedulesQuery();
  const [updateSchedule] = useUpdateScheduleMutation();

  useEffect(() => {
    if (camera) {
      setForm({ ...emptyForm, ...camera, password: "" });
      const sched = schedules?.find((s) => s.camera === camera.id);
      setRecordMode(sched?.mode || "off");
      setRetention(sched?.retention_days || 14);
    } else {
      setForm(emptyForm);
      setRecordMode("off");
      setRetention(14);
    }
    setTestResult(null);
  }, [camera, open, schedules]);

  const set = (k: string, v: any) => setForm((f: any) => ({ ...f, [k]: v }));

  const save = async () => {
    const body: any = { ...form };
    if (!body.password) delete body.password;
    let saved: Camera;
    if (camera) {
      saved = await updateCamera({ id: camera.id, body }).unwrap();
    } else {
      saved = await createCamera(body).unwrap();
    }
    // Sync recording schedule if one exists for this camera.
    const sched = schedules?.find((s) => s.camera === saved.id);
    if (sched) {
      await updateSchedule({
        id: sched.id,
        body: { mode: recordMode as any, retention_days: retention },
      });
    }
    onClose();
  };

  const doTest = async () => {
    if (!camera) return;
    const r = await testCamera(camera.id).unwrap();
    setTestResult(r.reachable ? t("cameras.reachable") : t("cameras.unreachable"));
  };

  const doProbe = async () => {
    const r = await onvifProbe({
      host: form.onvif_host || form.host,
      port: form.onvif_port,
      username: form.username,
      password: form.password,
    }).unwrap();
    if (r.rtsp_url) set("rtsp_url", r.rtsp_url);
    if (r.info?.manufacturer) set("manufacturer", r.info.manufacturer);
  };

  return (
    <Dialog open={open} onClose={onClose} maxWidth="md" fullWidth>
      <DialogTitle>{camera ? t("cameras.edit") : t("cameras.add")}</DialogTitle>
      <DialogContent dividers>
        <Grid container spacing={2}>
          <Grid item xs={12} sm={6}>
            <TextField
              label={t("cameras.name")}
              value={form.name}
              onChange={(e) => set("name", e.target.value)}
              fullWidth
            />
          </Grid>
          <Grid item xs={12} sm={6}>
            <TextField
              label={t("cameras.location")}
              value={form.location}
              onChange={(e) => set("location", e.target.value)}
              fullWidth
            />
          </Grid>
          <Grid item xs={12}>
            <TextField
              label={t("cameras.rtspUrl")}
              placeholder="rtsp://user:pass@host:554/stream"
              value={form.rtsp_url}
              onChange={(e) => set("rtsp_url", e.target.value)}
              fullWidth
              dir="ltr"
            />
          </Grid>
          <Grid item xs={6} sm={4}>
            <TextField
              label={t("cameras.host")}
              value={form.host}
              onChange={(e) => set("host", e.target.value)}
              fullWidth
              dir="ltr"
            />
          </Grid>
          <Grid item xs={6} sm={2}>
            <TextField
              label={t("cameras.port")}
              type="number"
              value={form.port}
              onChange={(e) => set("port", Number(e.target.value))}
              fullWidth
            />
          </Grid>
          <Grid item xs={12} sm={6}>
            <TextField
              label={t("cameras.path")}
              value={form.path}
              onChange={(e) => set("path", e.target.value)}
              fullWidth
              dir="ltr"
            />
          </Grid>
          <Grid item xs={12} sm={6}>
            <TextField
              label={t("cameras.username")}
              value={form.username}
              onChange={(e) => set("username", e.target.value)}
              fullWidth
              dir="ltr"
            />
          </Grid>
          <Grid item xs={12} sm={6}>
            <TextField
              label={t("cameras.password")}
              type="password"
              value={form.password}
              onChange={(e) => set("password", e.target.value)}
              fullWidth
              dir="ltr"
            />
          </Grid>

          <Grid item xs={12}>
            <Typography variant="subtitle2" color="text.secondary" sx={{ mt: 1 }}>
              {t("cameras.onvif")}
            </Typography>
          </Grid>
          <Grid item xs={6} sm={4}>
            <TextField
              label="ONVIF host"
              value={form.onvif_host}
              onChange={(e) => set("onvif_host", e.target.value)}
              fullWidth
              dir="ltr"
            />
          </Grid>
          <Grid item xs={6} sm={2}>
            <TextField
              label="ONVIF port"
              type="number"
              value={form.onvif_port}
              onChange={(e) => set("onvif_port", Number(e.target.value))}
              fullWidth
            />
          </Grid>
          <Grid item xs={12} sm={6}>
            <Button
              variant="outlined"
              startIcon={<WifiFindIcon />}
              onClick={doProbe}
              disabled={probing}
              sx={{ mt: 1 }}
            >
              {t("cameras.onvifProbe")}
            </Button>
          </Grid>

          <Grid item xs={12}>
            <Typography variant="subtitle2" color="text.secondary" sx={{ mt: 1 }}>
              {t("cameras.recording")}
            </Typography>
          </Grid>
          <Grid item xs={12} sm={6}>
            <TextField
              select
              label={t("cameras.recordMode")}
              value={recordMode}
              onChange={(e) => setRecordMode(e.target.value)}
              fullWidth
            >
              {["off", "continuous", "motion", "scheduled"].map((m) => (
                <MenuItem key={m} value={m}>
                  {t(`recordModes.${m}`)}
                </MenuItem>
              ))}
            </TextField>
          </Grid>
          <Grid item xs={12} sm={6}>
            <TextField
              label={t("cameras.retention")}
              type="number"
              value={retention}
              onChange={(e) => setRetention(Number(e.target.value))}
              fullWidth
            />
          </Grid>

          <Grid item xs={12}>
            <Stack direction="row" spacing={3} alignItems="center">
              <FormControlLabel
                control={
                  <Switch
                    checked={form.enabled}
                    onChange={(e) => set("enabled", e.target.checked)}
                  />
                }
                label={t("cameras.enabled")}
              />
              <FormControlLabel
                control={
                  <Switch
                    checked={form.ptz_enabled}
                    onChange={(e) => set("ptz_enabled", e.target.checked)}
                  />
                }
                label={t("cameras.ptzEnabled")}
              />
              {camera && (
                <Button
                  variant="text"
                  startIcon={<TravelExploreIcon />}
                  onClick={doTest}
                  disabled={testing}
                >
                  {t("cameras.test")}
                </Button>
              )}
            </Stack>
          </Grid>
          {testResult && (
            <Grid item xs={12}>
              <Alert severity={testResult === t("cameras.reachable") ? "success" : "error"}>
                {testResult}
              </Alert>
            </Grid>
          )}
        </Grid>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>{t("cameras.cancel")}</Button>
        <Box sx={{ flexGrow: 1 }} />
        <Button variant="contained" onClick={save} disabled={creating || updating}>
          {t("cameras.save")}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
