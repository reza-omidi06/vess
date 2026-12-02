import { useState } from "react";
import {
  Box,
  Button,
  Card,
  Chip,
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
import { useTranslation } from "react-i18next";

import {
  useAcknowledgeAllMutation,
  useAcknowledgeEventMutation,
  useClearEventMutation,
  useEventsQuery,
} from "../../api/endpoints";
import { useAppSelector } from "../../app/hooks";
import { hasPerm } from "../auth/authSlice";
import type { VmsEvent } from "../../api/types";
import { formatDateTime } from "../../utils/format";
import SeverityChip from "./SeverityChip";
import DefineEventDialog from "./DefineEventDialog";

export default function EventsPage() {
  const { t } = useTranslation();
  const [filter, setFilter] = useState<"all" | "unack">("all");
  const [defineOpen, setDefineOpen] = useState(false);
  const { data: events, isLoading } = useEventsQuery(
    filter === "unack" ? { acknowledged: false } : undefined
  );
  const [ack] = useAcknowledgeEventMutation();
  const [clear] = useClearEventMutation();
  const [ackAll] = useAcknowledgeAllMutation();
  const user = useAppSelector((s) => s.auth.user);
  const canAck = hasPerm(user, "event.ack");
  const canDefine = hasPerm(user, "analytics.manage");

  const columns: GridColDef<VmsEvent>[] = [
    {
      field: "snapshot",
      headerName: "",
      width: 76,
      sortable: false,
      renderCell: (p) =>
        p.value ? (
          <img
            src={p.value}
            alt=""
            style={{ width: 64, height: 36, objectFit: "cover", borderRadius: 6, display: "block" }}
          />
        ) : null,
    },
    {
      field: "severity",
      headerName: t("events.severity"),
      width: 110,
      renderCell: (p) => <SeverityChip severity={p.value} />,
    },
    {
      field: "type",
      headerName: t("events.type"),
      width: 130,
      valueFormatter: (v: string) => t(`eventTypes.${v}` as any),
    },
    { field: "camera_name", headerName: t("events.camera"), flex: 1, minWidth: 130 },
    {
      field: "rule_name",
      headerName: t("events.motionRule"),
      minWidth: 130,
      valueGetter: (_, event) => event.details.rule_name || "",
    },
    {
      field: "ts",
      headerName: t("events.time"),
      width: 180,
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
      <Stack direction="row" alignItems="center" sx={{ mb: 2 }} spacing={1.5} flexWrap="wrap" useFlexGap>
        <Typography variant="h4">{t("events.title")}</Typography>
        <Chip color="error" size="small" icon={<CircleIcon sx={{ fontSize: 10 }} />} label={t("events.live")} />
        {canDefine && (
          <Button size="small" variant="contained" startIcon={<AddIcon />} onClick={() => setDefineOpen(true)}>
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
          <ToggleButton value="all">همه</ToggleButton>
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
      </Stack>

      <Card sx={{ border: "1px solid #2b3a4f" }}>
        <DataGrid
          autoHeight
          rows={events || []}
          columns={columns}
          loading={isLoading}
          disableRowSelectionOnClick
          pageSizeOptions={[10, 25, 50]}
          initialState={{ pagination: { paginationModel: { pageSize: 25 } } }}
          sx={{ border: 0, "& .MuiDataGrid-cell": { borderColor: "#2b3a4f" } }}
        />
      </Card>
      {defineOpen && <DefineEventDialog onClose={() => setDefineOpen(false)} />}
    </Box>
  );
}
