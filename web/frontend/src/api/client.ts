import type { DisplayStatistics } from "../features/statistics/model";
import axios from "axios";
export const API_BASE = process.env.REACT_APP_API_URL || "";
export const api = axios.create({ baseURL: API_BASE });
export interface CircRNA {
  queried_identifier?: string;
  release_id?: string;
  queryable_aliases?: string[];
  mapping_status?: MappingStatus[];
  coordinate_status?: CoordinateStatus;
  coordinate_status_note?: string;
  data_release?: string;
  software_version?: string;
  bsj_id: number;
  circrna_id: string;
  gene_symbol: string | null;
  chr: string | null;
  bsj_start: number | null;
  bsj_end: number | null;
  strand: string | null;
  species: string | null;
  genome_assembly: string | null;
  circrna_type: string | null;
  circrna_id_alt: string | null;
  isoform_count?: number;
  interaction_count?: number;
  triplet_count?: number;
  unique_triplet_pair_count?: number;
  cerna_axis_count?: number;
  cerna_circ_evidence_total?: number;
  cerna_mirna_count?: number;
  cerna_mrna_count?: number;
  selection_policy?: string | null;
}
export interface Interaction {
  target_annotation?: {
    raw_biotype: string;
    normalized_biotype: string;
    biotype_category: string;
    source_accession: string;
    gene_symbol: string;
  } | null;
  isoform_id: number | null;
  isoform_uid: string | null;
  isoform_link_status: IsoformLinkStatus;
  pair_id: number;
  partner_type: string;
  partner_id: string;
  partner_symbol: string | null;
  interaction_class: string | null;
  evidence_class: string;
  ago_support: number | null;
  mechanism_tag: string | null;
  binding_region_circ: string | null;
  mfe: number | null;
  chimeric_read_count: number | null;
  species: string | null;
  cell_line_tissue: string | null;
  pub_pmid: string | null;
  pub_title: string | null;
  pub_journal: string | null;
  pub_year: number | null;
}
export interface Triplet {
  mirna_id: string;
  mirna_symbol: string | null;
  mrna_id: string;
  mrna_symbol: string | null;
  mirna_mrna_source_set: string[] | null;
  triplet_class: string | null;
  species: string | null;
  circ_evidence_records: number;
  evidence_classes: string[];
  unique_isoform_count: number | null;
  evidence_group_count: number;
  evidence_row_count: number;
  distinct_pmid_count: number;
}
export interface SearchResult {
  total: number;
  page: number;
  page_size: number;
  results: SearchCircRNA[];
}
export interface DBStats {
  data_release?: string;
  software_version?: string;
  verified_statistics?: VerifiedStatistics;
  release_id?: string;
  bsj_total: number | null;
  isoform_total: number | null;
  interaction_total: number | null;
  axis_total: number | null;
  mirna_mrna_pair_total: number | null;
  mirna_mrna_group_total: number | null;
  mirna_mrna_evidence_row_total: number | null;
  R_total?: number;
  selected_evidence_row_total?: number;
  counts_exact: boolean;
  selection_policy: string | null;
  with_circbase_id: number | null;
  species_breakdown: {
    species: string;
    n: number;
  }[];
  evidence_breakdown: {
    partner_type: string;
    evidence_class: string;
    n: number;
  }[];
  top_circrnas: {
    gene_symbol: string;
    n_interactions: number;
  }[];
  top_mirnas: {
    mirna: string;
    n_circrnas: number;
  }[];
}

export interface MappingStatus {
  source_accession: string;
  status: string;
  reason: string | null;
}
export type CoordinateStatus = "unresolved" | "no_explicit_unresolved_status";
export type IsoformLinkStatus =
  "linked" | "no_link" | "uid_missing" | "dangling_key" | "bsj_mismatch";
export interface StatisticsParams {
  include_verified?: boolean;
  release_id?: string;
}
export interface VerifiedMetric {
  value: number;
  unit: string;
  denominator: number | null;
  denominator_unit: string | null;
  scope: string;
  source_id: string;
}
export interface VerifiedStatistics {
  display?: DisplayStatistics;
  schema_version: "verified-statistics-v1";
  status: "available";
  generated_at: string;
  metrics: Record<VerifiedMetricName, VerifiedMetric>;
}
export type VerifiedMetricName =
  | "contact.annotation_records"
  | "contact.bsj_supported_bsjs"
  | "contact.bsj_supported_records"
  | "contact.bsjs"
  | "contact.non_bsj_records"
  | "contact.protein_coding_bsj_pairs"
  | "contact.protein_coding_pairs"
  | "contact.protein_coding_records"
  | "coverage.catalog_bsjs"
  | "coverage.with_chimeric_contacts"
  | "coverage.with_default_axes"
  | "coverage.with_interactions"
  | "coverage.with_isoforms"
  | "sequence.candidate_comparisons"
  | "sequence.comparable"
  | "sequence.different_length_mismatches"
  | "sequence.exact_matches"
  | "sequence.length_matches"
  | "sequence.missing_reference"
  | "sequence.same_length_mismatches"
  | "sequence.structural_mismatch";

export interface SearchCircRNA extends CircRNA {
  mapping_status: MappingStatus[];
  coordinate_status: CoordinateStatus;
  coordinate_status_note: string;
}
