import { useMemo, useState } from "react";
import {
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  FormControl,
  InputLabel,
  List,
  ListItemButton,
  ListItemText,
  MenuItem,
  Select,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import DownloadIcon from "@mui/icons-material/Download";
import DirectionsRunIcon from "@mui/icons-material/DirectionsRun";
import MovieIcon from "@mui/icons-material/Movie";
import BookmarkIcon from "@mui/icons-material/Bookmark";
import BookmarkAddIcon from "@mui/icons-material/BookmarkAdd";
import { useTranslation } from "react-i18next";

import {
  useBookmarksQuery,
  useCreateBookmarkMutation,
  useDeleteBookmarkMutation,
} from "../../api/endpointsOps";

import {
  useCamerasQuery,
  useCreateExportMutation,
  useRecordingsQuery,
} from "../../api/endpoints";
import JalaliDatePicker from "../../components/JalaliDatePicker";
import { formatTime, formatBytes, toFa } from "../../utils/format";

function dayBounds(dateStr: string) {
  const start = new Date(dateStr + "T00:00:00");
  const end = new Date(dateStr + "T23:59:59");
  return { after: start.toISOString(), before: end.toISOString() };
}

export default function PlaybackPage() {
  const { t } = useTranslation();
  const { data: cameras } = useCamerasQuery();
  const [camera, setCamera] = useState<number | "">("");
  const today = new Date().toISOString().slice(0, 10);
  const [date, setDate] = useState(today);
  const [current, setCurrent] = useState<number | null>(null);
  const [exportJob] = useCreateExportMutation();

  const { after, before } = useMemo(() => dayBounds(date), [date]);
  const { data: recordings } = useRecordingsQuery(
    camera ? { camera: Number(camera), after, before } : { after, before },
    { skip: !camera }
  );

  const playUrl = current
    ? recordings?.find((r) => r.id === current)?.stream_url
    : null;

  const doExport = () => {
    if (!camera) return;
    exportJob({ camera: Number(camera), start: after, end: before });
  };

  // Bookmarks for the selected camera.
  const { data: bookmarks } = useBookmarksQuery(
    camera ? { camera: Number(camera) } : undefined,
    { skip: !camera }
  );
  const [createBookmark] = useCreateBookmarkMutation();
  const [deleteBookmark] = useDeleteBookmarkMutation();

  const addBookmark = () => {
    if (!camera) return;
    const note = window.prompt(t("playback.bookmarkNote"));
    if (!note) return;
    const seg = recordings?.find((r) => r.id === current);
    createBookmark({
      camera: Number(camera),
      start: seg?.start || after,
      end: seg?.end || undefined,
      note,
    } as any);
  };

  return (
    <Box>
      <Typography variant="h4" sx={{ mb: 2 }}>
        {t("playback.title")}
      </Typography>

      <Stack direction={{ xs: "column", md: "row" }} spacing={2}>
        <Box sx={{ flex: 1, minWidth: 0 }}>
          <Card sx={{ border: "1px solid #2b3a4f", mb: 2 }}>
            <CardContent>
              <Stack direction="row" spacing={2} alignItems="center" flexWrap="wrap">
                <FormControl size="small" sx={{ minWidth: 200 }}>
                  <InputLabel>{t("playback.camera")}</InputLabel>
                  <Select
                    label={t("playback.camera")}
                    value={camera}
                    onChange={(e) => {
                      setCamera(Number(e.target.value));
                      setCurrent(null);
                    }}
                  >
                    {(cameras || []).map((c) => (
                      <MenuItem key={c.id} value={c.id}>
                        {c.name}
                      </MenuItem>
                    ))}
                  </Select>
                </FormControl>
                <JalaliDatePicker
                  label={t("playback.date")}
                  value={date}
                  onChange={(d) => d && setDate(d)}
                />
                <Box sx={{ flexGrow: 1 }} />
                <Button
                  variant="outlined"
                  startIcon={<DownloadIcon />}
                  disabled={!camera}
                  onClick={doExport}
                >
                  {t("playback.exportRange")}
                </Button>
              </Stack>
            </CardContent>
          </Card>

          <Card sx={{ overflow: "hidden" }}>
            <Box sx={{ aspectRatio: "16/9", bgcolor: "#05070a" }}>
              {playUrl ? (
                <video
                  key={playUrl}
                  src={playUrl}
                  controls
                  autoPlay
                  style={{ width: "100%", height: "100%", objectFit: "contain" }}
                />
              ) : (
                <Stack
                  spacing={1}
                  sx={{
                    height: "100%",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    color: "text.secondary",
                  }}
                >
                  <MovieIcon sx={{ fontSize: 48, opacity: 0.4 }} />
                  <Typography variant="body2">{t("playback.pickSegment")}</Typography>
                </Stack>
              )}
            </Box>
          </Card>
        </Box>

        <Card sx={{ width: { md: 340 }, flexShrink: 0, maxHeight: "72vh", overflow: "auto" }}>
          <CardContent>
            <Stack direction="row" alignItems="center" sx={{ mb: 1 }}>
              <Typography variant="h6" sx={{ flexGrow: 1 }}>
                {t("playback.timeline")}
              </Typography>
              <Button
                size="small"
                startIcon={<BookmarkAddIcon />}
                disabled={!camera}
                onClick={addBookmark}
              >
                {t("playback.addBookmark")}
              </Button>
            </Stack>
            {!!bookmarks?.length && (
              <Stack spacing={0.5} sx={{ mb: 1.5 }}>
                {bookmarks.slice(0, 6).map((b) => (
                  <Chip
                    key={b.id}
                    size="small"
                    icon={<BookmarkIcon />}
                    color="secondary"
                    variant="outlined"
                    label={`${b.note} — ${formatTime(b.start)}`}
                    onDelete={() => deleteBookmark(b.id)}
                    sx={{ justifyContent: "space-between" }}
                  />
                ))}
              </Stack>
            )}
            <List dense>
              {(recordings || []).map((r) => (
                <ListItemButton
                  key={r.id}
                  selected={current === r.id}
                  onClick={() => setCurrent(r.id)}
                  sx={{ borderRadius: 1 }}
                >
                  <ListItemText
                    primary={formatTime(r.start)}
                    secondary={`${toFa(Math.round(r.duration))}s — ${formatBytes(r.size)}`}
                  />
                  {r.has_motion && (
                    <Chip
                      size="small"
                      color="warning"
                      icon={<DirectionsRunIcon />}
                      label="حرکت"
                    />
                  )}
                </ListItemButton>
              ))}
              {camera && !recordings?.length && (
                <Typography variant="body2" color="text.secondary">
                  {t("playback.noRecordings")}
                </Typography>
              )}
            </List>
          </CardContent>
        </Card>
      </Stack>
    </Box>
  );
}
