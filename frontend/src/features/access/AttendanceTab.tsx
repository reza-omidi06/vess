import { useState } from "react";
import {
  Accordion, AccordionDetails, AccordionSummary, Alert, Box, Button, Card, CardContent, Checkbox, Chip,
  Dialog, DialogActions, DialogContent, DialogTitle,
  FormControlLabel, MenuItem, Stack, Switch, TextField, Typography,
} from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import ExpandMoreIcon from "@mui/icons-material/ExpandMore";
import UploadFileIcon from "@mui/icons-material/UploadFile";
import { DataGrid, type GridColDef } from "@mui/x-data-grid";
import { useTranslation } from "react-i18next";

import {
  attendanceIngestUrl,
  type AttendanceDevice, type AttendanceLog, type Direction, type ImportResult,
  useAttendanceDevicesQuery, useAttendanceReportQuery, useImportAttendanceMutation, useSaveAttendanceDeviceMutation,
  useImportAttendanceApiMutation, useSaveAttendanceApiMutation, useTestAttendanceApiMutation,
} from "../../api/endpointsAttendance";
import { useAppSelector } from "../../app/hooks";
import JalaliDatePicker from "../../components/JalaliDatePicker";
import { hasPerm } from "../auth/authSlice";

const directions = ["in", "out", "both"] as const;
const pageSize = 25;
const reportTimeZone = "Asia/Tehran";

function apiError(err: unknown): string {
  if (typeof err === "string") return err;
  if (!err || typeof err !== "object") return "";
  return Object.values(err).map(apiError).find(Boolean) || "";
}

