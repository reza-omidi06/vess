import { useState } from "react";
import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  IconButton,
  MenuItem,
  Stack,
  Switch,
  TextField,
  Typography,
} from "@mui/material";
import DeleteIcon from "@mui/icons-material/Delete";
import EditIcon from "@mui/icons-material/Edit";
import BoltIcon from "@mui/icons-material/Bolt";
import { useTranslation } from "react-i18next";

import {
  useAutomationRulesQuery,
  useCreateAutomationRuleMutation,
  useDeleteAutomationRuleMutation,
  useUpdateAutomationRuleMutation,
} from "../../api/endpointsOps";
import { useDoorsQuery } from "../../api/endpointsPhase2";
import type { AutomationRule, Camera } from "../../api/types";
import { formatDateTime, toFa } from "../../utils/format";
import { readableError, RuleSection, SeveritySelect } from "../rules/RuleResponse";

const EVENT_TYPES = ["", "motion", "tripwire", "fire", "smoke", "alpr", "object", "object_change", "offline", "tamper", "manual"];
const ACTIONS = ["send_sms", "voice_call", "webhook", "unlock_door", "lock_door", "set_threat"] as const;

type EventRuleForm = Pick<AutomationRule, "name" | "event_type" | "min_severity" | "action" | "camera" | "params">;
const initialForm: EventRuleForm = { name: "", event_type: "", min_severity: "info", camera: null, action: "webhook", params: {} };

