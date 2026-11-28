import { CircRNA } from "../../api/client";
export interface SearchRow extends CircRNA {
  chimeric_record_count: number | null;
  evidence_counts?: Record<string, number> | null;
  evidence_counts_status?: string;
  matched_aliases: string[];
}
export interface Results {
  results: SearchRow[];
  total: number;
  page: number;
  page_size: number;
  release_id: string;
  interpretation: string;
}
export interface Suggestion {
  symbol: string;
  species: string;
  kind: string;
}
export const filterKeys = [
  "q",
  "species",
  "chr",
  "has_isoform",
  "has_interaction",
  "has_axes",
  "has_chimeric",
  "evidence_class",
  "evidence_classes",
  "mapping",
];
export function searchFilters(url: URLSearchParams) {
  const out: Record<string, string> = {};
  filterKeys.forEach((k) => {
    if (url.get(k)) out[k] = url.get(k)!;
  });
  if (url.get("evidence") && !out.evidence_class)
    out.evidence_class = url.get("evidence")!;
  return out;
}
export function looksLikeIdentifier(q: string) {
  return /^(hsa|mmu)-.+_\d+$/.test(q) || /^(hsa|mmu)_circ_\d+$/.test(q);
}
export function canonicalDestination(circ: CircRNA, query: string) {
  const u = new URLSearchParams({ tab: "isoforms" });
  if (query !== circ.circrna_id && circ.queryable_aliases?.includes(query))
    u.set("via_alias", query);
  return `/circrna/${encodeURIComponent(circ.circrna_id)}?${u}`;
}
