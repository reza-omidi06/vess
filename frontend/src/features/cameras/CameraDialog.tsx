import { useState } from "react";
import {
  Accordion, AccordionDetails, AccordionSummary, Alert, Box, Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle,
  Divider, FormControlLabel, Grid, MenuItem, Stack, Switch, TextField, Typography,
} from "@mui/material";
import TravelExploreIcon from "@mui/icons-material/TravelExplore";
import WifiFindIcon from "@mui/icons-material/WifiFind";
import ExpandMoreIcon from "@mui/icons-material/ExpandMore";
import { useTranslation } from "react-i18next";

import {
  useCreateCameraMutation, useIdentifyCameraMutation, useUpdateCameraMutation,
} from "../../api/endpoints";
import type { Camera } from "../../api/types";
import { useReadCameraStreamMutation, useTestCameraConnectionMutation, type CameraCapabilities, type DiscoveredCamera } from "../../api/endpointsCameraDiscovery";
import CameraDiscovery from "./CameraDiscovery";
import CameraStatusDot from "./CameraStatusDot";

interface Props {
  open: boolean;
  camera: Camera | null;
  cameras: Camera[];
  onCameraChange: (camera: Camera) => void;
  onClose: () => void;
}

const emptyForm = {
  name: "", location: "", rtsp_url: "", host: "", port: 554, path: "",
  username: "", password: "", onvif_host: "", onvif_port: 80, onvif_service: "", rtsp_transport: "tcp",
  enabled: true, ptz_enabled: false, onvif_enabled: false,
};

type ConnectionMethod = "onvif" | "hikvision" | "rtsp";
const HIKVISION_PATH = "/Streaming/Channels/101";

function urlHost(value: string) {
  try {
    return new URL(value).hostname.replace(/^\[|\]$/g, "");
  } catch {
    return "";
  }
}

export default function CameraDialog({ open, camera, cameras, onCameraChange, onClose }: Props) {
  const { t } = useTranslation();

  return (
    <Dialog open={open} onClose={onClose} maxWidth="md" fullWidth>
      <DialogTitle>{camera ? t("cameras.edit") : t("cameras.add")}</DialogTitle>
      {open && (
        <CameraForm
          key={camera?.id ?? "new"}
          camera={camera}
          cameras={cameras}
          onCameraChange={onCameraChange}
          onClose={onClose}
        />
      )}
    </Dialog>
  );
}

