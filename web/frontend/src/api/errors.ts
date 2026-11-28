export function apiErrorMessage(
  error: unknown,
  fallback = "Request failed.",
): string {
  const response = (
    error as { response?: { data?: { detail?: unknown } } } | null
  )?.response;
  const detail = response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => (typeof item?.msg === "string" ? item.msg : ""))
      .filter(Boolean);
    if (messages.length) return messages.join(" ");
  }
  if (
    detail &&
    typeof detail === "object" &&
    "message" in detail &&
    typeof detail.message === "string"
  )
    return detail.message;
  return fallback;
}
