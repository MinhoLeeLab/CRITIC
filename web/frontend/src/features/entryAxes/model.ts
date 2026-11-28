import { Interaction, Triplet } from "../../api/client";
export const assays: Record<string, string> = {
  reporter: "Reporter",
  target_RNA: "Target RNA",
  target_protein: "Target protein",
  expression_profile: "Expression profiling",
};
export const sources: Record<string, string> = {
  miRTarBase2025: "miRTarBase 2025",
  TarBase9: "TarBase v9",
};
export const PAGE_SIZE = 25;
export function pageSize(raw: string | null) {
  return [25, 50, 100].includes(Number(raw)) ? Number(raw) : PAGE_SIZE;
}
export interface MirnaOptions {
  results: { symbol: string; axis_count: number }[];
  total_symbols: number;
  total_axes: number;
  release_id: string;
  scope: string;
}
export type Axis = Triplet & {
  contact_bsj_support?: string | null;
  contact_support_flags?: { bsj: boolean; non_bsj: boolean } | null;
  contributing_evidence_classes: string[];
  circ_bsj_id: number;
};
export interface AxisPage {
  total: number;
  relation_total: number;
  results: Axis[];
  release_id: string;
  page: number;
  page_size: number;
}
export interface InteractionPage {
  total: number;
  page: number;
  page_size: number;
  results: Interaction[];
}
export interface SourceRow {
  evidence_id: number;
  source: string;
  assay_raw: string | null;
  support_label_raw: string | null;
  pmid_raw: string | null;
  pmid_norm: string | null;
  publication_url: string | null;
  status: string;
  contributes_to_release: boolean;
  classes: string[];
  reason_codes: string[];
  contributes_to_axis?: boolean;
}
export interface SourcePage {
  total: number;
  page: number;
  page_size: number;
  release_id: string;
  results: SourceRow[];
  category_totals?: { contributing: number; not_used: number };
  all_records_total?: number;
}
export function numberText(n: number | null | undefined) {
  return n == null ? "Not available" : n.toLocaleString();
}
export function pageNumber(raw: string | null) {
  const n = Number(raw);
  return Number.isSafeInteger(n) && n > 0 ? n : 1;
}
export function overlapValue(url: URLSearchParams) {
  const value = url.get("overlap");
  if (value === "protein-coding" || value === "pc") return "pc";
  if (value === "bsj") return "bsj";
  if (value === "all") return "all";
  return url.get("convergence") === "true"
    ? url.get("bsj_supported") === "true"
      ? "bsj"
      : "pc"
    : "all";
}
export function axisParameters(
  url: URLSearchParams,
): Record<string, string> | null {
  if (url.get("assay") === "none" || url.get("source") === "none") return null;
  const params: Record<string, string> = {};
  [
    "assay",
    "source",
    "species",
    "restricted",
    "mirna_symbol",
    "mrna_symbol",
  ].forEach((key) => {
    const value = url.get(key);
    if (value) params[key] = value;
  });
  const overlap = overlapValue(url);
  if (overlap !== "all") params.convergence = "true";
  if (overlap === "bsj") params.bsj_supported = "true";
  return params;
}
export function exactInteractions(
  rows: Interaction[],
  symbol: string,
  species: string,
  kind: "mirna" | "contact",
) {
  return rows.filter(
    (row) =>
      row.species === species &&
      row.partner_symbol === symbol &&
      (kind === "mirna"
        ? row.partner_type === "miRNA" &&
          row.evidence_class === "ago_clip_supported"
        : row.evidence_class === "chimeric_read_supported"),
  );
}
export function contributesToFilters(
  row: SourceRow,
  params: Record<string, string>,
) {
  const allowed = (
    params.assay ||
    Object.keys(assays)
      .filter(
        (a) => !(params.restricted === "true" && a === "expression_profile"),
      )
      .join(",")
  ).split(",");
  return (
    (row.contributes_to_axis ?? row.contributes_to_release) &&
    row.classes.some((a) => allowed.includes(a)) &&
    (!params.source || params.source.split(",").includes(row.source))
  );
}
export const selectionKeys = [
  "selected_mirna",
  "selected_target",
  "selected_species",
  "evidence_page",
  "circ_evidence_page",
  "contact_page",
  "unused_page",
  "show_unused",
];
