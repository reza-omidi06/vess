import { useState } from "react";
import {
  Alert,
  Box,
  Button,
  Card,
  Chip,
  Grid,
  MenuItem,
  Stack,
  Tab,
  Tabs,
  TextField,
  Typography,
} from "@mui/material";
import { DataGrid, GridColDef } from "@mui/x-data-grid";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import {
  useCreateWatchlistItemMutation,
  useDeleteWatchlistItemMutation,
  useMotionHeatmapQuery,
  useObjectDetectionsQuery,
  usePlateReadsQuery,
  usePlateWatchlistQuery,
} from "../../api/endpointsPhase2";
import { useCamerasQuery } from "../../api/endpoints";
import { formatDateTime, toFa } from "../../utils/format";
import { useCameraSnapshot as useSnapshotUrl } from "../cameras/useCameraSnapshot";

function PlateNumber({ value }: { value: string }) {
  const display = value.replace(/^(\d{2})(\p{L}+)(\d{3})(\d{2})$/u, "$1 $2 $3 · $4");
  return <bdi dir="ltr">{display}</bdi>;
}

export default function AnalyticsPage() {
  const { t } = useTranslation();
  const [tab, setTab] = useState(0);
  return (
    <Box>
      <Typography variant="h4" sx={{ mb: 2 }}>
        {t("analytics.title")}
      </Typography>
      <Button component={Link} to="/rules" variant="outlined" sx={{ mb: 2 }}>{t("rules.title")}</Button>
      <Tabs value={tab} onChange={(_e, v) => setTab(v)} sx={{ mb: 2 }}>
        <Tab label={t("analytics.heatmap")} />
        <Tab label={t("analytics.plateReads")} />
        <Tab label={t("analytics.objects")} />
        <Tab label={t("analytics.watchlist")} />
      </Tabs>
      {tab === 0 && <HeatmapTab />}
      {tab === 1 && <PlateReadsTab />}
      {tab === 2 && <ObjectsTab />}
      {tab === 3 && <WatchlistTab />}
    </Box>
  );
}

function PlateReadsTab() {
  const { t, i18n } = useTranslation();
  const { data, isFetching, isError } = usePlateReadsQuery();
  const columns: GridColDef[] = [
    {
      field: "plate",
      headerName: t("analytics.plate"),
      width: 160,
      renderCell: (p) => (
        <Chip
          label={<PlateNumber value={String(p.value)} />}
          color={p.row.watchlist_hit ? "error" : "default"}
          sx={{ fontFamily: "monospace", fontWeight: 700 }}
        />
      ),
    },
    { field: "camera_name", headerName: t("playback.camera"), flex: 1 },
    {
      field: "confidence",
      headerName: t("analytics.confidence"),
      width: 120,
      valueFormatter: (v: number) => new Intl.NumberFormat(i18n.language, { style: "percent", maximumFractionDigits: 1 }).format(v / 100),
    },
    { field: "country", headerName: t("analytics.country"), width: 100,
      valueFormatter: (v: string) => v?.toLowerCase() === "ir" ? t("analytics.iran") : v },
    {
      field: "ts",
      headerName: t("events.time"),
      width: 180,
      valueFormatter: (v: string) => formatDateTime(v),
    },
  ];
  return (
    <Card variant="outlined">
      {isError && <Alert severity="error">{t("analytics.loadError")}</Alert>}
      <DataGrid autoHeight rows={data || []} columns={columns} loading={isFetching}
        localeText={{ noRowsLabel: t("analytics.noData") }} sx={{ border: 0 }} />
    </Card>
  );
}

function ObjectsTab() {
  const { t, i18n } = useTranslation();
  const { data, isFetching, isError } = useObjectDetectionsQuery();
  const columns: GridColDef[] = [
    { field: "label", headerName: t("analytics.label"), width: 160,
      valueFormatter: (v: string) => t(`analytics.objectLabels.${v}`, { defaultValue: v }) },
    { field: "camera_name", headerName: t("playback.camera"), flex: 1 },
    {
      field: "confidence",
      headerName: t("analytics.confidence"),
      width: 120,
      valueFormatter: (v: number) => new Intl.NumberFormat(i18n.language, { style: "percent", maximumFractionDigits: 1 }).format(v / 100),
    },
    {
      field: "ts",
      headerName: t("events.time"),
      width: 180,
      valueFormatter: (v: string) => formatDateTime(v),
    },
  ];
  return (
    <Card variant="outlined">
      {isError && <Alert severity="error">{t("analytics.loadError")}</Alert>}
      <DataGrid autoHeight rows={data || []} columns={columns} loading={isFetching}
        localeText={{ noRowsLabel: t("analytics.noData") }} sx={{ border: 0 }} />
    </Card>
  );
}

