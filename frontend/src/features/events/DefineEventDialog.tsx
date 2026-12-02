import { useState } from "react";
import {
  Alert, Box, Button, Chip, CircularProgress, Dialog, DialogActions, DialogContent, DialogTitle,
  FormControlLabel, MenuItem, Stack, Switch, TextField, Typography,
} from "@mui/material";
import RefreshIcon from "@mui/icons-material/Refresh";
import { useTranslation } from "react-i18next";

import { useCamerasQuery } from "../../api/endpoints";
import { useAnalyticsRulesQuery, useCreateAnalyticsRuleMutation, useUpdateAnalyticsRuleMutation } from "../../api/endpointsPhase2";
import type { AnalyticsRule, VmsEvent } from "../../api/types";
import { useCameraSnapshot } from "../cameras/useCameraSnapshot";

type Point = [number, number];
type Region = [number, number, number, number];

const initialRule = {
  name: "", severity: "warning" as VmsEvent["severity"], interval: 15,
  changedPercent: 5, threshold: 25, cooldown: 60, enabled: true,
};

const makeRegion = ([x, y]: Point, [nextX, nextY]: Point): Region => [
  Math.min(x, nextX), Math.min(y, nextY), Math.max(x, nextX), Math.max(y, nextY),
];

function RegionPicker({ cameraId, value, onChange }: {
  cameraId: number;
  value: Region | null;
  onChange: (region: Region | null) => void;
}) {
  const { t } = useTranslation();
  const [revision, setRevision] = useState(0);
  const [anchor, setAnchor] = useState<Point | null>(null);
  const [cursor, setCursor] = useState<Point>([0.5, 0.5]);
  const [keyboard, setKeyboard] = useState(false);
  const snapshot = useCameraSnapshot(cameraId, revision);
  const region = anchor ? makeRegion(anchor, cursor) : value;

  const select = (point: Point) => {
    setCursor(point);
    if (!anchor) {
      setAnchor(point);
      onChange(null);
      return;
    }
    const rect = makeRegion(anchor, point);
    if (rect[2] - rect[0] >= 0.01 && rect[3] - rect[1] >= 0.01) {
      onChange(rect);
      setAnchor(null);
    }
  };

  const locate = (event: React.PointerEvent): Point => {
    const rect = event.currentTarget.getBoundingClientRect();
    const clamp = (number: number) => Math.min(1, Math.max(0, number));
    return [clamp((event.clientX - rect.left) / rect.width), clamp((event.clientY - rect.top) / rect.height)];
  };

  return (
    <Box>
      <Stack direction="row" alignItems="center" spacing={1} flexWrap="wrap" useFlexGap sx={{ mb: 0.75 }}>
        <Typography variant="subtitle2" sx={{ flex: 1 }}>{t("events.motionRegion")}</Typography>
        {value && <Chip size="small" color="success" label={t("events.regionSelected")} />}
        <Button size="small" onClick={() => { setAnchor(null); onChange(null); }}>{t("events.resetRegion")}</Button>
        <Button size="small" startIcon={<RefreshIcon />} onClick={() => setRevision((value) => value + 1)}>
          {t("events.refreshImage")}
        </Button>
      </Stack>
      {snapshot ? (
        <Box
          role="group"
          aria-label={t("events.motionRegion")}
          aria-describedby="motion-region-hint"
          tabIndex={0}
          onPointerDown={(event) => {
            if (event.button !== 0) return;
            setKeyboard(false);
            select(locate(event));
          }}
          onPointerMove={(event) => { if (anchor) setCursor(locate(event)); }}
          onKeyDown={(event) => {
            const step = event.shiftKey ? 0.05 : 0.01;
            switch (event.key) {
              case "ArrowUp": setCursor(([x, y]) => [x, Math.max(0, y - step)]); break;
              case "ArrowDown": setCursor(([x, y]) => [x, Math.min(1, y + step)]); break;
              case "ArrowLeft": setCursor(([x, y]) => [Math.max(0, x - step), y]); break;
              case "ArrowRight": setCursor(([x, y]) => [Math.min(1, x + step), y]); break;
              case "Enter":
              case " ": select(cursor); break;
              default: return;
            }
            setKeyboard(true);
            event.preventDefault();
          }}
          onBlur={() => setKeyboard(false)}
          sx={{ position: "relative", maxWidth: 680, mx: "auto", cursor: "crosshair", lineHeight: 0, touchAction: "manipulation", outlineOffset: 3 }}
        >
          <img src={snapshot} alt={t("events.motionRegion")} draggable={false} style={{ width: "100%", display: "block" }} />
          {region && <Box style={{
            left: (region[0] * 100) + "%", top: (region[1] * 100) + "%",
            width: ((region[2] - region[0]) * 100) + "%", height: ((region[3] - region[1]) * 100) + "%",
          }} sx={{
            position: "absolute", pointerEvents: "none", border: "2px solid #61beff", bgcolor: "rgba(58,160,255,.24)",
          }} />}
          {keyboard && <Box style={{
            left: (cursor[0] * 100) + "%", top: (cursor[1] * 100) + "%", transform: "translate(-50%, -50%)",
          }} sx={{
            position: "absolute", pointerEvents: "none", width: 10, height: 10, border: "2px solid white",
          }} />}
        </Box>
      ) : snapshot === null ? (
        <Alert severity="warning">{t("events.snapshotUnavailable")}</Alert>
      ) : (
        <Box sx={{ textAlign: "center", p: 3 }}>
          <CircularProgress size={26} aria-label={t("events.snapshotLoading")} />
        </Box>
      )}
      <Typography id="motion-region-hint" variant="caption" color="text.secondary">
        {t("events.regionHint")}
      </Typography>
    </Box>
  );
}

