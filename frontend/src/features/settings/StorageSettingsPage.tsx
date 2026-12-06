import { useState } from "react";
import {
  Alert, Box, Button, Card, CardContent, CircularProgress, MenuItem, Stack, TextField, Typography,
} from "@mui/material";
import { useTranslation } from "react-i18next";

import { useCamerasQuery, useSetCameraRecordingMutation } from "../../api/endpoints";
import {
  useStorageSettingsQuery, useUpdateStorageSettingsMutation, type StorageFolders,
} from "../../api/endpointsStorage";
import { useAppSelector } from "../../app/hooks";
import { hasPerm } from "../auth/authSlice";
import StorageFolderField from "./StorageFolderField";

const labels = {
  fa: {
    title: "ذخیره‌سازی",
    organization: "سازمان",
    loadFailed: "خواندن تنظیمات ذخیره‌سازی ناموفق بود.",
    path: "ریشهٔ ذخیره‌سازی سازمان روی سرور",
    instructions: "پوشه‌ای را از سرور انتخاب کنید یا مسیر پوشهٔ جدید را بنویسید. تغییرات برای فایل‌های جدید اعمال می‌شوند.",
    export_folder: "پوشهٔ خروجی بازپخش",
    snapshot_folder: "پوشهٔ تصاویر فوری دوربین",
    rule_folder: "پوشهٔ تکمیلی خروجی قوانین تحلیل",
    recording_folder: "پوشهٔ ضبط دوربین‌ها",
    ruleHint: "اختیاری. خروجی قوانین در پوشهٔ دوربین ذخیره می‌شود و یک نسخه در این پوشه قرار می‌گیرد.",
    save: "ذخیره",
    saved: "تنظیمات ذخیره شد.",
    saveFailed: "ذخیرهٔ تنظیمات ناموفق بود.",
  },
  en: {
    title: "Storage",
    organization: "Organization",
    loadFailed: "Storage settings could not be loaded.",
    path: "Organization storage root on the server",
    instructions: "Choose a folder on the server or enter a path for a new folder. Changes apply to new files.",
    export_folder: "Playback export folder",
    snapshot_folder: "Camera snapshot folder",
    rule_folder: "Additional analytics rule output folder",
    recording_folder: "Camera recording folder",
    ruleHint: "Optional. Rule evidence is stored in the camera folder and copied here.",
    save: "Save",
    saved: "Storage settings saved.",
    saveFailed: "Storage settings could not be saved.",
  },
};

const folderFields = ["recording_folder", "export_folder", "snapshot_folder", "rule_folder"] as const;

