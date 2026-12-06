import { api } from "./api";

export interface StorageFolders {
  export_folder: string;
  snapshot_folder: string;
  rule_folder: string;
  recording_folder: string;
}

interface FolderEntry {
  name: string;
  path: string;
}

interface StorageDirectory {
  path: string;
  display_path: string;
  parent: string;
  volumes: FolderEntry[];
  children: FolderEntry[];
}

interface OrganizationOption {
  id: number;
  name: string;
}

interface StorageSettings extends StorageFolders {
  storage_root: string;
  default_recording_folder: string;
  default_recording_path: string;
  active_recording_path: string;
  organization: OrganizationOption;
  organizations: OrganizationOption[];
}

interface StorageFolderQuery {
  path: string;
  organization?: number;
  camera?: number;
}

const storageApi = api.enhanceEndpoints({ addTagTypes: ["StorageFolder"] }).injectEndpoints({
  endpoints: (build) => ({
    storageFolders: build.query<StorageDirectory, StorageFolderQuery>({
      query: (params) => ({ url: "/storage-settings/folders/", params }),
      providesTags: ["StorageFolder"],
    }),
    createStorageFolder: build.mutation<FolderEntry, StorageFolderQuery & { name: string }>({
      query: ({ path, name, organization, camera }) => ({
        url: "/storage-settings/folders/",
        method: "POST",
        params: { organization, camera },
        body: { path, name },
      }),
      invalidatesTags: (result) => result ? ["StorageFolder"] : [],
    }),
    storageSettings: build.query<StorageSettings, number | undefined>({
      query: (organization) => ({
        url: "/storage-settings/",
        params: organization === undefined ? undefined : { organization },
      }),
    }),
    updateStorageSettings: build.mutation<
      StorageSettings,
      { organization: number; folders: Partial<StorageFolders> }
    >({
      query: ({ organization, folders }) => ({
        url: "/storage-settings/",
        params: { organization },
        method: "PATCH",
        body: folders,
      }),
      async onQueryStarted({ organization }, { dispatch, queryFulfilled }) {
        try {
          const { data } = await queryFulfilled;
          for (const queryArg of [organization, undefined]) {
            dispatch(storageApi.util.updateQueryData("storageSettings", queryArg, (current) => {
              if (current.organization.id === organization) Object.assign(current, data);
            }));
          }
        } catch {
          // The form shows the failed request and keeps the entered values.
        }
      },
    }),
  }),
});

export const {
  useCreateStorageFolderMutation, useStorageFoldersQuery, useStorageSettingsQuery, useUpdateStorageSettingsMutation,
} = storageApi;