export default function AttendanceTab() {
  const { t, i18n } = useTranslation();
  const user = useAppSelector((state) => state.auth.user);
  const canManage = hasPerm(user, "access.manage");
  const [dates, setDates] = useState({ from: "", to: "" });
  const [device, setDevice] = useState("");
  const [direction, setDirection] = useState<Direction | "">("");
  const [page, setPage] = useState(0);
  const [editor, setEditor] = useState<AttendanceDevice | "new" | null>(null);
  const [apiDevice, setApiDevice] = useState<AttendanceDevice | null>(null);
  const [importOpen, setImportOpen] = useState(false);
  const [notice, setNotice] = useState<ImportResult | null>(null);
  const invalidRange = Boolean(dates.from && dates.to && dates.from > dates.to);
  const { data: devices = [], isError: devicesError } = useAttendanceDevicesQuery();
  const { data: lastReport, currentData: report, isFetching, isError, error } = useAttendanceReportQuery({
    page: page + 1, device: device || undefined, direction: direction || undefined,
    date_from: dates.from || undefined, date_to: dates.to || undefined,
  }, { skip: invalidRange });
  const activeDevices = devices.filter((item) => item.enabled);
  const dateTime = new Intl.DateTimeFormat(i18n.resolvedLanguage || "fa-IR", {
    timeZone: reportTimeZone, dateStyle: "short", timeStyle: "medium",
  });
  const number = new Intl.NumberFormat(i18n.resolvedLanguage || "fa-IR");
  const columns: GridColDef<AttendanceLog>[] = [
    { field: "occurred_at", headerName: t("attendance.timestamp"), minWidth: 175,
      valueFormatter: (value: string) => dateTime.format(new Date(value)) },
    { field: "direction", headerName: t("attendance.direction"), width: 100, renderCell: ({ row }) =>
      <Chip size="small" color={row.direction === "in" ? "success" : "info"}
        label={t(`attendance.directions.${row.direction}`)} /> },
    { field: "person_code", headerName: t("access.employeeId"), minWidth: 100, flex: 1 },
    { field: "person_name", headerName: t("attendance.person"), minWidth: 140, flex: 1,
      valueFormatter: (value: string) => value || "—" },
    { field: "device_name", headerName: t("attendance.device"), minWidth: 135, flex: 1 },
    { field: "device_ip", headerName: t("attendance.ip"), minWidth: 138, flex: 1,
      renderCell: ({ row }) => <Box component="span" dir="ltr">{row.device_ip}</Box> },
  ];

  return (
    <Stack spacing={2}>
      <Stack direction={{ xs: "column", sm: "row" }} useFlexGap flexWrap="wrap" spacing={1.5}>
        <JalaliDatePicker label={t("reports.from")} value={dates.from} onChange={(from) => {
          setDates({ ...dates, from }); setPage(0);
        }} />
        <JalaliDatePicker label={t("reports.to")} value={dates.to} onChange={(to) => {
          setDates({ ...dates, to }); setPage(0);
        }} />
        <TextField select size="small" sx={{ minWidth: 165 }} label={t("attendance.device")} value={device}
          onChange={(event) => { setDevice(event.target.value); setPage(0); }}>
          <MenuItem value="">{t("attendance.allDevices")}</MenuItem>
          {devices.map((item) => <MenuItem key={item.id} value={String(item.id)}>{item.name}</MenuItem>)}
        </TextField>
        <TextField select size="small" sx={{ minWidth: 130 }} label={t("attendance.direction")} value={direction}
          onChange={(event) => { setDirection(event.target.value as Direction | ""); setPage(0); }}>
          <MenuItem value="">{t("attendance.allDirections")}</MenuItem>
          {directions.slice(0, 2).map((value) =>
            <MenuItem key={value} value={value}>{t(`attendance.directions.${value}`)}</MenuItem>)}
        </TextField>
      </Stack>
      <Typography variant="body2" color="text.secondary">{t("attendance.dateHint")}</Typography>
      {invalidRange && <Alert severity="error">{t("attendance.dateInvalid")}</Alert>}
      {isError && !invalidRange && <Alert severity="error">
        {(error && "data" in error && apiError(error.data)) || t("attendance.loadError")}
      </Alert>}
      <Box sx={{ display: "grid", gap: 1.5, gridTemplateColumns: { xs: "repeat(2, 1fr)", md: "repeat(4, 1fr)" } }}>
        {(["people_in", "people_out", "entries", "exits"] as const).map((metric) => (
          <Card key={metric} variant="outlined">
            <CardContent>
              <Typography variant="body2" color="text.secondary">{t(`attendance.${metric}`)}</Typography>
              <Typography variant="h5" color={metric === "entries" || metric === "people_in" ? "success.main" : "info.main"}>
                {report && !invalidRange ? number.format(report.totals[metric]) : "—"}
              </Typography>
            </CardContent>
          </Card>
        ))}
      </Box>
      <Card variant="outlined" sx={{ minWidth: 0 }}>
        <DataGrid autoHeight rows={invalidRange ? [] : report?.results || []} columns={columns}
          loading={isFetching && !invalidRange} rowCount={invalidRange ? 0 : (report ?? lastReport)?.count ?? 0}
          pageSizeOptions={[pageSize]} paginationMode="server" paginationModel={{ page, pageSize }}
          onPaginationModelChange={({ page: next }) => setPage(next)} disableColumnSorting disableRowSelectionOnClick
          sx={{ border: 0 }} />
      </Card>

      <Card variant="outlined">
        <CardContent>
          <Stack direction={{ xs: "column", sm: "row" }} spacing={1.5} justifyContent="space-between" alignItems="flex-start" mb={2}>
            <Typography variant="h6">{t("attendance.devices")}</Typography>
            {canManage && (
              <Stack direction="row" useFlexGap flexWrap="wrap" spacing={1}>
                <Button variant="outlined" startIcon={<UploadFileIcon />} disabled={!activeDevices.length}
                  onClick={() => setImportOpen(true)}>{t("attendance.import")}</Button>
                <Button variant="contained" startIcon={<AddIcon />} onClick={() => setEditor("new")}>
                  {t("attendance.addDevice")}
                </Button>
              </Stack>
            )}
          </Stack>
          {devicesError && <Alert severity="error">{t("attendance.loadError")}</Alert>}
          {notice && <Alert severity="success" onClose={() => setNotice(null)} sx={{ mb: 1.5 }}>
            {t("attendance.imported", { imported: number.format(notice.imported), duplicates: number.format(notice.duplicates) })}
          </Alert>}
          {!devicesError && !devices.length && <Typography variant="body2" color="text.secondary">
            {t("attendance.noDevices")}
          </Typography>}
          <Stack divider={<Box sx={{ borderBottom: 1, borderColor: "divider" }} />}>
            {devices.map((item) => (
              <Stack key={item.id} direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap sx={{ py: 1 }}>
                <Typography sx={{ minWidth: 135, flex: 1 }}>{item.name}</Typography>
                <Typography component="code" dir="ltr" color="text.secondary">{item.ip_address}</Typography>
                <Chip size="small" variant="outlined" label={t(`attendance.directions.${item.direction}`)} />
                {!item.enabled && <Chip size="small" label={t("attendance.disabled")} />}
                {canManage && (
                  <Stack direction="row" spacing={0.5}>
                    <Button size="small" onClick={() => setApiDevice(item)}>{t("attendance.api.title")}</Button>
                    <Button size="small" onClick={() => setEditor(item)}>{t("common.edit")}</Button>
                  </Stack>
                )}
              </Stack>
            ))}
          </Stack>
        </CardContent>
      </Card>
      {editor && <DeviceEditor device={editor === "new" ? undefined : editor} close={() => setEditor(null)} />}
      {apiDevice && <AttendanceApiDialog device={apiDevice} close={() => setApiDevice(null)} onImport={(result) => {
        setPage(0); setNotice(result); setApiDevice(null);
      }} />}
      {importOpen && <ImportDialog devices={activeDevices} close={() => setImportOpen(false)} onSuccess={(result) => {
        setPage(0); setNotice(result); setImportOpen(false);
      }} />}
    </Stack>
  );
}