export default function StorageSettingsPage() {
  const { i18n, t } = useTranslation();
  const copy = i18n.language.startsWith("en") ? labels.en : labels.fa;
  const [organization, setOrganization] = useState<number>();
  const { currentData, data, isFetching, isError } = useStorageSettingsQuery(organization);
  const [updateSettings, { error, isLoading: isSaving, isSuccess, reset }] = useUpdateStorageSettingsMutation();
  const [changes, setChanges] = useState<Partial<StorageFolders>>({});
  const user = useAppSelector((state) => state.auth.user);
  const canManageCameras = hasPerm(user, "camera.manage");
  const canViewCameras = hasPerm(user, "camera.view");
  const { data: cameras, isFetching: camerasLoading, isError: camerasFailed } = useCamerasQuery(undefined, {
    skip: !canViewCameras,
  });
  const [setRecording, recordingState] = useSetCameraRecordingMutation();
  const scopedCameras = cameras?.filter((camera) => camera.organization_id === currentData?.organization.id);
  const destinationChanged = changes.recording_folder !== undefined
    && changes.recording_folder !== currentData?.recording_folder;
  const errors = error && "data" in error
    ? error.data as Partial<Record<keyof StorageFolders, string[]>> | undefined
    : undefined;

  return (
    <Stack spacing={2} sx={{ maxWidth: 720 }}>
      <Typography variant="h4">{copy.title}</Typography>
      {data && data.organizations.length > 1 && (
        <TextField
          select
          size="small"
          label={copy.organization}
          value={organization ?? data.organization.id}
          disabled={isSaving}
          onChange={(event) => {
            setOrganization(Number(event.target.value));
            setChanges({});
            reset();
          }}
          sx={{ maxWidth: 320 }}
        >
          {data.organizations.map((item) => (
            <MenuItem key={item.id} value={item.id}>{item.name}</MenuItem>
          ))}
        </TextField>
      )}
      {isError && <Alert severity="error">{copy.loadFailed}</Alert>}
      {!currentData && isFetching && <CircularProgress size={24} aria-label={copy.title} />}
      {currentData && (
        <Card variant="outlined">
          <CardContent>
            <Stack
              component="form"
              spacing={2}
              onSubmit={async (event) => {
                event.preventDefault();
                try {
                  await updateSettings({ organization: currentData.organization.id, folders: changes }).unwrap();
                  setChanges({});
                } catch {
                  // Keep unsaved input available for correction.
                }
              }}
            >
              <Box>
                <Typography variant="subtitle2">{copy.path}</Typography>
                <Typography component="code" dir="ltr" sx={{ display: "block", overflowWrap: "anywhere", textAlign: "start" }}>
                  {currentData.storage_root}
                </Typography>
              </Box>
              <Typography variant="body2" color="text.secondary">{copy.instructions}</Typography>
              {folderFields.map((field) => (
                <StorageFolderField
                  key={field}
                  label={copy[field]}
                  value={changes[field] ?? (field === "recording_folder" ? currentData.active_recording_path : currentData[field])}
                  defaultPath={field === "recording_folder" ? currentData.default_recording_folder : undefined}
                  required={field === "export_folder" || field === "snapshot_folder"}
                  organization={currentData.organization.id}
                  disabled={isSaving}
                  error={Boolean(errors?.[field])}
                  helperText={errors?.[field]?.join(" ") || (field === "rule_folder" ? copy.ruleHint
                    : field === "recording_folder" ? <>
                      {t(user?.is_superuser ? "storage.recordingAbsoluteHint" : "storage.recordingFolderHint")}
                      {" "}<bdi dir="ltr">{currentData.default_recording_path}</bdi>
                    </>
                      : undefined)}
                  onChange={(value) => {
                    reset();
                    setChanges((previous) => ({ ...previous, [field]: value }));
                  }}
                />
              ))}
              {error && <Alert severity="error">{copy.saveFailed}</Alert>}
              {isSuccess && <Alert severity="success">{copy.saved}</Alert>}
              <Button
                type="submit"
                variant="contained"
                disabled={isSaving || Object.keys(changes).length === 0}
                sx={{ alignSelf: "flex-start" }}
              >
                {copy.save}
              </Button>
            </Stack>
          </CardContent>
        </Card>
      )}
      {currentData && canViewCameras && (
        <Card variant="outlined">
          <CardContent>
            <Stack spacing={1}>
              <Typography variant="h6">{t("storage.recordingCameras")}</Typography>
              {destinationChanged && <Alert severity="info">{t("storage.saveFolderFirst")}</Alert>}
              {camerasLoading && <CircularProgress size={22} aria-label={t("storage.recordingCameras")} />}
              {camerasFailed && <Alert severity="error">{copy.loadFailed}</Alert>}
              {recordingState.isError && <Alert severity="error">{t("cameras.recordingError")}</Alert>}
              {scopedCameras?.length === 0 && <Typography color="text.secondary">{t("storage.noCameras")}</Typography>}
              {scopedCameras?.map((camera) => (
                <Stack key={camera.id} direction="row" alignItems="center" justifyContent="space-between"
                  spacing={2} sx={{ py: 0.5, borderBottom: "1px solid", borderColor: "divider" }}>
                  <Typography dir="auto">{camera.name}</Typography>
                  <Button size="small" variant="outlined" color={camera.is_recording ? "warning" : "primary"}
                    disabled={!canManageCameras || recordingState.isLoading || isSaving
                      || (!camera.is_recording && (!camera.enabled || destinationChanged))}
                    onClick={() => setRecording({ id: camera.id, enabled: !camera.is_recording })}>
                    {t(camera.is_recording ? "cameras.stopRecording" : "cameras.startRecording")}
                  </Button>
                </Stack>
              ))}
            </Stack>
          </CardContent>
        </Card>
      )}
    </Stack>
  );
}
