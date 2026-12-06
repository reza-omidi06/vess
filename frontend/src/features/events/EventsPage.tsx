import { useState } from "react";
import {
  Alert,
  Box,
  Button,
  Card,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogContentText,
  DialogTitle,
  IconButton,
  Stack,
  ToggleButton,
  ToggleButtonGroup,
  Tooltip,
  Typography,
} from "@mui/material";
import { DataGrid, GridColDef } from "@mui/x-data-grid";
import DoneIcon from "@mui/icons-material/Done";
import DoneAllIcon from "@mui/icons-material/DoneAll";
import ClearIcon from "@mui/icons-material/Clear";
import CircleIcon from "@mui/icons-material/Circle";
import AddIcon from "@mui/icons-material/Add";
import ArchiveOutlinedIcon from "@mui/icons-material/ArchiveOutlined";
import PlayCircleOutlineIcon from "@mui/icons-material/PlayCircleOutline";
import PhotoOutlinedIcon from "@mui/icons-material/PhotoOutlined";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import {
  useAcknowledgeAllMutation,
  useAcknowledgeEventMutation,
  useClearAllEventsMutation,
  useClearEventMutation,
  useEventsQuery,
  useRestoreEventArchiveMutation,
} from "../../api/endpoints";
import { useAppSelector } from "../../app/hooks";
import { hasPerm } from "../auth/authSlice";
import type { VmsEvent } from "../../api/types";
import { formatDateTime, toFa } from "../../utils/format";
import EventEvidenceDialog from "./EventEvidenceDialog";
import SeverityChip from "./SeverityChip";

type ArchiveNotice = { archived: number; archive_batch: string | null } | { restored: number };

