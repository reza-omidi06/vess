import { useState, type FormEvent } from "react";
import {
  Accordion, AccordionDetails, AccordionSummary, Alert, Box, Button, Dialog, DialogActions, DialogContent,
  DialogTitle, FormControlLabel, MenuItem, Stack, Switch, TextField, Typography,
} from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import ExpandMoreIcon from "@mui/icons-material/ExpandMore";
import { useTranslation } from "react-i18next";

import {
  useCaptureRuleReferenceMutation, useCreateAnalyticsRuleMutation, useRuleNotificationOptionsQuery,
  useUpdateAnalyticsRuleMutation,
} from "../../api/endpointsPhase2";
import type { AnalyticsRule, Camera } from "../../api/types";
import StorageFolderField from "../settings/StorageFolderField";
import RuleAreaPicker from "./RuleAreaPicker";
import { NotificationFields, readableError, RuleSection, SeveritySelect } from "./RuleResponse";
import { cameraBrand, cameraRuleEditorState, cameraRuleKinds, isCameraRuleKind, ruleDefaults, type Direction } from "./ruleEditorModel";
import { ruleTemplates } from "./ruleCatalog";

const days = [5, 6, 0, 1, 2, 3, 4];

export default function CameraRuleEditor({ cameras, rules, rule, onClose }: {
  cameras: Camera[]; rules: AnalyticsRule[]; rule?: AnalyticsRule; onClose: () => void;
}) {
  const { t, i18n } = useTranslation();
  const fa = i18n.dir() === "rtl";
  const [form, setForm] = useState(() => cameraRuleEditorState(rule));
  const [brandFilter, setBrandFilter] = useState("");
  const [presetId, setPresetId] = useState(0);
  const [error, setError] = useState("");
  const [reference, setReference] = useState<{ reference_token: string; image: string }>();
  const [capture, { isLoading: capturing }] = useCaptureRuleReferenceMutation();
  const [create, { isLoading: creating }] = useCreateAnalyticsRuleMutation();
  const [update, { isLoading: updating }] = useUpdateAnalyticsRuleMutation();
  const { data: notificationOptions } = useRuleNotificationOptionsQuery();
  const set = <K extends keyof typeof form>(key: K, value: (typeof form)[K]) =>
    setForm((previous) => ({ ...previous, [key]: value }));
  const currentCamera = cameras.find((camera) => camera.id === form.cameraId);
  const selectedBrand = currentCamera ? cameraBrand(currentCamera).id : brandFilter;
  const brandChoices = [...new Map(cameras.map((camera) => {
    const brand = cameraBrand(camera);
    return [brand.id, brand] as const;
  })).values()].sort((a, b) => a.label.localeCompare(b.label, fa ? "fa" : "en"));
  const availableCameras = selectedBrand
    ? cameras.filter((camera) => cameraBrand(camera).id === selectedBrand) : cameras;
  const storedPresets = rules.filter((item) => {
    const camera = cameras.find((candidate) => candidate.id === item.camera);
    return camera && cameraBrand(camera).id === selectedBrand && isCameraRuleKind(item.kind);
  });

  const kind = form.kind;
  const motion = kind === "motion";
  const line = kind === "tripwire";
  const object = kind === "object_change";
  const plate = kind === "alpr";
  const offline = kind === "offline";
  const hasImage = motion || line || object || plate;
  const smsAvailable = notificationOptions?.sms_available === true;
  const plateAvailable = notificationOptions?.plate_available === true;
  const originalRegion = rule?.config.region;
  const keptReference = rule?.kind === "object_change" && rule.reference_ready
    && JSON.stringify(originalRegion) === JSON.stringify(form.regions[0]);
  const template = ruleTemplates.find((entry) => entry.kind === kind);
  const conditionName = plate ? t("rules.conditions.alpr") : template ? (fa ? template.label : template.labelEn) : "";
  const ready = Boolean(kind && form.cameraId && (!form.custom || form.name.trim())
    && (!motion || form.regions.length)
    && (!line || form.lines.length)
    && (!object || (form.regions.length && (reference || keptReference)))
    && (!plate || (form.regions.length && (plateAvailable || !form.enabled)))
    && (!form.actions.sms || (smsAvailable && form.actions.phone.trim()))
    && form.schedule.every(({ start, end }) => start && end && start !== end));

  const selectKind = (value: string, custom: boolean) => {
    setPresetId(0);
    setError("");
    if (value === kind) {
      set("custom", custom);
      return;
    }
    const nextKind = isCameraRuleKind(value) ? value : "";
    const defaults = ruleDefaults(nextKind || "motion");
    setReference(undefined);
    setForm((old) => ({
      ...old, ...defaults, kind: nextKind, custom, regions: [], exclusions: [], lines: [],
      enabled: nextKind === "alpr" && !plateAvailable ? false : old.enabled,
    }));
  };

  const selectBrand = (brand: string) => {
    setBrandFilter(brand);
    setPresetId(0);
    setError("");
    if (brand === selectedBrand) return;
    setReference(undefined);
    setForm((old) => ({ ...old, cameraId: 0, regions: [], exclusions: [], lines: [] }));
  };

  const selectCamera = (id: number) => {
    setPresetId(0);
    setReference(undefined);
    setError("");
    setForm((old) => ({ ...old, cameraId: id, regions: [], exclusions: [], lines: [] }));
  };

  const copyPreset = (id: number) => {
    const source = storedPresets.find((item) => item.id === id);
    const settings = cameraRuleEditorState(source);
    setPresetId(id);
    setReference(undefined);
    setError("");
    setForm((old) => ({
      ...settings, cameraId: old.cameraId, name: "", regions: [], exclusions: [], lines: [],
    }));
  };

  const captureReference = async () => {
    setError("");
    try {
      const captured = await capture(form.cameraId).unwrap();
      setReference(captured);
    } catch (reason) {
      setError(readableError(reason) || t("events.snapshotUnavailable"));
    }
  };

  const save = async (event: FormEvent) => {
    event.preventDefault();
    if (!kind || !ready) return;
    setError("");
    const body = {
      kind,
      enabled: form.enabled,
      interval_seconds: form.interval,
      config: {
        name: form.name.trim() || conditionName,
        brand: selectedBrand, template: kind, custom: form.custom,
        output_folder: form.folder.trim(), save_snapshot: !offline && form.saveSnapshot,
        save_clip: !offline && form.saveClip, clip_seconds: form.clipSeconds,
        crop_snapshot: (motion || object || plate) && form.cropSnapshot,
        actions: { ...form.actions, phone: form.actions.phone.trim(), message: form.actions.message.trim() },
        severity: form.severity, schedule: form.schedule, cooldown_seconds: form.cooldown,
        ...(line ? { direction: form.direction, lines: form.lines } : { min_active_seconds: form.duration }),
        ...((motion || line || object) ? { pixel_threshold: form.threshold } : {}),
        ...(motion ? { regions: form.regions, exclusions: form.exclusions } : {}),
        ...((object || plate) ? { region: form.regions[0] } : {}),
        ...((motion || object) ? { min_changed_percent: form.change } : {}),
        ...(plate ? { country: "ir", min_confidence: form.plateConfidence, watchlist_only: form.watchlistOnly } : {}),
      },
      ...(object && reference ? { reference_token: reference.reference_token } : {}),
    };
    try {
      if (rule) await update({ id: rule.id, body }).unwrap();
      else await create({ ...body, camera: form.cameraId }).unwrap();
      onClose();
    } catch (reason) {
      setError(readableError(reason) || t("events.ruleError"));
    }
  };

  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="md">
      <DialogTitle>{t(rule ? "rules.edit" : "rules.add")}</DialogTitle>
      <Box component="form" onSubmit={save} sx={{ minHeight: 0, display: "flex", flexDirection: "column", overflow: "hidden" }}>
        <DialogContent dividers sx={{ bgcolor: "background.default", overscrollBehavior: "contain" }}>
          <Stack spacing={2}>
            <RuleSection title={t("rules.sourceAndCondition")}>
              <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
                <TextField select fullWidth label={t("rules.brand")} value={selectedBrand}
                  disabled={Boolean(rule) || capturing} onChange={(e) => selectBrand(e.target.value)}>
                  <MenuItem value="">{t("rules.allDetectedBrands")}</MenuItem>
                  {brandChoices.map((brand) => <MenuItem key={brand.id} value={brand.id}>{brand.label}</MenuItem>)}
                </TextField>
                <TextField select fullWidth label={t("events.camera")} value={form.cameraId || ""}
                  disabled={Boolean(rule) || capturing} onChange={(e) => selectCamera(Number(e.target.value))}>
                  {availableCameras.map((camera) => <MenuItem key={camera.id} value={camera.id}>{camera.name}</MenuItem>)}
                </TextField>
              </Stack>
              {!rule && storedPresets.length > 0 && (
                <TextField select label={t("rules.storedPreset")} value={presetId}
                  onChange={(e) => copyPreset(Number(e.target.value))}>
                  <MenuItem value={0}>{t("rules.newConfiguration")}</MenuItem>
                  {storedPresets.map((preset) => <MenuItem key={preset.id} value={preset.id}>
                    {String(preset.config.name || t("analytics.kind." + preset.kind))} · {preset.camera_name}
                  </MenuItem>)}
                </TextField>
              )}
              <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
                <TextField select fullWidth label={t("rules.ruleType")} value={form.custom ? "custom" : kind}
                  disabled={capturing} onChange={(e) => selectKind(e.target.value === "custom" ? kind : e.target.value, e.target.value === "custom")}>
                  {cameraRuleKinds.map((item) => <MenuItem key={item} value={item}>{t("rules.conditions." + item)}</MenuItem>)}
                  <MenuItem value="custom">{t("rules.custom")}</MenuItem>
                </TextField>
                <TextField fullWidth label={t("events.ruleName")} value={form.name} placeholder={conditionName}
                  inputProps={{ maxLength: 100 }} onChange={(e) => set("name", e.target.value)} />
              </Stack>
              {form.custom && <TextField select fullWidth label={t("rules.condition")} value={kind} disabled={capturing}
                onChange={(e) => selectKind(e.target.value, true)}>
                {cameraRuleKinds.map((item) => <MenuItem key={item} value={item}>{t("rules.conditions." + item)}</MenuItem>)}
              </TextField>}
              {!kind && rule?.kind === "external" && <Alert severity="info">{t("rules.chooseWorkingCondition")}</Alert>}
            </RuleSection>

            {hasImage && currentCamera && (
              <RuleSection title={t(object ? "rules.selectObject" : "rules.imageSelection")}>
                {line && <Typography color="text.secondary" variant="body2">{t("rules.tripwireHelp")}</Typography>}
                {plate && <Typography color="text.secondary" variant="body2">{t("rules.plateFormat")}</Typography>}
                {plate && !plateAvailable && <Alert severity="warning">{t("rules.plateUnavailable")}</Alert>}
                <RuleAreaPicker key={form.cameraId + "-" + kind} cameraId={form.cameraId}
                  regions={form.regions} exclusions={form.exclusions} lines={form.lines} lineMode={line}
                  objectMode={object} plateMode={plate}
                  reference={object ? { image: reference?.image, busy: capturing, ready: Boolean(keptReference), capture: captureReference } : undefined}
                  onRegion={(area, mode) => setForm((old) => {
                    if (object || plate) return { ...old, regions: [area] };
                    return mode === "include" ? { ...old, regions: [...old.regions, area] }
                      : { ...old, exclusions: [...old.exclusions, area] };
                  })}
                  onLine={(value) => setForm((old) => ({ ...old, lines: [...old.lines, value] }))}
                  onClear={() => setForm((old) => ({ ...old, regions: [], exclusions: [], lines: [] }))}
                  onUndo={(mode) => setForm((old) => line ? { ...old, lines: old.lines.slice(0, -1) } : mode === "include"
                    ? { ...old, regions: old.regions.slice(0, -1) } : { ...old, exclusions: old.exclusions.slice(0, -1) })} />
                {line && (
                  <TextField select label={t("rules.direction")} value={form.direction}
                    onChange={(e) => set("direction", e.target.value as Direction)}>
                    {(["both", "a-to-b", "b-to-a"] as const).map((direction) =>
                      <MenuItem value={direction} key={direction}>{t("rules.directions." + direction)}</MenuItem>)}
                  </TextField>
                )}
                {plate && <FormControlLabel label={t("rules.watchlistOnly")}
                  control={<Switch checked={form.watchlistOnly} onChange={(_, checked) => set("watchlistOnly", checked)} />} />}
              </RuleSection>
            )}

            {kind && (
              <RuleSection title={t("rules.response")}>
                <Stack direction={{ xs: "column", sm: "row" }} alignItems={{ sm: "center" }} spacing={2}>
                  <SeveritySelect value={form.severity} onChange={(value) => set("severity", value)} />
                  <FormControlLabel sx={{ minWidth: 120 }} label={t("rules.enabled")}
                    control={<Switch checked={form.enabled} disabled={plate && !plateAvailable && !form.enabled}
                      onChange={(_, checked) => set("enabled", checked)} />} />
                </Stack>
                <NotificationFields value={form.actions} smsAvailable={smsAvailable} onChange={(value) => set("actions", value)} />
                <StorageFolderField label={t("rules.outputFolder")} value={form.folder}
                  camera={form.cameraId} onChange={(value) => set("folder", value)}
                  helperText={t("rules.outputFolderHelp")} />
                {!offline && <Stack direction="row" flexWrap="wrap" gap={2} useFlexGap>
                  <FormControlLabel label={t("rules.saveSnapshot")}
                    control={<Switch checked={form.saveSnapshot} onChange={(_, checked) => set("saveSnapshot", checked)} />} />
                  <FormControlLabel label={t("rules.saveClip")}
                    control={<Switch checked={form.saveClip} onChange={(_, checked) => set("saveClip", checked)} />} />
                  {(motion || object || plate) && <FormControlLabel label={t("rules.saveOnlySelection")}
                    control={<Switch checked={form.saveSnapshot && form.cropSnapshot} disabled={!form.saveSnapshot}
                      onChange={(_, checked) => set("cropSnapshot", checked)} />} />}
                </Stack>}
                {!offline && form.saveClip && <TextField type="number" label={t("rules.clipSeconds")}
                  helperText={t(motion || line ? "rules.liveClipTiming" : "rules.clipTiming")}
                  value={form.clipSeconds} inputProps={{ min: 5, max: 30 }}
                  onChange={(e) => set("clipSeconds", Number(e.target.value))} />}
              </RuleSection>
            )}

            {kind && <Accordion disableGutters variant="outlined" defaultExpanded={form.custom}>
              <AccordionSummary expandIcon={<ExpandMoreIcon />}>
                <Typography variant="subtitle1">{t("rules.scheduleAndSensitivity")}</Typography>
              </AccordionSummary>
              <AccordionDetails>
                <Stack spacing={2}>
                  <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", sm: "repeat(2, minmax(0, 1fr))" }, gap: 2 }}>
                    {(motion || line) && <Typography variant="body2" color="text.secondary">{t("rules.liveAnalysisRate")}</Typography>}
                    {!motion && !line && <TextField type="number" label={t("events.sampleInterval")} value={form.interval}
                      inputProps={{ min: 5, max: 3600 }} onChange={(e) => set("interval", Number(e.target.value))} />}
                    {!line && <TextField type="number" label={t("events.cooldown")} value={form.cooldown}
                      inputProps={{ min: 5, max: 3600 }} onChange={(e) => set("cooldown", Number(e.target.value))} />}
                    {!line && !plate && <TextField type="number" label={t("rules.duration")} value={form.duration}
                      inputProps={{ min: 0, max: 3600 }} onChange={(e) => set("duration", Number(e.target.value))} />}
                    {(motion || object || line) && <TextField type="number" label={t("events.pixelThreshold")} value={form.threshold}
                      inputProps={{ min: 5, max: 100 }} onChange={(e) => set("threshold", Number(e.target.value))} />}
                    {(motion || object) && <TextField type="number" label={t("events.changedPercent")} value={form.change}
                      inputProps={{ min: 0.1, max: 100, step: 0.1 }} onChange={(e) => set("change", Number(e.target.value))} />}
                    {plate && <TextField type="number" label={t("rules.plateConfidence")} value={form.plateConfidence}
                      inputProps={{ min: 1, max: 100 }} onChange={(e) => set("plateConfidence", Number(e.target.value))} />}
                  </Box>
                  <Stack direction="row" alignItems="center" justifyContent="space-between">
                    <Typography variant="subtitle2">{t("rules.schedule")}</Typography>
                    <Button size="small" disabled={form.schedule.length >= 56} startIcon={<AddIcon />} onClick={() =>
                      set("schedule", [...form.schedule, { day: 5, start: "08:00", end: "18:00" }])}>{t("rules.addWindow")}</Button>
                  </Stack>
                  {!form.schedule.length && <Typography variant="body2" color="text.secondary">{t("rules.alwaysArmed")}</Typography>}
                  {form.schedule.map((window, index) => {
                    const setWindow = (change: Partial<typeof window>) => set("schedule", form.schedule.map((item, position) =>
                      position === index ? { ...item, ...change } : item));
                    return <Box key={index} sx={{
                      display: "grid", gridTemplateColumns: { xs: "repeat(2, minmax(0, 1fr))", sm: "minmax(130px, 1fr) 136px 136px auto" }, gap: 1,
                    }}>
                      <TextField select size="small" label={t("rules.day")} value={window.day}
                        onChange={(e) => setWindow({ day: Number(e.target.value) })}>
                        {days.map((day) => <MenuItem value={day} key={day}>{t("rules.days." + day)}</MenuItem>)}
                      </TextField>
                      <TextField type="time" size="small" label={t("rules.start")} value={window.start}
                        InputLabelProps={{ shrink: true }} inputProps={{ dir: "ltr" }}
                        onChange={(e) => setWindow({ start: e.target.value })} />
                      <TextField type="time" size="small" label={t("rules.end")} value={window.end}
                        InputLabelProps={{ shrink: true }} inputProps={{ dir: "ltr" }}
                        onChange={(e) => setWindow({ end: e.target.value })} />
                      <Button color="error" onClick={() => set("schedule", form.schedule.filter((_, position) => position !== index))}>
                        {t("common.delete")}
                      </Button>
                    </Box>;
                  })}
                </Stack>
              </AccordionDetails>
            </Accordion>}
            {error && <Alert severity="error">{error}</Alert>}
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={onClose}>{t("common.cancel")}</Button>
          <Box sx={{ flex: 1 }} />
          <Button type="submit" variant="contained" disabled={!ready || creating || updating || capturing}>{t("common.save")}</Button>
        </DialogActions>
      </Box>
    </Dialog>
  );
}
