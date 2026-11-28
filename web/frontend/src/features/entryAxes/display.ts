export function assemblyLabel(raw: string | null | undefined) {
  return raw
    ? (
        { hg38: "GRCh38", mm10: "GRCm38", mm39: "GRCm39" } as Record<
          string,
          string
        >
      )[raw] || raw
    : "—";
}
export function bindingLabel(raw: string | null | undefined) {
  return raw
    ? (
        {
          "nonBSJ supported": "non-BSJ-supported",
          "BSJ supported": "BSJ-supported",
        } as Record<string, string>
      )[raw] || raw
    : "—";
}
export function multiValueLabel(raw: string | null | undefined) {
  return raw ? raw.replace(/,\s*/g, ", ") : "—";
}
export function records(n: number) {
  return `${n.toLocaleString()} ${n === 1 ? "record" : "records"}`;
}
