export const tables = {
  catalog: "Catalog annotations",
  interactions: "circRNA interactions",
  axes: "Candidate ceRNA axes",
  evidence: "miRNA–target evidence",
};
export type ExportTable = keyof typeof tables;
export const allowed: Record<ExportTable, string[]> = {
  catalog: [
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
  ],
  interactions: ["species", "circrna_id", "evidence_class", "partner_symbol"],
  axes: [
    "species",
    "network",
    "assay",
    "source",
    "convergence",
    "bsj_supported",
    "mirna_symbol",
    "mrna_symbol",
    "circrna_id",
  ],
  evidence: [
    "species",
    "network",
    "contribution",
    "mirna_symbol",
    "mrna_symbol",
    "source",
  ],
};
export interface Preview {
  headers: string[];
  rows: string[][];
  unit: string;
  data_release: string;
  software_version: string;
  filters: Record<string, unknown>;
  order: string;
}
export interface Count {
  status: "complete" | "timeout";
  total: number | null;
}
export function selectedTable(url: URLSearchParams): ExportTable {
  const value = url.get("table");
  return value && Object.prototype.hasOwnProperty.call(tables, value)
    ? (value as ExportTable)
    : "catalog";
}
export function filterParams(table: ExportTable, url: URLSearchParams) {
  const params: Record<string, string> = {};
  allowed[table].forEach((k) => {
    const value = url.get(k);
    if (value && !(k === "has_interaction" && value === "false"))
      params[k] = value;
  });
  if (table === "axes" || table === "evidence")
    params.network = url.get("network") || "default";
  if (table === "evidence")
    params.contribution = url.get("contribution") || "all";
  return params;
}
export function restriction(
  table: ExportTable,
  params: Record<string, string>,
) {
  if ((table === "axes" || table === "interactions") && !params.circrna_id)
    return table === "axes"
      ? "Choose a circRNA ID to export candidate axes."
      : "Choose a circRNA ID to export interaction records.";
  if (table === "evidence" && (!params.mirna_symbol || !params.mrna_symbol))
    return "Choose an exact miRNA and target to export evidence records.";
  return null;
}
export function switchTable(url: URLSearchParams, table: ExportTable) {
  const next = new URLSearchParams({ table });
  if (url.get("species")) next.set("species", url.get("species")!);
  return next;
}

export function nowrapColumn(name: string) {
  return (
    /(^|_)(id|uid|symbol|alias|start|end|chr|strand|species|assembly|key)$/.test(
      name,
    ) ||
    ["circrna_id_alt", "matched_aliases", "mirna_raw", "gene_raw"].includes(
      name,
    )
  );
}
