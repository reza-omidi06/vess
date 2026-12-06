import { api, API_BASE } from "./api";
import type { Paginated } from "./types";

export type Direction = "in" | "out";

export interface AttendanceDevice {
  id: number;
  name: string;
  ip_address: string;
  direction: Direction | "both";
  enabled: boolean;
  api_endpoint: string;
  api_has_token: boolean;
}

export interface AttendanceLog {
  id: number;
  device: number;
  device_name: string;
  device_ip: string;
  person_code: string;
  person_name: string;
  direction: Direction;
  occurred_at: string;
}

interface AttendanceFilters {
  page: number;
  device?: string;
  direction?: Direction;
  date_from?: string;
  date_to?: string;
}

type AttendanceReport = Paginated<AttendanceLog> & {
  totals: { entries: number; exits: number; people_in: number; people_out: number };
};

export interface ImportResult {
  imported: number;
  duplicates: number;
}

type DeviceInput = Pick<AttendanceDevice, "name" | "ip_address" | "direction" | "enabled">;
type DeviceApiInput = Pick<AttendanceDevice, "api_endpoint"> & { api_token?: string };

export function attendanceIngestUrl(deviceId: number): string {
  const apiBase = API_BASE.replace(/\/+$/, "");
  return new URL(`${apiBase}/attendance-devices/${deviceId}/ingest/`, window.location.href).href;
}

const attendance = api.enhanceEndpoints({ addTagTypes: ["AttendanceDevice", "AttendanceLog"] }).injectEndpoints({
  endpoints: (build) => ({
    attendanceDevices: build.query<AttendanceDevice[], void>({
      query: () => "/attendance-devices/",
      providesTags: ["AttendanceDevice"],
    }),
    saveAttendanceDevice: build.mutation<AttendanceDevice, DeviceInput & { id?: number }>({
      query: ({ id, ...body }) => id
        ? { url: `/attendance-devices/${id}/`, method: "PATCH", body }
        : { url: "/attendance-devices/", method: "POST", body },
      invalidatesTags: ["AttendanceDevice", "AttendanceLog"],
    }),
    saveAttendanceApi: build.mutation<AttendanceDevice, DeviceApiInput & { id: number }>({
      query: ({ id, ...body }) => ({ url: `/attendance-devices/${id}/`, method: "PATCH", body }),
      invalidatesTags: ["AttendanceDevice"],
    }),
    testAttendanceApi: build.mutation<{ records: number }, number>({
      query: (id) => ({ url: `/attendance-devices/${id}/test-api/`, method: "POST" }),
    }),
    importAttendanceApi: build.mutation<ImportResult, number>({
      query: (id) => ({ url: `/attendance-devices/${id}/import-api/`, method: "POST" }),
      invalidatesTags: ["AttendanceLog"],
    }),
    attendanceReport: build.query<AttendanceReport, AttendanceFilters>({
      query: (params) => ({ url: "/attendance-logs/", params }),
      providesTags: ["AttendanceLog"],
    }),
    importAttendance: build.mutation<ImportResult, { id: number; file: File }>({
      query: ({ id, file }) => {
        const body = new FormData();
        body.append("file", file);
        return { url: `/attendance-devices/${id}/ingest/`, method: "POST", body };
      },
      invalidatesTags: ["AttendanceLog"],
    }),
  }),
});

export const {
  useAttendanceDevicesQuery, useAttendanceReportQuery, useImportAttendanceMutation, useSaveAttendanceDeviceMutation,
  useSaveAttendanceApiMutation, useTestAttendanceApiMutation, useImportAttendanceApiMutation,
} = attendance;
