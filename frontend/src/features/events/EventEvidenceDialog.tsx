import { useEffect, useState } from "react";
import DownloadIcon from "@mui/icons-material/Download";
import {
  Alert, Box, Button, CircularProgress, Dialog, DialogActions, DialogContent, DialogTitle, Stack, Typography,
} from "@mui/material";
import { useTranslation } from "react-i18next";
import type { VmsEvent } from "../../api/types";
import { useAppSelector } from "../../app/hooks";
import { formatDateTime } from "../../utils/format";

function EvidenceAsset({ id, type }: { id: number; type: "photo" | "clip" }) {
  const { t } = useTranslation();
  const token = useAppSelector((state) => state.auth.access);
  const [asset, setAsset] = useState<string>();
  const [failed, setFailed] = useState(false);
  const isPhoto = type === "photo";
  const label = t(isPhoto ? "events.photo" : "events.clip");

  useEffect(() => {
    const controller = new AbortController();
    let objectUrl: string | undefined;
    setAsset(undefined);
    setFailed(false);
    async function load() {
      try {
        const result = await fetch(`/api/events/${id}/${type}/`, {
          headers: token ? { Authorization: `Bearer ${token}` } : {},
          signal: controller.signal,
        });
        if (!result.ok) throw new Error("Evidence unavailable");
        const blob = await result.blob();
        if (controller.signal.aborted) return;
        objectUrl = URL.createObjectURL(blob);
        setAsset(objectUrl);
      } catch {
        if (!controller.signal.aborted) setFailed(true);
      }
    }
    void load();
    return () => {
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [id, token, type]);

  return (
    <Stack component="section" spacing={1} sx={{ minWidth: 0, flex: 1 }}>
      <Stack direction="row" alignItems="center" justifyContent="space-between" spacing={1}>
        <Typography variant="subtitle1">{label}</Typography>
        {asset && <Button component="a" href={asset} download={`event_${id}.${isPhoto ? "jpg" : "mp4"}`}
          size="small" startIcon={<DownloadIcon />}>{t(isPhoto ? "events.downloadPhoto" : "events.downloadClip")}</Button>}
      </Stack>
      {failed ? <Alert severity="error">{t("events.evidenceUnavailable")}</Alert>
        : !asset ? <CircularProgress size={25} aria-label={label} />
        : isPhoto ? <Box component="img" src={asset} alt={label}
          sx={{ width: "100%", maxHeight: "72vh", objectFit: "contain", borderRadius: 1, bgcolor: "common.black" }} />
        : <Box component="video" src={asset} controls playsInline preload="metadata" aria-label={label}
          sx={{ width: "100%", maxHeight: "72vh", borderRadius: 1, bgcolor: "common.black" }} />}
    </Stack>
  );
}

export default function EventEvidenceDialog({ event, close }: { event: VmsEvent; close: () => void }) {
  const { t } = useTranslation();
  const title = String(event.details.rule_name || t(`eventTypes.${event.type}`));
  return (
    <Dialog open onClose={close} fullWidth maxWidth="lg">
      <DialogTitle>{title}</DialogTitle>
      <DialogContent dividers>
        <Stack spacing={2}>
          <Typography variant="body2" color="text.secondary">
            <bdi>{event.camera_name}</bdi> · {formatDateTime(String(event.details.detected_at || event.ts))}
          </Typography>
          <Stack direction={{ xs: "column", lg: "row" }} spacing={2} alignItems="flex-start">
            {event.snapshot && <EvidenceAsset id={event.id} type="photo" />}
            {event.clip_status === "ready" && <EvidenceAsset id={event.id} type="clip" />}
          </Stack>
          {event.clip_status === "pending" && <Alert severity="info">{t("events.clipStatus.pending")}</Alert>}
          {event.clip_status === "failed" && <Alert severity="warning">{t("events.clipStatus.failed")}</Alert>}
        </Stack>
      </DialogContent>
      <DialogActions><Button onClick={close}>{t("common.close")}</Button></DialogActions>
    </Dialog>
  );
}