function DeviceEditor({ device, close }: { device?: AttendanceDevice; close: () => void }) {
  const { t } = useTranslation();
  const [form, setForm] = useState({
    name: device?.name ?? "", ip_address: device?.ip_address ?? "",
    direction: device?.direction ?? "both", enabled: device?.enabled ?? true,
  });
  const [save, { isLoading, error }] = useSaveAttendanceDeviceMutation();
  const name = form.name.trim();
  const ip = form.ip_address.trim();
  return (
    <Dialog open onClose={isLoading ? undefined : close} fullWidth maxWidth="sm">
      <DialogTitle>{t(device ? "attendance.editDevice" : "attendance.addDevice")}</DialogTitle>
      <DialogContent dividers>
        <Stack spacing={2} sx={{ pt: 1 }}>
          <TextField autoFocus label={t("attendance.deviceName")} value={form.name}
            inputProps={{ maxLength: 120 }} onChange={(event) => setForm({ ...form, name: event.target.value })} />
          <TextField label={t("attendance.ip")} value={form.ip_address} inputProps={{ dir: "ltr", maxLength: 45 }}
            placeholder="192.168.1.20" onChange={(event) => setForm({ ...form, ip_address: event.target.value })} />
          <TextField select label={t("attendance.direction")} value={form.direction}
            onChange={(event) => setForm({ ...form, direction: event.target.value as AttendanceDevice["direction"] })}>
            {directions.map((value) => <MenuItem key={value} value={value}>{t(`attendance.directions.${value}`)}</MenuItem>)}
          </TextField>
          <FormControlLabel label={t("users.active")} control={<Switch checked={form.enabled}
            onChange={(event) => setForm({ ...form, enabled: event.target.checked })} />} />
          {error && <Alert severity="error">{("data" in error && apiError(error.data)) || t("attendance.saveError")}</Alert>}
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button disabled={isLoading} onClick={close}>{t("common.cancel")}</Button>
        <Button variant="contained" disabled={!name || !ip || isLoading} onClick={async () => {
          const result = await save({ ...form, id: device?.id, name, ip_address: ip });
          if ("data" in result) close();
        }}>{t("common.save")}</Button>
      </DialogActions>
    </Dialog>
  );
}

const vendorLinks = [
  ["WebTas", "https://www.elmosanat.com/webtas"],
  ["WinKart Web Service", "https://www.elmosanat.com/products/eos-webservice"],
];

