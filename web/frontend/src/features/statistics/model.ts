export type Analysis =
  "main_all" | "main_bsj" | "restricted_all" | "restricted_bsj";
export const analyses: Analysis[] = [
  "main_all",
  "main_bsj",
  "restricted_all",
  "restricted_bsj",
];
export interface DisplayMetric {
  value: number;
  unit: string;
  denominator: number | null;
  species_scope: string;
  source_id: string;
}
export interface FinalAnalysis {
  observed: number;
  null_mean: number;
  null_sd: number;
  fold: number | null;
  p_empirical_upper: number;
  exceedance_count: number;
  N_completed: number;
}
export interface DisplayStatistics {
  version: "display-v1";
  metrics: Record<string, DisplayMetric>;
  analyses: Record<Analysis, FinalAnalysis>;
  ensembles: Record<
    "all" | "bsj",
    { replicate_id: number; main: number; restricted: number }[]
  >;
  unavailable: Record<string, string>;
}
export interface ChartRow {
  panel: string;
  metric: string;
  species_scope: string;
  value: number;
  unit: string;
  denominator: number | null;
  source_id: string;
}
export const names: Record<Analysis, string> = {
  main_all: "Default · all protein-coding contacts",
  main_bsj: "Default · BSJ-supported contacts",
  restricted_all: "Evidence beyond profiling · all protein-coding contacts",
  restricted_bsj: "Evidence beyond profiling · BSJ-supported contacts",
};
export function histogram(values: number[], observed: number) {
  if (
    values.length !== 1000 ||
    values.some((v) => !Number.isInteger(v) || v < 0) ||
    !Number.isFinite(observed)
  )
    return null;
  const low = Math.min(...values, observed),
    high = Math.max(...values, observed),
    width = Math.max(1, Math.ceil((high - low + 1) / 20));
  const bins = Array.from(
    { length: Math.ceil((high - low + 1) / width) },
    (_, i) => ({
      start: low + i * width,
      end: low + (i + 1) * width - 1,
      count: 0,
    }),
  );
  values.forEach((v) => bins[Math.floor((v - low) / width)].count++);
  return { low, high: bins[bins.length - 1].end + 1, bins };
}
export function barPercent(value: number, max: number, scale: string) {
  return value === 0 || max <= 0
    ? 0
    : 100 *
        (scale === "log"
          ? Math.log10(1 + value) / Math.log10(1 + max)
          : value / max);
}
export function chartTsv(
  rows: ChartRow[],
  meta: Record<string, string>,
  omissions: string[],
) {
  const safe = (s: unknown) => String(s ?? "").replace(/[\t\r\n]/g, " ");
  return (
    [
      `# CRITIC ${safe(meta.software_version || "unavailable")} · data release ${safe(meta.candidate_revision || "unavailable")}`,
      "# Counting unit: row-specific (see unit and denominator columns)" +
        (omissions.length ? "; unavailable panels omitted" : ""),
      `# Filters: analysis=${safe(meta.analysis)}; species=${safe(meta.species)}`,
    ]
      .concat(
        ["panel\tmetric\tspecies_scope\tvalue\tunit\tdenominator\tsource_id"],
        rows.map((row) =>
          [
            row.panel,
            row.metric,
            row.species_scope,
            row.value,
            row.unit,
            row.denominator,
            row.source_id,
          ]
            .map(safe)
            .join("\t"),
        ),
      )
      .join("\n") + "\n"
  );
}

export function evidenceLogAxis(values: Array<number | undefined>) {
  const positive = values.filter(
    (v): v is number => v != null && Number.isFinite(v) && v > 0,
  );
  if (!positive.length) return null;
  const low = Math.floor(Math.log10(Math.min(...positive))) - 1,
    high = Math.ceil(Math.log10(Math.max(...positive)));
  return {
    low,
    high,
    ticks: Array.from({ length: high - low + 1 }, (_, i) => low + i),
    width: (v: number) =>
      v <= 0 ? 0 : (100 * (Math.log10(v) - low)) / (high - low),
  };
}