function WatchlistTab() {
  const { t } = useTranslation();
  const { data, isFetching, isError } = usePlateWatchlistQuery();
  const [create, createState] = useCreateWatchlistItemMutation();
  const [remove, removeState] = useDeleteWatchlistItemMutation();
  const [plate, setPlate] = useState("");
  const [reason, setReason] = useState("");

  return (
    <Box>
      <Stack direction="row" spacing={1} sx={{ mb: 2 }}>
        <TextField
          size="small"
          label={t("analytics.plate")}
          value={plate}
          inputProps={{ dir: "ltr" }}
          placeholder="۱۲ ب ۳۴۵ ۶۷"
          onChange={(e) => setPlate(e.target.value)}
        />
        <TextField
          size="small"
          label={t("analytics.reason")}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
        />
        <Button
          variant="contained"
          disabled={!plate.trim() || createState.isLoading}
          onClick={async () => {
            const result = await create({ plate, reason, active: true });
            if ("data" in result) {
              setPlate("");
              setReason("");
            }
          }}
        >
          {t("common.save")}
        </Button>
      </Stack>
      {isError && <Alert severity="error">{t("analytics.loadError")}</Alert>}
      {createState.isError && <Alert severity="error">{t("analytics.watchlistSaveError")}</Alert>}
      {removeState.isError && <Alert severity="error">{t("analytics.watchlistRemoveError")}</Alert>}
      {!isFetching && data?.length === 0 && <Typography color="text.secondary">{t("analytics.watchlistEmpty")}</Typography>}
      <Grid container spacing={1}>
        {(data || []).map((w) => (
          <Grid item key={w.id}>
            <Chip
              color="error"
              label={<><PlateNumber value={w.plate} /> {w.reason && <>· <bdi>{w.reason}</bdi></>}</>}
              onDelete={() => remove(w.id)}
              sx={{ fontFamily: "monospace" }}
            />
          </Grid>
        ))}
      </Grid>
    </Box>
  );
}

function HeatmapTab() {
  const { t } = useTranslation();
  const { data: cameras } = useCamerasQuery();
  const [camera, setCamera] = useState<number | "">("");
  const [days, setDays] = useState(7);
  const snapshot = useSnapshotUrl(camera ? Number(camera) : null);
  const { data: hm } = useMotionHeatmapQuery(
    { camera: Number(camera), days },
    { skip: !camera, pollingInterval: 60000 }
  );

  return (
    <Box>
      <Stack direction="row" spacing={2} sx={{ mb: 2 }} alignItems="center" flexWrap="wrap">
        <TextField
          select
          size="small"
          label={t("playback.camera")}
          value={camera}
          onChange={(e) => setCamera(Number(e.target.value))}
          sx={{ minWidth: 200 }}
        >
          {(cameras || []).map((c) => (
            <MenuItem key={c.id} value={c.id}>
              {c.name}
            </MenuItem>
          ))}
        </TextField>
        <TextField
          select
          size="small"
          label={t("analytics.range")}
          value={days}
          onChange={(e) => setDays(Number(e.target.value))}
          sx={{ minWidth: 140 }}
        >
          {[1, 7, 30].map((d) => (
            <MenuItem key={d} value={d}>
              {toFa(d)} {t("analytics.days")}
            </MenuItem>
          ))}
        </TextField>
        {hm && (
          <Chip
            size="small"
            variant="outlined"
            label={`${t("analytics.samples")}: ${toFa(hm.samples)}`}
          />
        )}
      </Stack>

      {camera ? (
        <Card sx={{ p: 1, maxWidth: 960 }}>
          <Box
            sx={{
              position: "relative",
              aspectRatio: "16/9",
              borderRadius: 2,
              overflow: "hidden",
              bgcolor: "#05070a",
            }}
          >
            {snapshot && (
              <img
                src={snapshot}
                alt=""
                style={{
                  position: "absolute",
                  inset: 0,
                  width: "100%",
                  height: "100%",
                  objectFit: "cover",
                  filter: "grayscale(35%) brightness(0.75)",
                }}
              />
            )}
            {hm && hm.max > 0 && (
              <Box
                sx={{
                  position: "absolute",
                  inset: 0,
                  display: "grid",
                  gridTemplateColumns: `repeat(${hm.w}, 1fr)`,
                  gridTemplateRows: `repeat(${hm.h}, 1fr)`,
                }}
              >
                {hm.grid.flatMap((row, y) =>
                  row.map((v, x) => {
                    const a = v / hm.max;
                    return (
                      <Box
                        key={`${x}-${y}`}
                        sx={{
                          background:
                            a > 0.02
                              ? `rgba(255, ${Math.round(150 - a * 130)}, 0, ${Math.min(0.78, a)})`
                              : "transparent",
                        }}
                      />
                    );
                  })
                )}
              </Box>
            )}
            {hm && hm.max === 0 && (
              <Stack sx={{ position: "absolute", inset: 0 }} alignItems="center" justifyContent="center">
                <Typography color="text.secondary">{t("analytics.noHeat")}</Typography>
              </Stack>
            )}
          </Box>
          <Stack direction="row" spacing={1} alignItems="center" sx={{ mt: 1, px: 0.5 }}>
            <Typography variant="caption" color="text.secondary">
              {t("analytics.low")}
            </Typography>
            <Box
              sx={{
                flexGrow: 1,
                height: 8,
                borderRadius: 4,
                background: "linear-gradient(90deg, rgba(255,150,0,0.15), rgba(255,60,0,0.8))",
              }}
            />
            <Typography variant="caption" color="text.secondary">
              {t("analytics.high")}
            </Typography>
          </Stack>
        </Card>
      ) : (
        <Typography color="text.secondary">{t("analytics.pickCameraFirst")}</Typography>
      )}
    </Box>
  );
}
