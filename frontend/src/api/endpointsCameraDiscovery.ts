import { api } from "./api";

export interface DiscoveredCamera {
  host: string;
  protocols: string[];
  name?: string;
  manufacturer?: string;
  model?: string;
  onvif_port?: number;
  onvif_service?: string;
  rtsp_port?: number;
  rtsp_path?: string;
  nvr_channel?: number;
}

interface DiscoveryProtocol {
  id: string;
  label: string;
  status: "searched" | "unconfigured" | "failed";
}

export interface CameraCapabilities {
  profiles: number;
  services: ("analytics" | "events" | "ptz")[];
}

export const { useDiscoverCamerasMutation, useReadCameraStreamMutation, useTestCameraConnectionMutation } = api.injectEndpoints({
  endpoints: (build) => ({
    discoverCameras: build.mutation<{ devices: DiscoveredCamera[]; protocols: DiscoveryProtocol[] }, void>({
      query: () => ({ url: "/cameras/discover/", method: "POST", body: {} }),
    }),
    readCameraStream: build.mutation<
      { info: { manufacturer?: string; model?: string }; rtsp_url: string | null; capabilities: CameraCapabilities },
      { host: string; port: number; username: string; password: string; camera?: number; endpoint?: string }
    >({
      query: (body) => ({ url: "/cameras/onvif/probe", method: "POST", body }),
    }),
    testCameraConnection: build.mutation<{ reachable: boolean }, {
      camera?: number; host: string; port: number; path: string; rtsp_url: string;
      username: string; password: string; transport: string;
    }>({
      query: (body) => ({ url: "/cameras/test-connection/", method: "POST", body }),
    }),
  }),
});