function CameraForm({ camera, cameras, onCameraChange, onClose }: {
  camera: Camera | null;
  cameras: Camera[];
  onCameraChange: (camera: Camera) => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const [initialForm] = useState(() => {
    if (!camera) return emptyForm;
    const {
      name, location, rtsp_url, host, port, path, username, onvif_host, onvif_port, enabled, ptz_enabled, onvif_enabled,
      onvif_service = "", rtsp_transport = "tcp",
    } = camera;
    return {
      name, location, rtsp_url, host, port, path, username, onvif_host, onvif_port, enabled, ptz_enabled, onvif_enabled, onvif_service, rtsp_transport, password: "",
    };
  });
  const [form, setForm] = useState(initialForm);
  const [address, setAddress] = useState(() => initialForm.onvif_host || urlHost(initialForm.rtsp_url) || initialForm.host);
  const [current, setCurrent] = useState(camera);
  const [device, setDevice] = useState<DiscoveredCamera>();
  const [capabilities, setCapabilities] = useState<CameraCapabilities>();
  const [method, setMethod] = useState<ConnectionMethod>(initialForm.onvif_enabled ? "onvif"
    : camera?.device_protocol === "HIKVISION" ? "hikvision" : "rtsp");
  const [advanced, setAdvanced] = useState(false);
  const [notice, setNotice] = useState<{ failed: boolean; message: string }>();
  const [saving, setSaving] = useState(false);
  const [createCamera] = useCreateCameraMutation();
  const [updateCamera] = useUpdateCameraMutation();
  const [testCamera, { isLoading: testing }] = useTestCameraConnectionMutation();
  const [identifyCamera, { isLoading: identifying }] = useIdentifyCameraMutation();
  const [readStream, { isLoading: readingStream }] = useReadCameraStreamMutation();
  const sourceReady = Boolean(form.rtsp_url.trim() || (form.host.trim() && form.path.startsWith("/")));
  const onvifHost = address.trim() || urlHost(form.rtsp_url) || form.host.trim();
  const connectionBusy = readingStream || saving;

  const selectMethod = (next: ConnectionMethod) => {
    setMethod(next);
    setNotice(undefined);
    setForm((previous) => ({
      ...previous,
      onvif_enabled: next === "onvif" && previous.onvif_enabled,
      path: next === "hikvision" && ["", "/"].includes(previous.path) ? HIKVISION_PATH : previous.path,
    }));
  };

  const set = <K extends keyof typeof emptyForm>(key: K, value: (typeof emptyForm)[K]) =>
    setForm((previous) => ({ ...previous, [key]: value }));

  const changeAddress = (next: string) => {
    setAddress(next);
    setDevice(undefined);
    setCapabilities(undefined);
    setNotice(undefined);
    setForm((previous) => {
      const differentStream = Boolean(previous.rtsp_url || (previous.host && previous.host.trim() !== address.trim()));
      return {
        ...previous, host: differentStream ? previous.host : next,
        onvif_host: previous.onvif_host || differentStream ? next : "",
        password: "", onvif_service: "", onvif_enabled: false,
      };
    });
  };

  const changeCamera = (id: number) => {
    const next = cameras.find((item) => item.id === id);
    if (!next || next.id === current?.id) return;
    const editedFields = (Object.keys(initialForm) as (keyof typeof initialForm)[])
      .some((key) => form[key] !== initialForm[key]);
    if (editedFields && !window.confirm(t("cameras.discardCameraDraft"))) return;
    onCameraChange(next);
  };

  const save = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!form.name.trim() || !sourceReady) return;
    setSaving(true);
    setNotice(undefined);
    try {
      const streamHost = urlHost(form.rtsp_url) || form.host.trim();
      const body = {
        ...form, host: form.host.trim(), onvif_host: onvifHost !== streamHost ? onvifHost : form.onvif_host.trim(),
        rtsp_url: form.rtsp_url.trim(), password: form.password || undefined,
        manufacturer: device?.host === onvifHost ? device.manufacturer : undefined,
        model: device?.host === onvifHost ? device.model : undefined,
      };
      const saved = current
        ? await updateCamera({ id: current.id, body }).unwrap()
        : await createCamera(body).unwrap();
      setCurrent(saved);
      onClose();
    } catch {
      setNotice({ failed: true, message: t("cameras.saveError") });
    } finally {
      setSaving(false);
    }
  };

  const test = async () => {
    setNotice(undefined);
    try {
      const { reachable } = await testCamera({
        camera: current?.id, host: form.host.trim(), port: form.port, path: form.path,
        rtsp_url: form.rtsp_url.trim(), username: form.username, password: form.password,
        transport: form.rtsp_transport,
      }).unwrap();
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

  const selectDevice = (selected: DiscoveredCamera) => {
    setNotice(undefined);
    setCapabilities(undefined);
    setDevice(selected);
    setAddress(selected.host);
    const hikvision = /hikvision|hilook/i.test(selected.manufacturer ?? "");
    setMethod(selected.onvif_port ? "onvif" : hikvision ? "hikvision" : "rtsp");
    setForm((previous) => ({
      ...previous,
      name: previous.name || selected.name || selected.model || selected.host,
      password: onvifHost === selected.host ? previous.password : "",
      host: selected.host,
      rtsp_url: "",
      port: selected.rtsp_port ?? 554,
      path: selected.rtsp_path ?? (hikvision && !selected.onvif_port ? HIKVISION_PATH : ""),
      onvif_host: selected.onvif_port ? selected.host : "",
      onvif_port: selected.onvif_port ?? 80,
      onvif_service: selected.onvif_service ?? "",
      onvif_enabled: false,
    }));
  };

  const findStream = async () => {
    if (!onvifHost || connectionBusy) return;
    setNotice(undefined);
    setCapabilities(undefined);
    try {
      const result = await readStream({
        host: onvifHost, port: form.onvif_port, endpoint: form.onvif_service,
        username: form.username, password: form.password, camera: current?.id,
      }).unwrap();
      if (result.capabilities.profiles || result.capabilities.services.length) {
        setCapabilities(result.capabilities);
      }
      if (result.info.manufacturer || result.info.model) {
        setDevice({
          host: onvifHost, protocols: device?.protocols ?? ["onvif"],
          onvif_port: form.onvif_port,
          manufacturer: result.info.manufacturer || device?.manufacturer,
          model: result.info.model || device?.model,
        });
      }
      if (!result.rtsp_url) {
        const found = Boolean(result.info.manufacturer || result.info.model || result.capabilities.profiles);
        setNotice({ failed: true, message: t(found ? "cameras.onvifReadOnly" : "cameras.onvifInvalid") });
        return;
      }
      const url = new URL(result.rtsp_url);
      const host = url.hostname.replace(/^\[|\]$/g, "");
      setAddress(onvifHost);
      setMethod("onvif");
      setForm((previous) => ({
        ...previous, rtsp_url: url.protocol === "rtsps:" ? result.rtsp_url! : "",
        host, port: Number(url.port || 554), path: (url.pathname || "/") + url.search,
        onvif_host: onvifHost, onvif_enabled: true,
      }));
      setNotice({ failed: false, message: t("cameras.streamIdentified") });
    } catch {
      setNotice({ failed: true, message: t("cameras.streamIdentificationFailed") });
    }
  };

  return (
    <Box component="form" onSubmit={save} sx={{ minHeight: 0, display: "flex", flexDirection: "column" }}>
      <DialogContent dividers>
        {camera && (
          <Box sx={{ mb: 2 }}>
            <TextField
              select
              id="camera-settings-picker"
              size="small"
              fullWidth
              label={t("cameras.selectCamera")}
              value={camera.id}
              disabled={saving || testing || identifying || readingStream}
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
        <Stack spacing={2.5}>
          {!camera && <CameraDiscovery selectedHost={device?.host ?? ""} disabled={readingStream || saving}
            onSelect={selectDevice} />}
          <Box component="section" aria-labelledby="camera-general-heading">
            <Stack spacing={2.5}>
              <Typography id="camera-general-heading" variant="subtitle1">{t("cameras.general")}</Typography>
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
                  {current.device_protocol && <Chip color="info" variant="outlined" label={current.device_protocol} />}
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
          </Box>
          <Divider />
          <Box component="section" aria-labelledby="camera-connection-heading">
            <Typography id="camera-connection-heading" variant="subtitle1" sx={{ mb: 1.5 }}>
              {t("cameras.connection")}
            </Typography>
            <Stack spacing={2}>
              <Grid container spacing={2}>
                <Grid item xs={12} sm={4}><TextField label={t("cameras.cameraAddress")} value={address} disabled={connectionBusy}
                  onChange={(e) => changeAddress(e.target.value)} fullWidth dir="ltr" /></Grid>
                <Grid item xs={12} sm={4}><TextField label={t("cameras.username")} value={form.username} disabled={connectionBusy}
                  onChange={(e) => set("username", e.target.value)} autoComplete="off" fullWidth dir="ltr" /></Grid>
                <Grid item xs={12} sm={4}><TextField label={t("cameras.password")} type="password" value={form.password} disabled={connectionBusy}
                  onChange={(e) => set("password", e.target.value)} autoComplete="new-password" fullWidth dir="ltr" /></Grid>
              </Grid>
              <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
                <Button variant="outlined" startIcon={<WifiFindIcon />} onClick={findStream} disabled={!onvifHost || connectionBusy || testing}>
                  {t("cameras.findStream")}
                </Button>
                <Button startIcon={<TravelExploreIcon />} onClick={test} disabled={!sourceReady || testing || connectionBusy}>
                  {t("cameras.testStream")}
                </Button>
              </Stack>
              {!sourceReady && <Typography variant="body2" color="text.secondary">{t("cameras.discoveryNeedsStream")}</Typography>}
              <Accordion disableGutters variant="outlined" expanded={advanced} onChange={(_, value) => setAdvanced(value)}>
                <AccordionSummary expandIcon={<ExpandMoreIcon />} id="camera-advanced-heading" aria-controls="camera-advanced-panel">
                  {t("cameras.advancedConnection")}
                </AccordionSummary>
                <AccordionDetails>
                  <Grid container spacing={2}>
                    <Grid item xs={12} sm={6}>
                      <TextField select fullWidth label={t("cameras.connectionMethod")} value={method}
                        disabled={connectionBusy} onChange={(event) => selectMethod(event.target.value as ConnectionMethod)}>
                        {(["onvif", "hikvision", "rtsp"] as const).map((option) =>
                          <MenuItem value={option} key={option}>{t("cameras.connectionModes." + option)}</MenuItem>)}
                      </TextField>
                    </Grid>
                    <Grid item xs={12} sm={6}>
                      <TextField select fullWidth label={t("cameras.rtspTransport")} value={form.rtsp_transport} disabled={connectionBusy}
                        onChange={(event) => set("rtsp_transport", event.target.value)}>
                        <MenuItem value="auto">{t("cameras.transportAuto")}</MenuItem>
                        <MenuItem value="tcp">TCP</MenuItem>
                        <MenuItem value="udp">UDP</MenuItem>
                        {form.rtsp_transport === "multicast" && <MenuItem value="multicast">Multicast</MenuItem>}
                      </TextField>
                    </Grid>
                    <Grid item xs={12}>
                      <TextField label={t("cameras.rtspUrl")} value={form.rtsp_url} disabled={connectionBusy}
                        onChange={(e) => set("rtsp_url", e.target.value)} type="password" autoComplete="off" fullWidth dir="ltr" />
                    </Grid>
                    <Grid item xs={12} sm={6}>
                      <TextField label={t("cameras.streamHost")} value={form.host} disabled={connectionBusy}
                        onChange={(e) => set("host", e.target.value)} fullWidth dir="ltr" />
                    </Grid>
                    <Grid item xs={6} sm={3}>
                      <TextField label={t("cameras.rtspPort")} type="number" inputProps={{ min: 1, max: 65535 }} value={form.port}
                        disabled={connectionBusy} onChange={(e) => set("port", Number(e.target.value))} fullWidth dir="ltr" />
                    </Grid>
                    <Grid item xs={6} sm={3}>
                      <TextField label={t("cameras.onvifPort")} type="number" value={form.onvif_port} inputProps={{ min: 1, max: 65535 }}
                        disabled={connectionBusy} onChange={(e) => {
                          setCapabilities(undefined);
                          setForm((previous) => ({ ...previous, onvif_port: Number(e.target.value), onvif_service: "", onvif_enabled: false }));
                        }} fullWidth dir="ltr" />
                    </Grid>
                    <Grid item xs={12}>
                      <TextField label={t("cameras.path")} value={form.path} disabled={connectionBusy}
                        onChange={(e) => set("path", e.target.value)} fullWidth dir="ltr" />
                    </Grid>
                    {form.onvif_service && <Grid item xs={12}>
                      <Typography variant="body2" color="text.secondary">
                        {t("cameras.onvifService")} · <bdi dir="ltr">{form.onvif_service}</bdi>
                      </Typography>
                    </Grid>}
                  </Grid>
                </AccordionDetails>
              </Accordion>
              {(capabilities || device?.manufacturer || device?.model) && (
                <Box>
                  {capabilities && <Typography variant="caption" color="text.secondary">{t("cameras.reportedCapabilities")}</Typography>}
                  <Stack direction="row" spacing={1} useFlexGap flexWrap="wrap">
                    {device?.manufacturer && <Chip size="small" label={device.manufacturer} />}
                    {device?.model && <Chip size="small" label={device.model} />}
                    {capabilities && capabilities.profiles > 0 && <Chip size="small" label={t("cameras.streamProfiles", { count: capabilities.profiles })} />}
                    {capabilities?.services.map((service) => (
                      <Chip key={service} size="small" variant="outlined" label={t("cameras.services." + service)} />
                    ))}
                  </Stack>
                </Box>
              )}
            </Stack>
          </Box>
          {notice && <Alert severity={notice.failed ? "error" : "success"}>{notice.message}</Alert>}
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>{t("common.cancel")}</Button>
        <Box sx={{ flex: 1 }} />
        <Button type="submit" variant="contained"
          disabled={!form.name.trim() || !sourceReady || saving || readingStream}>
          {t("common.save")}
        </Button>
      </DialogActions>
    </Box>
  );
}