export default function DefineEventDialog({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation();
  const { data: cameras = [] } = useCamerasQuery();
  const { data: rules = [] } = useAnalyticsRulesQuery();
  const [cameraId, setCameraId] = useState<number | "">("");
  const [ruleId, setRuleId] = useState<number | "">("");
  const [config, setConfig] = useState(initialRule);
  const [region, setRegion] = useState<Region | null>(null);
  const [error, setError] = useState(false);
  const [create, { isLoading: creating }] = useCreateAnalyticsRuleMutation();
  const [update, { isLoading: updating }] = useUpdateAnalyticsRuleMutation();
  const saving = creating || updating;

  const edit = (rule?: AnalyticsRule) => {
    setError(false);
    setRuleId(rule?.id ?? "");
    setConfig(rule ? {
      name: String(rule.config.name ?? ""),
      severity: (rule.config.severity as VmsEvent["severity"]) ?? "warning",
      interval: rule.interval_seconds,
      changedPercent: Number(rule.config.min_changed_percent ?? 5),
      threshold: Number(rule.config.pixel_threshold ?? 25),
      cooldown: Number(rule.config.cooldown_seconds ?? 60),
      enabled: rule.enabled,
    } : initialRule);
    setRegion(Array.isArray(rule?.config.region) && rule.config.region.length === 4 ? rule.config.region as Region : null);
  };
  const set = <K extends keyof typeof initialRule>(key: K, value: (typeof initialRule)[K]) =>
    setConfig((previous) => ({ ...previous, [key]: value }));

  const save = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!cameraId || !region || !config.name.trim() || saving) return;
    setError(false);
    const body: Partial<AnalyticsRule> = {
      enabled: config.enabled,
      interval_seconds: config.interval,
      config: {
        name: config.name.trim(), region, severity: config.severity, pixel_threshold: config.threshold,
        min_changed_percent: config.changedPercent, cooldown_seconds: config.cooldown,
      },
    };
    try {
      if (ruleId) await update({ id: ruleId, body }).unwrap();
      else await create({ ...body, camera: cameraId, kind: "motion" }).unwrap();
      onClose();
    } catch {
      setError(true);
    }
  };

  const choices = rules.filter((rule) => rule.kind === "motion" && rule.camera === cameraId);
  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="md">
      <DialogTitle>{t("events.define")}</DialogTitle>
      <Box component="form" onSubmit={save} sx={{ minHeight: 0, display: "flex", flexDirection: "column", overflow: "hidden" }}>
        <DialogContent dividers>
          <Stack spacing={2} sx={{ pt: 0.5 }}>
            <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
              <TextField select required label={t("events.camera")} value={cameraId} fullWidth
                onChange={(event) => { setCameraId(Number(event.target.value)); edit(); }}>
                {cameras.filter((camera) => camera.enabled).map((camera) =>
                  <MenuItem key={camera.id} value={camera.id}>{camera.name}</MenuItem>
                )}
              </TextField>
              <TextField select label={t("events.motionRule")} value={ruleId} fullWidth disabled={!cameraId}
                InputLabelProps={{ shrink: true }}
                SelectProps={{ displayEmpty: true }}
                onChange={(event) => edit(choices.find((rule) => rule.id === Number(event.target.value)))}>
                <MenuItem value="">{t("events.newRule")}</MenuItem>
                {choices.map((rule) => <MenuItem key={rule.id} value={rule.id}>
                  {String(rule.config.name || t("events.unnamedRule", { id: rule.id }))}
                </MenuItem>)}
              </TextField>
            </Stack>
            {cameraId && <RegionPicker key={cameraId + ":" + ruleId} cameraId={cameraId} value={region} onChange={setRegion} />}
            <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
              <TextField label={t("events.ruleName")} required value={config.name} fullWidth inputProps={{ maxLength: 100 }}
                onChange={(event) => set("name", event.target.value)} />
              <TextField select label={t("events.severity")} value={config.severity} fullWidth
                onChange={(event) => set("severity", event.target.value as VmsEvent["severity"])}>
                {(["info", "warning", "critical"] as const).map((severity) => <MenuItem value={severity} key={severity}>
                  {t("severity." + severity)}
                </MenuItem>)}
              </TextField>
            </Stack>
            <Box sx={{ display: "grid", gridTemplateColumns: { xs: "repeat(2, 1fr)", sm: "repeat(4, 1fr)" }, gap: 1.5 }}>
              <TextField size="small" label={t("events.changedPercent")} type="number" value={config.changedPercent}
                onChange={(event) => set("changedPercent", Number(event.target.value))} inputProps={{ min: 0.1, max: 100, step: 0.1 }} />
              <TextField size="small" label={t("events.pixelThreshold")} type="number" value={config.threshold}
                onChange={(event) => set("threshold", Number(event.target.value))} inputProps={{ min: 5, max: 100 }} />
              <TextField size="small" label={t("events.sampleInterval")} type="number" value={config.interval}
                onChange={(event) => set("interval", Number(event.target.value))} inputProps={{ min: 5, max: 3600 }} />
              <TextField size="small" label={t("events.cooldown")} type="number" value={config.cooldown}
                onChange={(event) => set("cooldown", Number(event.target.value))} inputProps={{ min: 5, max: 3600 }} />
            </Box>
            <FormControlLabel control={<Switch checked={config.enabled} onChange={(event) => set("enabled", event.target.checked)} />} label={t("cameras.enabled")} />
            {error && <Alert severity="error">{t("events.ruleError")}</Alert>}
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={onClose}>{t("common.cancel")}</Button>
          <Box sx={{ flex: 1 }} />
          <Button type="submit" variant="contained" disabled={saving || !cameraId || !region || !config.name.trim()}>
            {t("common.save")}
          </Button>
        </DialogActions>
      </Box>
    </Dialog>
  );
}