function AttendanceApiDialog({ device, close, onImport }: {
  device: AttendanceDevice; close: () => void; onImport: (result: ImportResult) => void;
}) {
  const { t, i18n } = useTranslation();
  const [saved, setSaved] = useState(device);
  const [endpoint, setEndpoint] = useState(device.api_endpoint);
  const [token, setToken] = useState("");
  const [clearToken, setClearToken] = useState(false);
  const [notice, setNotice] = useState<{ severity: "success" | "error"; text: string } | null>(null);
  const [save, { isLoading: saving }] = useSaveAttendanceApiMutation();
  const [test, { isLoading: testing }] = useTestAttendanceApiMutation();
  const [importFromApi, { isLoading: importing }] = useImportAttendanceApiMutation();
  const busy = saving || testing || importing;
  const apiEndpoint = endpoint.trim();
  const changed = apiEndpoint !== saved.api_endpoint || Boolean(token) || clearToken;
  const canFetch = Boolean(saved.enabled && saved.api_endpoint && !changed && !busy);
  const url = attendanceIngestUrl(device.id);
  const sample = JSON.stringify({ records: [{
    person_code: "0012", occurred_at: "2026-12-05T08:15:00+03:30",
    direction: device.direction === "out" ? "out" : "in",
  }] }, null, 2);

  function showError(error: unknown, fallback: string) {
    const detail = error && typeof error === "object" && "data" in error ? apiError(error.data) : "";
    setNotice({ severity: "error", text: detail || fallback });
  }

  return (
    <Dialog open onClose={busy ? undefined : close} fullWidth maxWidth="sm" aria-labelledby="attendance-api-title">
      <DialogTitle id="attendance-api-title">{t("attendance.api.title")} · {device.name}</DialogTitle>
      <DialogContent dividers>
        <Stack spacing={2} sx={{ pt: 1 }}>
          <TextField label={t("attendance.api.endpoint")} value={endpoint} disabled={busy}
            helperText={t("attendance.api.endpointHint")} placeholder="https://attendance.example.com/api/records"
            inputProps={{ dir: "ltr", maxLength: 500 }} onChange={(event) => {
              const value = event.target.value;
              setEndpoint(value);
              setNotice(null);
              if (!value.trim()) { setToken(""); setClearToken(false); }
            }} />
          <TextField label={t("attendance.api.token")} type="password" autoComplete="new-password" value={token}
            disabled={busy || clearToken || !apiEndpoint} helperText={t(saved.api_has_token
              ? "attendance.api.tokenSaved" : "attendance.api.tokenHint")}
            inputProps={{ dir: "ltr", maxLength: 1024 }} onChange={(event) => {
              setToken(event.target.value); setNotice(null);
            }} />
          {saved.api_has_token && <FormControlLabel label={t("attendance.api.removeToken")}
            control={<Checkbox disabled={busy || !apiEndpoint} checked={clearToken} onChange={(event) => {
              setClearToken(event.target.checked);
              setNotice(null);
              if (event.target.checked) setToken("");
            }} />} />}
          <Stack direction="row" spacing={1} useFlexGap flexWrap="wrap">
            <Button variant="contained" disabled={busy || !changed} onClick={async () => {
              setNotice(null);
              try {
                const configured = await save({
                  id: saved.id, api_endpoint: apiEndpoint, api_token: clearToken ? "" : token || undefined,
                }).unwrap();
                setSaved(configured); setToken(""); setClearToken(false);
                setNotice({ severity: "success", text: t("attendance.api.saved") });
              } catch (error) {
                showError(error, t("attendance.saveError"));
              }
            }}>{t("common.save")}</Button>
            <Button variant="outlined" disabled={!canFetch} onClick={async () => {
              setNotice(null);
              try {
                const { records } = await test(saved.id).unwrap();
                setNotice({ severity: "success", text: t("attendance.api.tested", {
                  records: new Intl.NumberFormat(i18n.resolvedLanguage).format(records),
                }) });
              } catch (error) {
                showError(error, t("attendance.api.error"));
              }
            }}>{t("attendance.api.test")}</Button>
            <Button variant="outlined" disabled={!canFetch} onClick={async () => {
              setNotice(null);
              try {
                onImport(await importFromApi(saved.id).unwrap());
              } catch (error) {
                showError(error, t("attendance.api.error"));
              }
            }}>{t("attendance.api.import")}</Button>
          </Stack>
          {notice && <Alert severity={notice.severity}>{notice.text}</Alert>}
          <Typography variant="body2" color="text.secondary">{t("attendance.integrationHint")}</Typography>
          <Stack direction="row" spacing={1} useFlexGap flexWrap="wrap">
            {vendorLinks.map(([name, href]) => <Button key={href} size="small" href={href} target="_blank" rel="noreferrer">{name}</Button>)}
          </Stack>
          <Accordion disableGutters variant="outlined">
            <AccordionSummary expandIcon={<ExpandMoreIcon />} id="attendance-api-ingest"
              aria-controls="attendance-api-ingest-content">{t("attendance.api.ingest")}</AccordionSummary>
            <AccordionDetails>
              <Stack spacing={1.5}>
                <Typography variant="body2">{t("attendance.api.ingestHint")}</Typography>
                <TextField label={t("attendance.api.ingestUrl")} value={url} size="small"
                  InputProps={{ readOnly: true }} inputProps={{ dir: "ltr" }}
                  onFocus={(event) => event.target.select()} />
                <Box component="pre" dir="ltr" sx={{ overflowX: "auto", p: 1.5, bgcolor: "action.hover", m: 0 }}>
                  {sample}
                </Box>
              </Stack>
            </AccordionDetails>
          </Accordion>
        </Stack>
      </DialogContent>
      <DialogActions><Button onClick={close} disabled={busy}>{t("common.close")}</Button></DialogActions>
    </Dialog>
  );
}

