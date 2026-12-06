import type { AnalyticsRule, Camera } from "../../api/types";
import type { Line, Rectangle } from "./RuleAreaPicker";
import type { RuleNotifications, RuleSeverity } from "./RuleResponse";
import { findRuleBrand } from "./ruleCatalog";

export const cameraRuleKinds = ["motion", "tripwire", "object_change", "offline", "alpr"] as const;
export type CameraRuleKind = (typeof cameraRuleKinds)[number];
export type Direction = "both" | "a-to-b" | "b-to-a";
export type ScheduleWindow = { day: number; start: string; end: string };

export function isCameraRuleKind(kind: string): kind is CameraRuleKind {
  return cameraRuleKinds.some((value) => value === kind);
}

export function cameraBrand(camera?: Camera) {
  const catalog = findRuleBrand(camera?.manufacturer);
  const name = camera?.manufacturer?.trim();
  return catalog.id === "generic" && name
    ? { ...catalog, id: name.toLocaleLowerCase(), label: name, documentationLinks: [] }
    : catalog;
}

function geometry(config: Record<string, unknown>, key: string): Rectangle[] {
  const value = config[key];
  return Array.isArray(value) ? value.filter((item): item is Rectangle =>
    Array.isArray(item) && item.length === 4 && item.every((part) => typeof part === "number"),
  ) : [];
}

function notificationSettings(value: unknown): RuleNotifications {
  const settings = value && typeof value === "object" ? value as Partial<RuleNotifications> : {};
  return { in_app: settings.in_app !== false, sms: settings.sms === true, phone: settings.phone ?? "", message: settings.message ?? "" };
}

export function ruleDefaults(kind: CameraRuleKind) {
  return {
    interval: kind === "tripwire" || kind === "object_change" ? 5 : 15,
    duration: kind === "offline" ? 30 : kind === "object_change" ? 10 : 0,
    change: kind === "object_change" ? 25 : 5,
    threshold: 25,
  };
}

export function cameraRuleEditorState(rule?: AnalyticsRule) {
  const config = rule?.config ?? {};
  const wasExternal = rule?.kind === "external";
  const existingKind = rule?.kind ?? "";
  const kind: CameraRuleKind | "" = isCameraRuleKind(existingKind) ? existingKind
    : wasExternal && ["removed", "object-removal", "object_change"].includes(String(config.template)) ? "object_change"
    : wasExternal && config.template === "anpr" ? "alpr"
    : "";
  const defaults = ruleDefaults(kind || "motion");
  const legacyArea = geometry({ legacy: [config.region] }, "legacy");
  return {
    cameraId: rule?.camera ?? 0,
    kind: kind as CameraRuleKind | "",
    custom: config.custom === true,
    name: typeof config.name === "string" ? config.name : "",
    severity: (config.severity ?? "warning") as RuleSeverity,
    enabled: !rule || wasExternal || rule.enabled,
    saveSnapshot: config.save_snapshot !== false || wasExternal,
    saveClip: config.save_clip === true,
    clipSeconds: Number(config.clip_seconds ?? 10),
    cropSnapshot: config.crop_snapshot === true,
    actions: notificationSettings(config.actions),
    interval: wasExternal ? defaults.interval : rule?.interval_seconds ?? defaults.interval,
    cooldown: Number(config.cooldown_seconds ?? 60),
    duration: Number(wasExternal ? defaults.duration : config.min_active_seconds ?? defaults.duration),
    change: Number(config.min_changed_percent ?? defaults.change),
    threshold: Number(config.pixel_threshold ?? defaults.threshold),
    plateConfidence: Number(config.min_confidence ?? 75),
    watchlistOnly: config.watchlist_only === true,
    direction: (config.direction ?? "both") as Direction,
    regions: "regions" in config ? geometry(config, "regions") : legacyArea,
    exclusions: geometry(config, "exclusions"),
    lines: Array.isArray(config.lines) ? config.lines as Line[]
      : Array.isArray(config.line) && config.line.length === 2 ? [config.line as Line] : [],
    schedule: Array.isArray(config.schedule) ? config.schedule as ScheduleWindow[] : [],
    folder: String(config.output_folder ?? ""),
  };
}
