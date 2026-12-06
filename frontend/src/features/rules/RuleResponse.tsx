import type { ReactNode } from "react";
import { Alert, FormControlLabel, MenuItem, Paper, Stack, Switch, TextField, Typography } from "@mui/material";
import { useTranslation } from "react-i18next";
import type { VmsEvent } from "../../api/types";

export type RuleSeverity = VmsEvent["severity"];
export type RuleNotifications = { in_app: boolean; sms: boolean; phone: string; message: string };

export function RuleSection({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Paper variant="outlined" component="section" aria-label={title} sx={{ p: { xs: 1.75, sm: 2.5 } }}>
      <Stack spacing={2}>
        <Typography variant="h6" component="h3">{title}</Typography>
        {children}
      </Stack>
    </Paper>
  );
}

export function SeveritySelect({ value, onChange, minimum = false }: {
  value: RuleSeverity; onChange: (value: RuleSeverity) => void; minimum?: boolean;
}) {
  const { t } = useTranslation();
  return (
    <TextField select fullWidth label={t(minimum ? "rules.minimumSeverity" : "events.severity")}
      value={value} onChange={(event) => onChange(event.target.value as RuleSeverity)}>
      {(["info", "warning", "critical"] as const).map((severity) =>
        <MenuItem key={severity} value={severity}>{t("severity." + severity)}</MenuItem>)}
    </TextField>
  );
}

export function NotificationFields({ value, smsAvailable, onChange }: {
  value: RuleNotifications; smsAvailable: boolean; onChange: (value: RuleNotifications) => void;
}) {
  const { t } = useTranslation();
  return (
    <>
      <Stack direction="row" flexWrap="wrap" useFlexGap gap={2}>
        <FormControlLabel label={t("rules.inApp")}
          control={<Switch checked={value.in_app} onChange={(_, checked) => onChange({ ...value, in_app: checked })} />} />
        <FormControlLabel label={t("automation.actions.send_sms")}
          control={<Switch checked={value.sms} onChange={(_, checked) => onChange({ ...value, sms: checked })} />} />
      </Stack>
      {value.sms && (
        <>
          {!smsAvailable && <Alert severity="warning">{t("rules.smsUnavailable")}</Alert>}
          <TextField label={t("automation.phone")} value={value.phone} type="tel" placeholder="+989121234567"
            inputProps={{ dir: "ltr", maxLength: 24 }} onChange={(e) => onChange({ ...value, phone: e.target.value })} />
          <TextField label={t("automation.message")} value={value.message} multiline minRows={2}
            helperText={t("automation.messageHint")} inputProps={{ maxLength: 500 }}
            onChange={(e) => onChange({ ...value, message: e.target.value })} />
        </>
      )}
    </>
  );
}

export function readableError(error: unknown): string {
  if (typeof error === "string") return error;
  if (!error || typeof error !== "object") return "";
  if ("data" in error) return readableError(error.data);
  if (Array.isArray(error)) return error.map(readableError).filter(Boolean).join(" ");
  return Object.values(error).map(readableError).find(Boolean) ?? "";
}
