import { useState } from "react";
import {
  Alert, Box, Button, Card, CardContent, Chip, CircularProgress, FormControlLabel, Stack, Switch, Tab, Tabs, Typography,
} from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import EditIcon from "@mui/icons-material/Edit";
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router-dom";

import { useCamerasQuery } from "../../api/endpoints";
import {
  useAnalyticsRulesQuery, useDeleteAnalyticsRuleMutation, useUpdateAnalyticsRuleMutation,
} from "../../api/endpointsPhase2";
import type { AnalyticsRule } from "../../api/types";
import { useAppSelector } from "../../app/hooks";
import { hasPerm } from "../auth/authSlice";
import EventRules from "../automation/AutomationPage";
import SeverityChip from "../events/SeverityChip";
import CameraRuleEditor from "./CameraRuleEditor";
import { isCameraRuleKind } from "./ruleEditorModel";
import { ruleTemplates } from "./ruleCatalog";

export default function RulesPage() {
  const { t, i18n } = useTranslation();
  const user = useAppSelector((state) => state.auth.user);
  const canManage = hasPerm(user, "analytics.manage");
  const canView = canManage || hasPerm(user, "analytics.view");
  const canAutomate = hasPerm(user, "automation.manage");
  const [params, setParams] = useSearchParams();
  const mode = canAutomate && (!canView || params.get("source") === "event") ? "event" : "camera";
  const { data: cameras = [] } = useCamerasQuery(undefined, { skip: !canView && !canAutomate });
  const { data: rules = [], isLoading, isError } = useAnalyticsRulesQuery(undefined, { skip: !canView });
  const [editor, setEditor] = useState<null | { rule?: AnalyticsRule }>(null);
  const [eventEditorOpen, setEventEditorOpen] = useState(false);
  const [changeEnabled] = useUpdateAnalyticsRuleMutation();
  const [remove, removeState] = useDeleteAnalyticsRuleMutation();
  const [statusError, setStatusError] = useState(false);

  if (!canView && !canAutomate) return <Alert severity="error">{t("rules.accessDenied")}</Alert>;
  return (
    <Box>
      <Stack direction="row" alignItems="center" justifyContent="space-between" spacing={2} mb={2.5}>
        <Typography variant="h4">{t("rules.title")}</Typography>
        {(mode === "event" ? canAutomate : canManage) && (
          <Button variant="contained" startIcon={<AddIcon />}
            onClick={() => mode === "event" ? setEventEditorOpen(true) : setEditor({})}>
            {t("rules.add")}
          </Button>
        )}
      </Stack>
      {canView && canAutomate && (
        <Tabs value={mode} onChange={(_, next: string) => setParams(next === "event" ? { source: next } : {}, { replace: true })}
          aria-label={t("rules.title")} sx={{ mb: 2.5, borderBottom: 1, borderColor: "divider" }}>
          <Tab value="camera" label={t("rules.cameraRules")} />
          <Tab value="event" label={t("rules.eventRules")} />
        </Tabs>
      )}
      {mode === "event" ? (
        <EventRules cameras={cameras} addOpen={eventEditorOpen} onCloseAdd={() => setEventEditorOpen(false)} />
      ) : (
        <Stack spacing={1.5}>
          {(isError || statusError || removeState.isError) && <Alert severity="error">{t("events.ruleError")}</Alert>}
          {isLoading && <CircularProgress size={28} aria-label={t("rules.title")} />}
          {!isLoading && !isError && !rules.length && <Card variant="outlined"><CardContent>
            <Typography color="text.secondary">{t("rules.empty")}</Typography>
          </CardContent></Card>}
          {rules.map((rule) => {
            const kind = t("rules.conditions." + rule.kind, { defaultValue: t("analytics.kind." + rule.kind) });
            const oldTemplate = ruleTemplates.find((item) => item.id === rule.config.template);
            const label = rule.kind === "external" && oldTemplate ? (i18n.dir() === "rtl" ? oldTemplate.label : oldTemplate.labelEn) : kind;
            const folder = typeof rule.config.output_folder === "string" ? rule.config.output_folder : "";
            const severity = rule.config.severity;
            return <Card variant="outlined" key={rule.id}><CardContent>
              <Stack direction={{ xs: "column", sm: "row" }} alignItems={{ sm: "center" }} justifyContent="space-between" spacing={1}>
                <Stack spacing={0.75}>
                  <Typography variant="h6">{String(rule.config.name || label)}</Typography>
                  <Stack direction="row" useFlexGap flexWrap="wrap" gap={1}>
                    <Chip size="small" label={rule.camera_name || rule.camera} />
                    <Chip size="small" variant="outlined" label={label} />
                    {rule.enabled && (rule.kind === "motion" || rule.kind === "tripwire") &&
                      <Chip size="small" color="success" variant="outlined" label={t("rules.liveAnalysis")} />}
                    {rule.kind === "external" && <Chip size="small" color="warning" label={t("rules.needsCondition")} />}
                    {(severity === "info" || severity === "warning" || severity === "critical") && <SeverityChip severity={severity} />}
                  </Stack>
                  {folder && <Typography variant="body2" color="text.secondary">
                    {t("rules.outputFolder")} · <Box component="bdi">{folder}</Box>
                  </Typography>}
                </Stack>
                {canManage && <Stack direction="row" spacing={1} alignItems="center" useFlexGap flexWrap="wrap">
                  {rule.kind !== "external" && <FormControlLabel label={t("rules.enabled")}
                    control={<Switch checked={rule.enabled} onChange={async (_, checked) => {
                      setStatusError(false);
                      try {
                        await changeEnabled({ id: rule.id, body: { enabled: checked } }).unwrap();
                      } catch (reason) {
                        setStatusError(true);
                      }
                    }} />} />}
                  {(isCameraRuleKind(rule.kind) || rule.kind === "external") && <Button startIcon={<EditIcon />}
                    onClick={() => setEditor({ rule })}>{t("common.edit")}</Button>}
                  <Button color="error" disabled={removeState.isLoading} onClick={() => {
                    if (window.confirm(t("rules.confirmDelete"))) remove(rule.id);
                  }}>{t("common.delete")}</Button>
                </Stack>}
              </Stack>
            </CardContent></Card>;
          })}
        </Stack>
      )}
      {editor && <CameraRuleEditor cameras={cameras} rules={rules} rule={editor.rule} onClose={() => setEditor(null)} />}
    </Box>
  );
}
