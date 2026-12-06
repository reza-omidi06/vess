import SearchIcon from "@mui/icons-material/Search";
import ExpandMoreIcon from "@mui/icons-material/ExpandMore";
import { Accordion, AccordionDetails, AccordionSummary, Alert, Box, Button, Chip, CircularProgress, List, ListItem, Stack, Typography } from "@mui/material";
import { useTranslation } from "react-i18next";

import { useDiscoverCamerasMutation, type DiscoveredCamera } from "../../api/endpointsCameraDiscovery";

export default function CameraDiscovery({ selectedHost, disabled, onSelect }: {
  selectedHost: string;
  disabled: boolean;
  onSelect: (device: DiscoveredCamera) => void;
}) {
  const { t } = useTranslation();
  const [discover, { data, isLoading, isError }] = useDiscoverCamerasMutation();
  const labels = new Map(data?.protocols.map((protocol) => [
    protocol.id, protocol.id === "nvr" ? t("cameras.nvrInventory") : protocol.label,
  ]));
  const unavailable = data?.protocols.filter(({ status }) => status === "unconfigured") ?? [];

  return (
    <Box component="section" aria-label={t("cameras.discovery")} sx={{
      border: "1px solid", borderColor: "divider", borderRadius: 2, p: 2,
    }}>
      <Stack spacing={1.5}>
        <Stack direction={{ xs: "column", sm: "row" }} alignItems={{ sm: "center" }} spacing={1.5}>
          <Box sx={{ flex: 1 }}>
            <Typography variant="subtitle1">{t("cameras.discovery")}</Typography>
            <Typography color="text.secondary" variant="body2">{t("cameras.discoveryHint")}</Typography>
          </Box>
          <Button variant="outlined" onClick={() => discover()} disabled={disabled || isLoading}
            startIcon={isLoading ? <CircularProgress size={16} /> : <SearchIcon />}>
            {t(isLoading ? "cameras.discovering" : "cameras.searchNetwork")}
          </Button>
        </Stack>
        {isError && <Alert severity="error">{t("cameras.discoveryFailed")}</Alert>}
        {data && (
          <>
            <Stack direction="row" spacing={1} useFlexGap flexWrap="wrap" aria-label={t("cameras.activeDiscoveryMethods")}>
              {data.protocols.filter(({ status }) => status !== "unconfigured").map(({ id, status }) => (
                <Chip key={id} size="small" variant="outlined"
                  color={status === "failed" ? "error" : status === "searched" ? "success" : "default"}
                  label={`${labels.get(id)} · ${t("cameras.discoveryStatus." + status)}`} />
              ))}
            </Stack>
            {data.devices.length ? (
              <List dense disablePadding aria-label={t("cameras.discoveredDevices")}
                sx={{ maxHeight: 250, overflowY: "auto" }}>
                {data.devices.map((device) => (
                  <ListItem key={device.host} divider disableGutters
                    sx={{ display: "flex", alignItems: "center", gap: 2, px: 0.5 }}>
                    <Box sx={{ flex: 1, minWidth: 0 }}>
                      <Typography dir="auto">{device.name || device.manufacturer || device.host}</Typography>
                      <Typography component="div" variant="caption" color="text.secondary" dir="auto">
                        {[
                          device.host, device.name ? device.manufacturer : undefined, device.model,
                          device.nvr_channel ? t("cameras.nvrChannel", { channel: device.nvr_channel }) : undefined,
                          ...device.protocols.map((name) => labels.get(name) ?? name),
                        ].filter(Boolean).join(" · ")}
                      </Typography>
                    </Box>
                    <Button size="small" variant={selectedHost === device.host ? "contained" : "text"}
                      disabled={disabled} onClick={() => onSelect(device)}>
                      {t(selectedHost === device.host ? "cameras.discoveredSelected" : "cameras.selectDiscovered")}
                    </Button>
                  </ListItem>
                ))}
              </List>
            ) : <Alert severity="info">{t("cameras.noDiscoveredDevices")}</Alert>}
            {unavailable.length > 0 && <Accordion disableGutters variant="outlined">
              <AccordionSummary expandIcon={<ExpandMoreIcon />}>{t("cameras.vendorDiscoveryMethods")}</AccordionSummary>
              <AccordionDetails>
                <Stack direction="row" spacing={1} useFlexGap flexWrap="wrap">
                  {unavailable.map(({ id }) => <Chip key={id} size="small" variant="outlined"
                    label={`${labels.get(id)} · ${t("cameras.discoveryStatus.unconfigured")}`} />)}
                </Stack>
              </AccordionDetails>
            </Accordion>}
          </>
        )}
      </Stack>
    </Box>
  );
}