function ImportDialog({ devices, close, onSuccess }: {
  devices: AttendanceDevice[]; close: () => void; onSuccess: (result: ImportResult) => void;
}) {
  const { t } = useTranslation();
  const [device, setDevice] = useState(devices.length === 1 ? String(devices[0].id) : "");
  const [file, setFile] = useState<File | null>(null);
  const [send, { isLoading, error }] = useImportAttendanceMutation();
  return (
    <Dialog open onClose={isLoading ? undefined : close} fullWidth maxWidth="sm">
      <DialogTitle>{t("attendance.import")}</DialogTitle>
      <DialogContent dividers>
        <Stack spacing={2} sx={{ pt: 1 }}>
          <TextField select label={t("attendance.device")} value={device} onChange={(event) => setDevice(event.target.value)}>
            {devices.map((item) => <MenuItem key={item.id} value={String(item.id)}>{item.name} · {item.ip_address}</MenuItem>)}
          </TextField>
          <Typography variant="body2">{t("attendance.importHint")}</Typography>
          <Box component="code" dir="ltr" sx={{ whiteSpace: "pre", overflowX: "auto", p: 1.5, bgcolor: "action.hover" }}>
            {"person_code,occurred_at,direction,person_name\n0012,2026-12-05T08:15:00+03:30,in,Example"}
          </Box>
          <Stack direction="row" alignItems="center" spacing={1} useFlexGap flexWrap="wrap">
            <Button component="label" variant="outlined" startIcon={<UploadFileIcon />}>
              {t("attendance.chooseFile")}
              <input type="file" hidden accept=".csv,text/csv" onChange={(event) => setFile(event.target.files?.[0] ?? null)} />
            </Button>
            {file && <Typography variant="body2" dir="auto" sx={{ overflowWrap: "anywhere" }}>{file.name}</Typography>}
          </Stack>
          {error && <Alert severity="error">{("data" in error && apiError(error.data)) || t("attendance.saveError")}</Alert>}
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={close} disabled={isLoading}>{t("common.cancel")}</Button>
        <Button variant="contained" disabled={!device || !file || isLoading} onClick={async () => {
          if (!file) return;
          const result = await send({ id: Number(device), file });
          if (result.data) onSuccess(result.data);
        }}>{t("attendance.import")}</Button>
      </DialogActions>
    </Dialog>
  );
}