export default function EventRules({ cameras, addOpen, onCloseAdd }: { cameras: Camera[]; addOpen: boolean; onCloseAdd: () => void }) {
  const { t } = useTranslation();
  const { data: rules, isError, isLoading } = useAutomationRulesQuery();
  const { data: doors } = useDoorsQuery();
  const [createRule] = useCreateAutomationRuleMutation();
  const [updateRule] = useUpdateAutomationRuleMutation();
  const [deleteRule] = useDeleteAutomationRuleMutation();

  const [editing, setEditing] = useState<number>();
  const [error, setError] = useState("");
  const [form, setForm] = useState(initialForm);
  const set = <K extends keyof EventRuleForm>(key: K, value: EventRuleForm[K]) =>
    setForm((old) => ({ ...old, [key]: value }));
  const setParam = (key: string, value: string | number) =>
    setForm((old) => ({ ...old, params: { ...old.params, [key]: value } }));
  const close = () => {
    setEditing(undefined);
    setError("");
    setForm(initialForm);
    onCloseAdd();
  };

  const save = async () => {
    setError("");
    const body = { ...form, name: form.name.trim() };
    try {
      if (editing) await updateRule({ id: editing, body }).unwrap();
      else await createRule(body).unwrap();
      close();
    } catch (reason) {
      setError(readableError(reason) || t("events.ruleError"));
    }
  };

  const triggerSummary = (r: AutomationRule) =>
    `${r.event_type ? t(`eventTypes.${r.event_type}`) : t("automation.anyEvent")} · ${t(
      `severity.${r.min_severity}`
    )}+${r.camera_name ? ` · ${r.camera_name}` : ""}`;

  const actionSummary = (r: AutomationRule) => {
    if (r.action === "webhook") return `${t("automation.actions.webhook")}: ${r.params?.url || ""}`;
    if (r.action === "set_threat")
      return `${t("automation.actions.set_threat")}: ${t(`threat.${r.params?.level || "green"}`)}`;
    if (r.action === "send_sms" || r.action === "voice_call")
      return `${t(`automation.actions.${r.action}`)}: ${r.params?.phone || ""}`;
    const door = (doors || []).find((d) => d.id === r.params?.door);
    return `${t(`automation.actions.${r.action}`)}: ${door?.name || r.params?.door || ""}`;
  };

  const sms = form.action === "send_sms" || form.action === "voice_call";
  const doorAction = form.action === "unlock_door" || form.action === "lock_door";
  const ready = Boolean(form.name.trim()
    && (!sms || String(form.params.phone ?? "").trim())
    && (!doorAction || form.params.door)
    && (form.action !== "webhook" || String(form.params.url ?? "").trim()));

  return (
    <Box>
      {(isError || (error && !addOpen && !editing)) && <Alert severity="error" sx={{ mb: 2 }}>{error || t("events.ruleError")}</Alert>}
      <Stack spacing={1.5}>
        {(rules || []).map((r) => (
            <Card key={r.id}>
              <CardContent>
                <Stack direction="row" alignItems="center" spacing={1}>
                  <BoltIcon color={r.enabled ? "warning" : "disabled"} />
                  <Typography variant="h6" sx={{ flexGrow: 1 }}>
                    {r.name}
                  </Typography>
                  <Switch
                    checked={r.enabled}
                    onChange={(e) => updateRule({ id: r.id, body: { enabled: e.target.checked } })}
                  />
                  <IconButton size="small" aria-label={t("common.edit")} onClick={() => {
                    const { name, event_type, min_severity, camera, action, params } = r;
                    setForm({ name, event_type, min_severity, camera, action, params });
                    setError("");
                    setEditing(r.id);
                  }}>
                    <EditIcon fontSize="small" />
                  </IconButton>
                  <IconButton size="small" color="error" aria-label={t("common.delete")} onClick={() => deleteRule(r.id)}>
                    <DeleteIcon fontSize="small" />
                  </IconButton>
                </Stack>
                <Stack spacing={0.5} sx={{ mt: 1 }}>
                  <Chip size="small" variant="outlined" label={`${t("automation.trigger")}: ${triggerSummary(r)}`} />
                  <Chip size="small" variant="outlined" color="info" label={actionSummary(r)} />
                  <Typography variant="caption" color="text.secondary">
                    {t("automation.runs")}: {toFa(r.run_count)}
                    {r.last_run ? ` — ${formatDateTime(r.last_run)}` : ""}
                  </Typography>
                </Stack>
              </CardContent>
            </Card>
        ))}
        {!isLoading && !isError && !rules?.length && <Card variant="outlined"><CardContent>
            <Typography color="text.secondary">{t("automation.empty")}</Typography>
        </CardContent></Card>}
      </Stack>

      <Dialog open={addOpen || Boolean(editing)} onClose={close} fullWidth maxWidth="md">
        <DialogTitle>{t(editing ? "rules.edit" : "rules.add")}</DialogTitle>
        <DialogContent dividers sx={{ bgcolor: "background.default" }}>
          <Stack spacing={2}>
           <RuleSection title={t("rules.sourceAndCondition")}>
            <TextField label={t("automation.ruleName")} value={form.name} onChange={(e) => set("name", e.target.value)} />
            <TextField select label={t("events.type")} value={form.event_type} onChange={(e) => set("event_type", e.target.value)}>
              {EVENT_TYPES.map((et) => (
                <MenuItem key={et || "any"} value={et}>
                  {et ? t(`eventTypes.${et}`) : t("automation.anyEvent")}
                </MenuItem>
              ))}
            </TextField>
            <TextField select label={t("playback.camera")} value={form.camera ?? ""} onChange={(e) =>
              set("camera", e.target.value === "" ? null : Number(e.target.value))}>
              <MenuItem value="">{t("automation.anyCamera")}</MenuItem>
              {(cameras || []).map((c) => (
                <MenuItem key={c.id} value={c.id}>
                  {c.name}
                </MenuItem>
              ))}
            </TextField>
           </RuleSection>
           <RuleSection title={t("rules.response")}>
            <SeveritySelect minimum value={form.min_severity} onChange={(value) => set("min_severity", value)} />
            <TextField select label={t("automation.action")} value={form.action} onChange={(e) => {
              const action = e.target.value as AutomationRule["action"];
              setForm((old) => ({ ...old, action, params: action === "set_threat" ? { level: "yellow" } : {} }));
            }}>
              {ACTIONS.map((a) => (
                <MenuItem key={a} value={a}>
                  {t(`automation.actions.${a}`)}
                </MenuItem>
              ))}
            </TextField>
            {form.action === "webhook" && (
              <TextField label="URL" dir="ltr" placeholder="https://example.com/hook" value={form.params.url || ""} onChange={(e) => setParam("url", e.target.value)} />
            )}
            {sms && (
              <>
                <TextField
                  label={t("automation.phone")}
                  dir="ltr"
                  placeholder="+98912XXXXXXX"
                  value={form.params.phone || ""}
                  onChange={(e) => setParam("phone", e.target.value)}
                />
                <TextField
                  label={t("automation.message")}
                  multiline
                  rows={2}
                  placeholder={t("automation.messageHint")}
                  value={form.params.message || ""}
                  onChange={(e) => setParam("message", e.target.value)}
                />
              </>
            )}
            {doorAction && (
              <TextField select label={t("access.door")} value={form.params.door || ""} onChange={(e) => setParam("door", Number(e.target.value))}>
                {(doors || []).map((d) => (
                  <MenuItem key={d.id} value={d.id}>
                    {d.name}
                  </MenuItem>
                ))}
              </TextField>
            )}
            {form.action === "set_threat" && (
              <TextField select label={t("threat.title")} value={form.params.level || "yellow"} onChange={(e) => setParam("level", e.target.value)}>
                {["green", "yellow", "red"].map((l) => (
                  <MenuItem key={l} value={l}>
                    {t(`threat.${l}`)}
                  </MenuItem>
                ))}
              </TextField>
            )}
           </RuleSection>
           {error && <Alert severity="error">{error}</Alert>}
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={close}>{t("common.cancel")}</Button>
          <Box sx={{ flex: 1 }} />
          <Button variant="contained" onClick={save} disabled={!ready}>
            {t("common.save")}
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}
