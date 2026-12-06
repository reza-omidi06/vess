import { useState, type FormEvent, type ReactNode } from "react";
import CreateNewFolderOutlinedIcon from "@mui/icons-material/CreateNewFolderOutlined";
import FolderOpenIcon from "@mui/icons-material/FolderOpen";
import {
  Alert, Button, CircularProgress, Dialog, DialogActions, DialogContent, DialogTitle,
  List, ListItemButton, ListItemIcon, ListItemText, MenuItem, Stack, TextField, Typography,
} from "@mui/material";
import { useTranslation } from "react-i18next";
import { useCreateStorageFolderMutation, useStorageFoldersQuery } from "../../api/endpointsStorage";

export default function StorageFolderField({
  label, helperText, value, onChange, organization, camera, disabled, error, required, defaultPath = "@default",
}: {
  label: string; helperText?: ReactNode; value: string; onChange: (value: string) => void; defaultPath?: string;
  organization?: number; camera?: number; disabled?: boolean; error?: boolean; required?: boolean;
}) {
  const { t } = useTranslation();
  const [path, setPath] = useState<string>();
  const [folderName, setFolderName] = useState<string>();
  const [createFolder, { isLoading: isCreating, error: creationError, reset: resetCreation }] = useCreateStorageFolderMutation();
  const { currentData: directory, isFetching, isError } = useStorageFoldersQuery(
    { path: path ?? "", organization, camera }, { skip: path === undefined },
  );
  const navigate = (nextPath?: string) => {
    setPath(nextPath);
    setFolderName(undefined);
    resetCreation();
  };
  const close = () => {
    if (!isCreating) navigate();
  };
  const create = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    event.stopPropagation();
    const name = folderName?.trim();
    if (!name || !directory || isFetching || isError || isCreating) return;
    try {
      const folder = await createFolder({ path: directory.path, name, organization, camera }).unwrap();
      navigate(folder.path);
    } catch {
      // Keep the name available for correction.
    }
  };
  const alreadyExists = creationError && "status" in creationError && creationError.status === 409;

  return (
    <>
      <Stack direction={{ xs: "column", sm: "row" }} alignItems={{ sm: "flex-start" }} spacing={1}>
        <TextField label={label} value={value} helperText={helperText} error={error} required={required}
          disabled={disabled} fullWidth inputProps={{ dir: "ltr", maxLength: 180 }}
          onChange={(event) => onChange(event.target.value)} />
        <Button type="button" variant="outlined" startIcon={<FolderOpenIcon />}
          disabled={disabled || camera === 0} onClick={() => navigate(value || defaultPath)}
          aria-label={`${t("storage.browse")} · ${label}`} sx={{ flexShrink: 0, minHeight: 44 }}>
          {t("storage.browse")}
        </Button>
      </Stack>
      <Dialog open={path !== undefined} onClose={close} maxWidth="sm" fullWidth>
        <DialogTitle>{t("storage.browse")} · {label}</DialogTitle>
        <DialogContent dividers>
          <Stack spacing={1}>
            {isError && <Alert severity="error" action={
              <Button onClick={() => navigate("@default")}>{t("storage.defaultRoot")}</Button>
            }>{t("storage.browseError")}</Alert>}
            {isFetching && <CircularProgress size={22} aria-label={t("storage.browse")} />}
            {directory && <>
              {directory.volumes.length > 1 && (
                <TextField select size="small" label={t("storage.volume")}
                  value={directory.path.split("/")[0]}
                  disabled={isCreating} onChange={(event) => navigate(event.target.value)}>
                  {directory.volumes.map((entry) => (
                    <MenuItem key={entry.path} value={entry.path}><bdi dir="ltr">{entry.name}</bdi></MenuItem>
                  ))}
                </TextField>
              )}
              <Typography component="code" dir="ltr" sx={{ overflowWrap: "anywhere" }}>
                {directory.display_path}
              </Typography>
              <Stack direction="row" spacing={1}>
                {directory.parent && <Button disabled={isCreating}
                  onClick={() => navigate(directory.parent)}>{t("storage.parentFolder")}</Button>}
                {folderName === undefined && (
                  <Button startIcon={<CreateNewFolderOutlinedIcon />} disabled={isFetching || isError}
                    onClick={() => setFolderName("")}>{t("storage.newFolder")}</Button>
                )}
              </Stack>
              {folderName !== undefined && (
                <Stack component="form" direction={{ xs: "column", sm: "row" }} spacing={1} onSubmit={create}>
                  <TextField size="small" autoFocus fullWidth label={t("storage.folderName")}
                    value={folderName} disabled={isCreating} inputProps={{ dir: "auto", maxLength: 180 }}
                    onChange={(event) => { setFolderName(event.target.value); resetCreation(); }} />
                  <Button type="submit" variant="outlined" sx={{ flexShrink: 0 }}
                    disabled={isCreating || isFetching || isError || !folderName.trim()}>
                    {t("storage.createFolder")}
                  </Button>
                </Stack>
              )}
              {creationError && <Alert severity="error">{t(alreadyExists ? "storage.folderExists" : "storage.createFolderError")}</Alert>}
              <List dense disablePadding aria-label={t("storage.browse")}>
                {directory.children.map((entry) => (
                  <ListItemButton key={entry.path} disabled={isCreating} onClick={() => navigate(entry.path)}>
                    <ListItemIcon><FolderOpenIcon /></ListItemIcon>
                    <ListItemText primary={<bdi>{entry.name}</bdi>} />
                  </ListItemButton>
                ))}
              </List>
              {!directory.children.length && (
                <Typography color="text.secondary">{t("storage.noSubfolders")}</Typography>
              )}
            </>}
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button disabled={isCreating} onClick={close}>{t("common.cancel")}</Button>
          <Button variant="contained" disabled={!directory || isFetching || isError || isCreating} onClick={() => {
            if (directory) onChange(directory.path);
            close();
          }}>{t("storage.chooseFolder")}</Button>
        </DialogActions>
      </Dialog>
    </>
  );
}
