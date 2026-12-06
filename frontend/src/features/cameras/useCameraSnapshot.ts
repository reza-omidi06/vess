import { useEffect, useState } from "react";
import { useAppSelector } from "../../app/hooks";

export function useCameraSnapshot(cameraId: number | null, revision = 0) {
  const token = useAppSelector((state) => state.auth.access);
  const [snapshot, setSnapshot] = useState<{ cameraId: number; revision: number; url: string | null }>();

  useEffect(() => {
    if (cameraId === null) return;
    const controller = new AbortController();
    let objectUrl: string | null = null;
    const timeout = window.setTimeout(() => {
      controller.abort();
      setSnapshot({ cameraId, revision, url: null });
    }, 20000);
    fetch("/api/cameras/" + cameraId + "/snapshot/", {
      headers: token ? { Authorization: "Bearer " + token } : {},
      signal: controller.signal,
    })
      .then((response) => {
        if (!response.ok) throw new Error("Snapshot unavailable");
        return response.blob();
      })
      .then((image) => {
        if (controller.signal.aborted) return;
        objectUrl = URL.createObjectURL(image);
        setSnapshot({ cameraId, revision, url: objectUrl });
      })
      .catch(() => {
        if (!controller.signal.aborted) setSnapshot({ cameraId, revision, url: null });
      })
      .finally(() => window.clearTimeout(timeout));
    return () => {
      window.clearTimeout(timeout);
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [cameraId, revision, token]);

  if (!snapshot || snapshot.cameraId !== cameraId || snapshot.revision !== revision) return undefined;
  return snapshot.url;
}
