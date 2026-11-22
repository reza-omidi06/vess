import { useState } from "react";
import {
  Box,
  Button,
  Card,
  Chip,
  IconButton,
  Stack,
  Tooltip,
  Typography,
} from "@mui/material";
import { DataGrid, GridColDef } from "@mui/x-data-grid";
import AddIcon from "@mui/icons-material/Add";
import EditIcon from "@mui/icons-material/Edit";
import DeleteIcon from "@mui/icons-material/Delete";
import { useTranslation } from "react-i18next";

import {
  useCamerasQuery,
  useDeleteCameraMutation,
} from "../../api/endpoints";
import { useAppSelector } from "../../app/hooks";
import { hasPerm } from "../auth/authSlice";
import type { Camera } from "../../api/types";
import { formatDateTime } from "../../utils/format";
import CameraStatusDot from "./CameraStatusDot";
import CameraDialog from "./CameraDialog";

export default function CamerasPage() {
  const { t } = useTranslation();
  const { data: cameras, isLoading } = useCamerasQuery();
  const [deleteCamera] = useDeleteCameraMutation();
  const user = useAppSelector((s) => s.auth.user);
  const canManage = hasPerm(user, "camera.manage");
  const [dialogOpen, setDialogOpen] = useState(false);
  const [editing, setEditing] = useState<Camera | null>(null);

  const openAdd = () => {
    setEditing(null);
    setDialogOpen(true);
  };
  const openEdit = (cam: Camera) => {
    setEditing(cam);
    setDialogOpen(true);
  };
  const remove = (cam: Camera) => {
    if (window.confirm(t("cameras.confirmDelete"))) deleteCamera(cam.id);
  };

  const columns: GridColDef<Camera>[] = [
    {
      field: "status",
      headerName: t("cameras.status"),
      width: 120,
      renderCell: (p) => (
        <Stack direction="row" alignItems="center">
          <CameraStatusDot status={p.value} />
          <span>{t(`status.${p.value}`)}</span>
        </Stack>
      ),
    },
    { field: "name", headerName: t("cameras.name"), flex: 1, minWidth: 140 },
    { field: "location", headerName: t("cameras.location"), flex: 1, minWidth: 120 },
    { field: "manufacturer", headerName: "سازنده", width: 120 },
    {
      field: "is_recording",
      headerName: t("cameras.recording"),
      width: 110,
      renderCell: (p) =>
        p.value ? (
          <Chip size="small" color="warning" label={t("recordModes.continuous")} />
        ) : (
          <Chip size="small" variant="outlined" label={t("recordModes.off")} />
        ),
    },
    {
      field: "last_seen",
      headerName: "آخرین اتصال",
      width: 170,
      valueFormatter: (v) => formatDateTime(v as string),
    },
    {
      field: "actions",
      headerName: t("common.actions"),
      width: 110,
      sortable: false,
      renderCell: (p) => (
        <>
          <Tooltip title={t("common.edit")}>
            <IconButton size="small" onClick={() => openEdit(p.row)} disabled={!canManage}>
              <EditIcon fontSize="small" />
            </IconButton>
          </Tooltip>
          <Tooltip title={t("common.delete")}>
            <IconButton
              size="small"
              color="error"
              onClick={() => remove(p.row)}
              disabled={!canManage}
            >
              <DeleteIcon fontSize="small" />
            </IconButton>
          </Tooltip>
        </>
      ),
    },
  ];

  return (
    <Box>
      <Stack direction="row" alignItems="center" sx={{ mb: 2 }}>
        <Typography variant="h4">{t("cameras.title")}</Typography>
        <Box sx={{ flexGrow: 1 }} />
        {canManage && (
          <Button variant="contained" startIcon={<AddIcon />} onClick={openAdd}>
            {t("cameras.add")}
          </Button>
        )}
      </Stack>

      <Card sx={{ border: "1px solid #2b3a4f" }}>
        <DataGrid
          autoHeight
          rows={cameras || []}
          columns={columns}
          loading={isLoading}
          disableRowSelectionOnClick
          pageSizeOptions={[10, 25, 50]}
          initialState={{ pagination: { paginationModel: { pageSize: 10 } } }}
          sx={{ border: 0, "& .MuiDataGrid-cell": { borderColor: "#2b3a4f" } }}
        />
      </Card>

      <CameraDialog
        open={dialogOpen}
        camera={editing}
        onClose={() => setDialogOpen(false)}
      />
    </Box>
  );
}
