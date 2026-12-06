import { api } from "./api";
import type {
  AppUser,
  Camera,
  DashboardSummary,
  Paginated,
  Recording,
  RecordingSchedule,
  Role,
  VmsEvent,
} from "./types";

const list = <T>(r: Paginated<T> | T[]): T[] => (Array.isArray(r) ? r : r.results);

export const endpoints = api.injectEndpoints({
  endpoints: (build) => ({
    // ---- Auth ----
    login: build.mutation<
      { access: string; refresh: string; user: any },
      { username: string; password: string }
    >({
      query: (body) => ({ url: "/auth/token/", method: "POST", body }),
    }),
    me: build.query<any, void>({ query: () => "/auth/me" }),
    permissionCatalog: build.query<{ code: string; label: string }[], void>({
      query: () => "/auth/permissions",
    }),

    // ---- Dashboard ----
    dashboardSummary: build.query<DashboardSummary, void>({
      query: () => "/dashboard/summary",
      providesTags: ["Summary"],
    }),
    eventsTimeseries: build.query<{ hour: string; count: number }[], void>({
      query: () => "/dashboard/events-timeseries",
      providesTags: ["Summary"],
    }),

    // ---- Cameras ----
    cameras: build.query<Camera[], void>({
      query: () => "/cameras/",
      transformResponse: list<Camera>,
      providesTags: ["Camera"],
    }),
    camera: build.query<Camera, number>({
      query: (id) => `/cameras/${id}/`,
      providesTags: ["Camera"],
    }),
    createCamera: build.mutation<Camera, Partial<Camera>>({
      query: (body) => ({ url: "/cameras/", method: "POST", body }),
      invalidatesTags: ["Camera"],
    }),
    updateCamera: build.mutation<Camera, { id: number; body: Partial<Camera> }>({
      query: ({ id, body }) => ({ url: `/cameras/${id}/`, method: "PATCH", body }),
      invalidatesTags: ["Camera"],
    }),
    deleteCamera: build.mutation<void, number>({
      query: (id) => ({ url: `/cameras/${id}/`, method: "DELETE" }),
      invalidatesTags: ["Camera"],
    }),
    testCamera: build.mutation<{ reachable: boolean; source: string }, number>({
      query: (id) => ({ url: `/cameras/${id}/test/`, method: "POST" }),
    }),
    identifyCamera: build.mutation<Camera, number>({
      query: (id) => ({ url: `/cameras/${id}/identify/`, method: "POST" }),
      invalidatesTags: ["Camera"],
    }),
    setCameraRecording: build.mutation<Camera, { id: number; enabled: boolean }>({
      query: ({ id, enabled }) => ({
        url: `/cameras/${id}/recording/`, method: "POST", body: { enabled },
      }),
      invalidatesTags: ["Camera", "Summary", "Schedule"],
    }),
    ptz: build.mutation<
      { ok: boolean },
      { id: number; action: string; pan?: number; tilt?: number; zoom?: number; token?: string }
    >({
      query: ({ id, ...body }) => ({ url: `/cameras/${id}/ptz/`, method: "POST", body }),
    }),
    onvifDiscover: build.mutation<{ devices: any[] }, { timeout?: number }>({
      query: (body) => ({ url: "/cameras/onvif/discover", method: "POST", body }),
    }),
    onvifProbe: build.mutation<
      { info: any; rtsp_url: string | null },
      { host: string; port: number; username: string; password: string }
    >({
      query: (body) => ({ url: "/cameras/onvif/probe", method: "POST", body }),
    }),

    // ---- Schedules ----
    schedules: build.query<RecordingSchedule[], void>({
      query: () => "/recording-schedules/",
      transformResponse: list<RecordingSchedule>,
      providesTags: ["Schedule"],
    }),
    createSchedule: build.mutation<RecordingSchedule, Partial<RecordingSchedule>>({
      query: (body) => ({ url: "/recording-schedules/", method: "POST", body }),
      invalidatesTags: ["Schedule", "Camera", "Summary"],
    }),
    updateSchedule: build.mutation<
      RecordingSchedule,
      { id: number; body: Partial<RecordingSchedule> }
    >({
      query: ({ id, body }) => ({
        url: `/recording-schedules/${id}/`,
        method: "PATCH",
        body,
      }),
      invalidatesTags: ["Schedule", "Camera", "Summary"],
    }),

    // ---- Recordings ----
    recordings: build.query<Recording[], { camera?: number; after?: string; before?: string }>({
      query: (params) => ({ url: "/recordings/", params }),
      transformResponse: list<Recording>,
      providesTags: ["Recording"],
    }),
    createExport: build.mutation<
      any,
      { camera: number; start: string; end: string; note?: string }
    >({
      query: (body) => ({ url: "/exports/", method: "POST", body }),
    }),

    // ---- Events ----
    events: build.query<VmsEvent[], { acknowledged?: boolean; camera?: number } | void>({
      query: (params) => ({ url: "/events/", params: params || undefined }),
      transformResponse: list<VmsEvent>,
      providesTags: ["Event"],
    }),
    acknowledgeEvent: build.mutation<VmsEvent, number>({
      query: (id) => ({ url: `/events/${id}/acknowledge/`, method: "POST" }),
      invalidatesTags: ["Event", "Summary"],
    }),
    clearEvent: build.mutation<VmsEvent, number>({
      query: (id) => ({ url: `/events/${id}/clear/`, method: "POST" }),
      invalidatesTags: ["Event", "Summary"],
    }),
    acknowledgeAll: build.mutation<{ acknowledged: number }, void>({
      query: () => ({ url: "/events/acknowledge_all/", method: "POST" }),
      invalidatesTags: ["Event", "Summary"],
    }),
    clearAllEvents: build.mutation<{ archived: number; archive_batch: string | null }, void>({
      query: () => ({ url: "/events/clear-all/", method: "POST" }),
      invalidatesTags: (result) => (result ? ["Event", "Summary"] : []),
    }),
    restoreEventArchive: build.mutation<{ restored: number }, string>({
      query: (archiveBatch) => ({
        url: "/events/restore-archive/", method: "POST", body: { archive_batch: archiveBatch },
      }),
      invalidatesTags: (result) => (result ? ["Event", "Summary"] : []),
    }),

    // ---- Users & Roles ----
    users: build.query<AppUser[], void>({
      query: () => "/users/",
      transformResponse: list<AppUser>,
      providesTags: ["User"],
    }),
    createUser: build.mutation<AppUser, Partial<AppUser>>({
      query: (body) => ({ url: "/users/", method: "POST", body }),
      invalidatesTags: ["User"],
    }),
    updateUser: build.mutation<AppUser, { id: number; body: Partial<AppUser> }>({
      query: ({ id, body }) => ({ url: `/users/${id}/`, method: "PATCH", body }),
      invalidatesTags: ["User"],
    }),
    deleteUser: build.mutation<void, number>({
      query: (id) => ({ url: `/users/${id}/`, method: "DELETE" }),
      invalidatesTags: ["User"],
    }),
    roles: build.query<Role[], void>({
      query: () => "/roles/",
      transformResponse: list<Role>,
      providesTags: ["Role"],
    }),
    createRole: build.mutation<Role, Partial<Role>>({
      query: (body) => ({ url: "/roles/", method: "POST", body }),
      invalidatesTags: ["Role"],
    }),
    updateRole: build.mutation<Role, { id: number; body: Partial<Role> }>({
      query: ({ id, body }) => ({ url: `/roles/${id}/`, method: "PATCH", body }),
      invalidatesTags: ["Role"],
    }),
    deleteRole: build.mutation<void, number>({
      query: (id) => ({ url: `/roles/${id}/`, method: "DELETE" }),
      invalidatesTags: ["Role"],
    }),
  }),
  overrideExisting: false,
});

export const {
  useLoginMutation,
  useMeQuery,
  usePermissionCatalogQuery,
  useDashboardSummaryQuery,
  useEventsTimeseriesQuery,
  useCamerasQuery,
  useCameraQuery,
  useCreateCameraMutation,
  useUpdateCameraMutation,
  useDeleteCameraMutation,
  useTestCameraMutation,
  useIdentifyCameraMutation,
  useSetCameraRecordingMutation,
  usePtzMutation,
  useOnvifDiscoverMutation,
  useOnvifProbeMutation,
  useSchedulesQuery,
  useCreateScheduleMutation,
  useUpdateScheduleMutation,
  useRecordingsQuery,
  useCreateExportMutation,
  useEventsQuery,
  useAcknowledgeEventMutation,
  useClearEventMutation,
  useAcknowledgeAllMutation,
  useClearAllEventsMutation,
  useRestoreEventArchiveMutation,
  useUsersQuery,
  useCreateUserMutation,
  useUpdateUserMutation,
  useDeleteUserMutation,
  useRolesQuery,
  useCreateRoleMutation,
  useUpdateRoleMutation,
  useDeleteRoleMutation,
} = endpoints;
