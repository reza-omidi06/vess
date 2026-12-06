import { useEffect, useRef, useState } from "react";
import { Alert, Box, Button, Chip, CircularProgress, Stack, ToggleButton, ToggleButtonGroup, Typography } from "@mui/material";
import RefreshIcon from "@mui/icons-material/Refresh";
import { useTranslation } from "react-i18next";

import { useCameraSnapshot } from "../cameras/useCameraSnapshot";

export type Point = [number, number];
export type Line = [Point, Point];
export type Rectangle = [number, number, number, number];
type DrawMode = "include" | "exclude";

const scale = 1000;
const limit = 12;

function rectangle(a: Point, b: Point): Rectangle {
  return [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[0], b[0]), Math.max(a[1], b[1])];
}

function rectAttrs([left, top, right, bottom]: Rectangle) {
  return { x: left * scale, y: top * scale, width: (right - left) * scale, height: (bottom - top) * scale };
}

const unit = (value: number) => Math.min(1, Math.max(0, value));

export default function RuleAreaPicker({
  cameraId, regions, exclusions, lines, lineMode, objectMode = false, plateMode = false, reference, onRegion, onLine, onClear, onUndo,
}: {
  cameraId: number;
  regions: Rectangle[];
  exclusions: Rectangle[];
  lines: Line[];
  lineMode: boolean;
  objectMode?: boolean;
  plateMode?: boolean;
  reference?: { image?: string; busy: boolean; ready: boolean; capture: () => void };
  onRegion: (area: Rectangle, mode: DrawMode) => void;
  onLine: (line: Line) => void;
  onClear: () => void;
  onUndo: (mode: DrawMode) => void;
}) {
  const { t } = useTranslation();
  const [revision, setRevision] = useState(0);
  const [mode, setMode] = useState<DrawMode>("include");
  const [smallSelection, setSmallSelection] = useState(false);
  const preview = useCameraSnapshot(reference ? null : cameraId, revision);
  const snapshot = reference ? reference.image : preview;
  const anchor = useRef<Point | null>(null);
  const cursor = useRef<Point>([0.5, 0.5]);
  const pointer = useRef<{ id: number; point: Point } | null>(null);
  const pending = useRef<number | null>(null);
  const draftShape = useRef<SVGElement | null>(null);
  const marker = useRef<SVGCircleElement | null>(null);

  useEffect(() => () => {
    if (pending.current !== null) cancelAnimationFrame(pending.current);
  }, []);

  const drawPreview = () => {
    if (pending.current !== null) return;
    pending.current = requestAnimationFrame(() => {
      pending.current = null;
      const start = anchor.current ?? pointer.current?.point;
      const shape = draftShape.current;
      if (!shape) return;
      shape.setAttribute("visibility", start ? "visible" : "hidden");
      if (!start) return;
      const next = cursor.current;
      const attrs = lineMode
        ? { x1: start[0] * scale, y1: start[1] * scale, x2: next[0] * scale, y2: next[1] * scale }
        : rectAttrs(rectangle(start, next));
      for (const [key, value] of Object.entries(attrs)) shape.setAttribute(key, String(value));
    });
  };

  const cancel = () => {
    anchor.current = null;
    pointer.current = null;
    setSmallSelection(false);
    drawPreview();
  };

  const locate = (event: React.PointerEvent): Point => {
    const box = event.currentTarget.getBoundingClientRect();
    return [unit((event.clientX - box.left) / box.width), unit((event.clientY - box.top) / box.height)];
  };

  const commit = (start: Point, end: Point) => {
    const area = rectangle(start, end);
    const valid = lineMode
      ? Math.hypot(end[0] - start[0], end[1] - start[1]) >= 0.02
      : area[2] - area[0] >= 0.01 && area[3] - area[1] >= 0.01;
    if (!valid) {
      setSmallSelection(true);
      anchor.current = start;
    } else {
      anchor.current = null;
      setSmallSelection(false);
      if (lineMode) {
        if (lines.length < limit) onLine([start, end]);
      }
      else if (objectMode || plateMode || (mode === "include" ? regions : exclusions).length < limit) onRegion(area, mode);
    }
    drawPreview();
  };

  const onKey = (event: React.KeyboardEvent) => {
    const [x, y] = cursor.current;
    const step = event.shiftKey ? 0.05 : 0.01;
    if (event.key === "Escape") {
      if (anchor.current === null) return;
      event.stopPropagation();
      cancel();
    } else if (event.key === " " || event.key === "Enter") {
      if (anchor.current) commit(anchor.current, cursor.current);
      else anchor.current = cursor.current;
    } else {
      const offsets: Record<string, Point> = {
        ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step],
      };
      const offset = offsets[event.key];
      if (!offset) return;
      cursor.current = [unit(x + offset[0]), unit(y + offset[1])];
    }
    event.preventDefault();
    marker.current?.setAttribute("cx", String(cursor.current[0] * scale));
    marker.current?.setAttribute("cy", String(cursor.current[1] * scale));
    marker.current?.setAttribute("visibility", "visible");
    drawPreview();
  };

  const total = lineMode ? lines.length : regions.length + exclusions.length;
  const selectedColor = mode === "include" || lineMode ? "#66c2ff" : "#ffbc5d";
  const label = t(lineMode ? "rules.drawLine" : objectMode ? "rules.objectArea" : plateMode ? "rules.plateArea" : "events.motionRegion");
  const canUndo = lineMode ? lines.length > 0 : (mode === "include" ? regions : exclusions).length > 0;
  const pendingImage = reference ? reference.busy : snapshot === undefined;
  return (
    <Stack spacing={1}>
      <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>
        <Typography variant="subtitle2" sx={{ flex: 1 }}>{label}</Typography>
        {total > 0 && <Chip size="small" variant="outlined" label={t(lineMode ? "rules.lineCount" : "rules.regionCount", { count: total })} />}
        <Button size="small" onClick={() => { cancel(); onUndo(mode); }} disabled={!snapshot || !canUndo}>{t("rules.undoShape")}</Button>
        <Button size="small" onClick={() => { cancel(); onClear(); }} disabled={!snapshot || !total}>
          {t(lineMode ? "rules.clearLines" : "events.resetRegion")}
        </Button>
        <Button size="small" variant="outlined" startIcon={<RefreshIcon />} disabled={reference?.busy} onClick={() => {
          cancel();
          if (reference) reference.capture();
          else setRevision((value) => value + 1);
        }}>
          {t(reference ? "rules.captureReference" : "events.refreshImage")}
        </Button>
      </Stack>
      {!lineMode && !objectMode && !plateMode && (
        <ToggleButtonGroup exclusive size="small" value={mode} onChange={(_, next: DrawMode | null) => {
          if (next) { cancel(); setMode(next); }
        }} aria-label={t("rules.areaType")}>
          <ToggleButton value="include">{t("rules.includeRegion")}</ToggleButton>
          <ToggleButton value="exclude">{t("rules.excludeRegion")}</ToggleButton>
        </ToggleButtonGroup>
      )}
      {snapshot ? (
        <Box sx={{ position: "relative", maxWidth: "100%", width: "fit-content", alignSelf: "center", lineHeight: 0 }}>
          <img alt={label} draggable={false} src={snapshot} style={{ maxWidth: "100%", maxHeight: "min(46vh, 430px)", display: "block" }} />
          <Box role="group" aria-label={label} aria-describedby="rule-area-help" tabIndex={0} onKeyDown={onKey}
            onBlur={() => marker.current?.setAttribute("visibility", "hidden")}
            onPointerDown={(event) => {
              if (!event.isPrimary || event.button !== 0) return;
              event.currentTarget.focus({ preventScroll: true });
              event.currentTarget.setPointerCapture(event.pointerId);
              cursor.current = locate(event);
              pointer.current = { id: event.pointerId, point: cursor.current };
              marker.current?.setAttribute("visibility", "hidden");
              drawPreview();
            }}
            onPointerMove={(event) => {
              if (!event.isPrimary || (!anchor.current && !pointer.current)) return;
              cursor.current = locate(event);
              drawPreview();
            }}
            onPointerUp={(event) => {
              if (pointer.current?.id !== event.pointerId) return;
              const start = pointer.current.point;
              cursor.current = locate(event);
              pointer.current = null;
              if (anchor.current) commit(anchor.current, cursor.current);
              else if (Math.hypot(cursor.current[0] - start[0], cursor.current[1] - start[1]) >= 0.015) commit(start, cursor.current);
              else { anchor.current = start; drawPreview(); }
            }}
            onPointerCancel={cancel}
            sx={{ position: "absolute", inset: 0, touchAction: "none", cursor: "crosshair", outlineOffset: 3 }}
          >
            <svg aria-hidden="true" viewBox="0 0 1000 1000" preserveAspectRatio="none" style={{ width: "100%", height: "100%", pointerEvents: "none" }}>
              {[[regions, "#66c2ff"], [exclusions, "#ffbc5d"]].map(([areas, color], group) =>
                (areas as Rectangle[]).map((area, i) => <rect key={group + ":" + i} {...rectAttrs(area)}
                  fill={String(color)} fillOpacity=".22" stroke={String(color)} strokeWidth="2" vectorEffect="non-scaling-stroke" />)
              )}
              {lines.map((line, i) => (
                <g key={i}>
                  <line x1={line[0][0] * scale} y1={line[0][1] * scale} x2={line[1][0] * scale} y2={line[1][1] * scale}
                    stroke={i % 2 ? "#ffc26b" : "#66c2ff"} strokeWidth="3" vectorEffect="non-scaling-stroke" />
                  {lineSideLabels(line, i + 1)}
                </g>
              ))}
              {lineMode
                ? <line ref={(node) => { draftShape.current = node; }} stroke={selectedColor} strokeWidth="3" vectorEffect="non-scaling-stroke" visibility="hidden" />
                : <rect ref={(node) => { draftShape.current = node; }} fill={selectedColor} fillOpacity=".25" stroke={selectedColor}
                  strokeWidth="2" vectorEffect="non-scaling-stroke" visibility="hidden" />}
              <circle ref={marker} r="9" stroke="white" fill="none" strokeWidth="2" vectorEffect="non-scaling-stroke" visibility="hidden" />
            </svg>
          </Box>
        </Box>
      ) : pendingImage ? (
        <Box sx={{ textAlign: "center", p: 3 }}><CircularProgress size={26} aria-label={t("events.snapshotLoading")} /></Box>
      ) : reference ? (
        <Alert severity="info">{t(reference.ready ? "rules.referenceStored" : "rules.referenceRequired")}</Alert>
      ) : (
        <Alert severity="warning">{t("events.snapshotUnavailable")}</Alert>
      )}
      {snapshot && <Typography id="rule-area-help" variant="caption" color={smallSelection ? "error" : "text.secondary"}>
        {t(smallSelection ? "rules.selectionTooSmall" : lineMode && lines.length >= limit
          ? "rules.lineLimit" : objectMode ? "rules.objectDrawHelp" : "rules.drawHelp")}
      </Typography>}
    </Stack>
  );
}

function lineSideLabels([[x, y], [x2, y2]]: Line, number: number) {
  const dx = x2 - x, dy = y2 - y;
  const length = Math.hypot(dx, dy);
  if (!length) return null;
  const side = 0.045 / length;
  return [1, -1].map((sign) => (
    <text key={sign} x={unit((x + x2) / 2 + sign * dy * side) * scale}
      y={unit((y + y2) / 2 - sign * dx * side) * scale}
      fill="white" stroke="#1b2b3d" strokeWidth="3" paintOrder="stroke" fontSize="39" textAnchor="middle">
      {sign === 1 ? "A" : "B"}{number}
    </text>
  ));
}