export default function EventsPage() {
  const { t, i18n } = useTranslation();
  const [filter, setFilter] = useState<"all" | "unack">("all");
  const [clearOpen, setClearOpen] = useState(false);
  const [notice, setNotice] = useState<ArchiveNotice | null>(null);
  const { currentData: events, isFetching } = useEventsQuery(
    filter === "unack" ? { acknowledged: false } : undefined
  );
  const [ack] = useAcknowledgeEventMutation();
  const [clear] = useClearEventMutation();
  const [ackAll] = useAcknowledgeAllMutation();
  const [clearAll, clearAllState] = useClearAllEventsMutation();
  const [restoreArchive, restoreState] = useRestoreEventArchiveMutation();
  const user = useAppSelector((s) => s.auth.user);
  const [preview, setPreview] = useState<VmsEvent>();
  const currentPreview = events?.find((event) => event.id === preview?.id) ?? preview;
  const canAck = hasPerm(user, "event.ack");
  const canArchive = canAck && Boolean(user?.organization);
  const canDefine = hasPerm(user, "analytics.manage");
  const archiveBatch = notice && "archived" in notice ? notice.archive_batch : null;
  const archivePending = clearAllState.isLoading || restoreState.isLoading;
  const displayCount = (count: number) => (i18n.dir() === "rtl" ? toFa(count) : count);

  const openClearDialog = () => {
    clearAllState.reset();
    setClearOpen(true);
  };

  const handleClearAll = async () => {
    const result = await clearAll();
    if (result.data) {
      restoreState.reset();
      if (result.data.archive_batch || !archiveBatch) setNotice(result.data);
      setClearOpen(false);
    }
  };

  const handleRestore = async () => {
    if (!archiveBatch) return;
    const result = await restoreArchive(archiveBatch);
    if (result.data) setNotice(result.data);
  };

  const columns: GridColDef<VmsEvent>[] = [
    {
      field: "snapshot",
      headerName: "",
      width: 76,
      sortable: false,
      renderCell: ({ row }) => row.snapshot ? (
        <IconButton aria-label={t("events.photo")} onClick={() => setPreview(row)} sx={{ p: 0.25 }}>
          <Box component="img" src={row.snapshot} alt=""
            sx={{ width: 64, height: 43, objectFit: "cover", borderRadius: 1 }} />
        </IconButton>
      ) : null,
    },
    {
      field: "severity",
      headerName: t("events.severity"),
      width: 110,
      renderCell: (p) => <SeverityChip severity={p.value} />,
    },
    {
      field: "rule_name",
      headerName: t("events.motionRule"),
      minWidth: 260,
      flex: 1.5,
      valueGetter: (_, event) => String(event.details.rule_name || t(`eventTypes.${event.type}`)),
      renderCell: ({ row }) => {
        const line = row.details.line_number;
        const direction = row.details.direction;
        const crossing = typeof line === "number" ? [
          t("events.lineNumber", { line: displayCount(line) }),
          direction === "a-to-b" || direction === "b-to-a" ? t(`rules.directions.${direction}`) : "",
        ].filter(Boolean).join(" · ") : "";
        return (
          <Stack sx={{ width: "100%", minWidth: 0, height: "100%", justifyContent: "center" }}>
            <Typography variant="body2" fontWeight={600} noWrap>
              {String(row.details.rule_name || t(`eventTypes.${row.type}`))}{crossing && ` · ${crossing}`}
            </Typography>
            <Stack direction="row" spacing={0.5} alignItems="center">
              {row.snapshot && <Button size="small" startIcon={<PhotoOutlinedIcon />}
                onClick={() => setPreview(row)}>{t("events.photo")}</Button>}
              {row.clip_status === "ready" && <Button size="small" startIcon={<PlayCircleOutlineIcon />}
                onClick={() => setPreview(row)}>{t("events.clip")}</Button>}
              {row.clip_status && row.clip_status !== "ready" && <Typography variant="caption"
                color={row.clip_status === "failed" ? "error.main" : "text.secondary"}>
                {t(`events.clipStatus.${row.clip_status}`)}
              </Typography>}
            </Stack>
          </Stack>
        );
      },
    },
    { field: "camera_name", headerName: t("events.camera"), flex: 1, minWidth: 130 },
    {
      field: "ts",
      headerName: t("events.time"),
      width: 180,
      valueGetter: (_, event) => String(event.details.detected_at || event.ts),
      valueFormatter: (v) => formatDateTime(v as string),
    },
    {
      field: "acknowledged",
      headerName: t("events.status"),
      width: 140,
      renderCell: (p) =>
        p.row.cleared ? (
          <Chip size="small" color="success" label={t("events.clear")} />
        ) : p.value ? (
          <Chip size="small" color="info" label={t("events.acknowledged")} />
        ) : (
          <Chip
            size="small"
            color="error"
            icon={<CircleIcon sx={{ fontSize: 10 }} />}
            label={t("events.unacknowledged")}
          />
        ),
    },
    {
      field: "actions",
      headerName: t("common.actions"),
      width: 110,
      sortable: false,
      renderCell: (p) => (
        <>
          <Tooltip title={t("events.acknowledge")}>
            <span>
              <IconButton
                size="small"
                onClick={() => ack(p.row.id)}
                disabled={!canAck || p.row.acknowledged}
              >
                <DoneIcon fontSize="small" />
              </IconButton>
            </span>
          </Tooltip>
          <Tooltip title={t("events.clear")}>
            <span>
              <IconButton
                size="small"
                color="success"
                onClick={() => clear(p.row.id)}
                disabled={!canAck || p.row.cleared}
              >
                <ClearIcon fontSize="small" />
              </IconButton>
            </span>
          </Tooltip>
        </>
      ),
    },
  ];

  return (
    <Box>
      {currentPreview && <EventEvidenceDialog event={currentPreview} close={() => setPreview(undefined)} />}
      <Stack direction="row" alignItems="center" sx={{ mb: 2 }} spacing={1.5} flexWrap="wrap" useFlexGap>
        <Typography variant="h4">{t("events.title")}</Typography>
        <Chip color="error" size="small" icon={<CircleIcon sx={{ fontSize: 10 }} />} label={t("events.live")} />
        {canDefine && (
          <Button component={Link} to="/rules" size="small" variant="contained" startIcon={<AddIcon />}>
            {t("events.define")}
          </Button>
        )}
        <Box sx={{ flexGrow: 1 }} />
        <ToggleButtonGroup
          size="small"
          exclusive
          value={filter}
          onChange={(_e, v) => v && setFilter(v)}
        >
          <ToggleButton value="all">{t("events.all")}</ToggleButton>
          <ToggleButton value="unack">{t("events.unacknowledged")}</ToggleButton>
        </ToggleButtonGroup>
        {canAck && (
          <Button
            variant="outlined"
            startIcon={<DoneAllIcon />}
            onClick={() => ackAll()}
          >
            {t("events.acknowledgeAll")}
          </Button>
        )}
        {canArchive && (
          <Button
            color="error"
            variant="outlined"
            startIcon={<ArchiveOutlinedIcon />}
            onClick={openClearDialog}
            disabled={archivePending}
          >
            {t("events.clearAll")}
          </Button>
        )}
      </Stack>

      {notice && (
        <Alert
          severity="success"
          sx={{ mb: 2 }}
          action={archiveBatch && canArchive ? (
            <Button size="small" color="inherit" onClick={handleRestore} disabled={archivePending}>
              {t("events.undoArchive")}
            </Button>
          ) : undefined}
        >
          {"restored" in notice
            ? t("events.restoredEvents", { total: displayCount(notice.restored) })
            : notice.archived > 0
              ? t("events.archivedEvents", { total: displayCount(notice.archived) })
              : t("events.noEventsToArchive")}
        </Alert>
      )}
      {restoreState.isError && <Alert severity="error" sx={{ mb: 2 }}>{t("events.restoreFailed")}</Alert>}

      <Card sx={{ border: "1px solid #2b3a4f" }}>
        <DataGrid
          rowHeight={72}
          autoHeight
          rows={events || []}
          columns={columns}
          loading={isFetching && !events}
          disableRowSelectionOnClick
          pageSizeOptions={[10, 25, 50]}
          initialState={{ pagination: { paginationModel: { pageSize: 25 } } }}
          sx={{ border: 0, "& .MuiDataGrid-cell": { borderColor: "#2b3a4f" } }}
        />
      </Card>
      <Dialog
        open={clearOpen}
        onClose={() => !archivePending && setClearOpen(false)}
        aria-labelledby="clear-events-title"
        aria-describedby="clear-events-description"
      >
        <DialogTitle id="clear-events-title">{t("events.clearAll")}</DialogTitle>
        <DialogContent>
          <DialogContentText id="clear-events-description">{t("events.clearAllDescription")}</DialogContentText>
          {clearAllState.isError && <Alert severity="error" sx={{ mt: 2 }}>{t("events.archiveFailed")}</Alert>}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setClearOpen(false)} disabled={archivePending} autoFocus>
            {t("common.cancel")}
          </Button>
          <Button onClick={handleClearAll} color="error" variant="contained" disabled={archivePending}>
            {t("events.clearAll")}
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}
