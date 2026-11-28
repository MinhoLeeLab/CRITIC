import { DBStats, VerifiedStatistics } from "../api/client";
import { useJson } from "../features/entryAxes/useJson";
function state<T>(data: T | null, error: string | null) {
  return error
    ? { status: "error" as const, data: null, error }
    : data
      ? { status: "success" as const, data, error: null }
      : { status: "loading" as const, data: null, error: null };
}
export function useStatistics(releaseId?: string) {
  const params: Record<string, string> = releaseId
    ? { release_id: releaseId }
    : {};
  const base = useJson<DBStats>("/api/v2/stats/summary", params);
  const extra = useJson<DBStats>("/api/v2/stats/summary", {
    ...params,
    include_verified: "true",
  });
  return {
    base: state(base.data, base.error),
    verified: state<VerifiedStatistics>(
      extra.data?.verified_statistics || null,
      extra.error ||
        (extra.data && !extra.data.verified_statistics
          ? "Verified statistics unavailable"
          : null),
    ),
  };
}
