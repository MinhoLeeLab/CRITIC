"""Load sites functions for CRITIC research data."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import os
import csv
import psycopg2
import psycopg2.extras
from tqdm import tqdm
from db.common import get_conn, get_or_create_source, DATA_DIR

FL_DIR = os.path.join(DATA_DIR, "FL_circAS")
SPECIES_META = {
    "human": {
        "file": "miRNA_binding_sites_in_circRNA_sequence.human.tsv",
        "species": "Homo sapiens",
        "total": 23531547,
    },
    "mouse": {
        "file": "miRNA_binding_sites_in_circRNA_sequence.mouse.tsv",
        "species": "Mus musculus",
        "total": 3100745,
    },
}


def build_bsj_coord_lookup(conn):
    """(chr, start, end, strand) → bsj_id"""
    print("Building BSJ coord lookup...")
    cur = conn.cursor()
    cur.execute("SELECT bsj_id, chr, bsj_start, bsj_end, strand FROM circ_bsj_master")
    lookup = {}
    for bsj_id, chr_, start, end, strand in cur.fetchall():
        key = (chr_, int(start), int(end), strand.strip())
        lookup[key] = bsj_id
    cur.close()
    print(f"  → {len(lookup):,} BSJ entries")
    return lookup


def build_isoform_lookup(conn):
    """isoform_uid → isoform_id"""
    print("Building isoform_uid lookup...")
    cur = conn.cursor()
    cur.execute(
        "SELECT isoform_id, isoform_uid FROM circ_isoform_master WHERE isoform_uid IS NOT NULL"
    )
    lookup = {row[1]: row[0] for row in cur.fetchall()}
    cur.close()
    print(f"  → {len(lookup):,} isoform entries")
    return lookup


def parse_ref_id(ref_id_str):
    parts = ref_id_str.split("|")
    if len(parts) != 4:
        return (None, None)
    chr_raw, starts_str, ends_str, strand = parts
    if not chr_raw.startswith("chr"):
        chr_ = "chr" + chr_raw
    else:
        chr_ = chr_raw
    try:
        bsj_start = int(starts_str.split(",")[0])
        bsj_end = int(ends_str.split(",")[-1])
    except ValueError:
        return (None, None)
    bsj_key = (chr_, bsj_start, bsj_end, strand)
    isoform_uid = f"{chr_}|{starts_str}|{ends_str}|{strand}"
    return (bsj_key, isoform_uid)


def parse_and_load(species_key, source_id, bsj_lookup, isoform_lookup, conn):
    meta = SPECIES_META[species_key]
    filepath = os.path.join(FL_DIR, meta["file"])
    species = meta["species"]
    print(f"\n[{species_key}] Reading {meta['file']}...")
    rows_to_insert = []
    skipped_no_bsj = 0
    batch_size = 50000
    total_inserted = 0
    cur = conn.cursor()
    with open(filepath, newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        for row in tqdm(
            reader, total=meta["total"], desc=f"  {species_key}", unit="rows", mininterval=2
        ):
            mirna_name = row.get("query_id", "").strip()
            ref_id_str = row.get("reference_id", "").strip()
            ago_yn_str = row.get("AGO_support_yn", "0").strip()
            bsj_key, isoform_uid = parse_ref_id(ref_id_str)
            if bsj_key is None:
                skipped_no_bsj += 1
                continue
            bsj_id = bsj_lookup.get(bsj_key)
            if bsj_id is None:
                skipped_no_bsj += 1
                continue
            isoform_id = isoform_lookup.get(isoform_uid)
            try:
                ago_yn = int(float(ago_yn_str))
            except (ValueError, TypeError):
                ago_yn = 0
            evidence_class = "ago_clip_supported" if ago_yn == 1 else "predicted_only"
            try:
                ref_start = int(row.get("ref_start", 0))
                ref_end = int(row.get("ref_end", 0))
                binding_region_circ = f"{ref_start}-{ref_end}"
            except (ValueError, TypeError):
                binding_region_circ = None
            try:
                mfe = float(row.get("energy", 0))
            except (ValueError, TypeError):
                mfe = None
            try:
                aln_len = int(float(row.get("aln_length", 0)))
            except (ValueError, TypeError):
                aln_len = None
            ago_count = int(float(row.get("AGO_support", "0")))
            if not 0 <= ago_count <= 32767:
                raise ValueError("AGO support outside SMALLINT range")
            rows_to_insert.append(
                (
                    bsj_id,
                    isoform_id,
                    "miRNA",
                    mirna_name,
                    mirna_name,
                    "circRNA_miRNA",
                    binding_region_circ,
                    None,
                    aln_len,
                    mfe,
                    None,
                    evidence_class,
                    None,
                    species,
                    None,
                    None,
                    source_id,
                    ago_count,
                )
            )
            if len(rows_to_insert) >= batch_size:
                psycopg2.extras.execute_values(
                    cur,
                    """
                    INSERT INTO interaction_pair (bsj_id,
                 isoform_id, partner_type, partner_id, partner_symbol, interaction_class,
                 binding_region_circ, binding_region_partner, duplex_length, mfe, chimeric_read_count, evidence_class,
                 mechanism_tag, species, cell_line_tissue, pub_id, source_id, ago_support)
VALUES %s
                    """,
                    rows_to_insert,
                    page_size=5000,
                )
                conn.commit()
                total_inserted += len(rows_to_insert)
                rows_to_insert = []
    if rows_to_insert:
        psycopg2.extras.execute_values(
            cur,
            """
            INSERT INTO interaction_pair (bsj_id,
                 isoform_id, partner_type, partner_id, partner_symbol, interaction_class,
                 binding_region_circ, binding_region_partner, duplex_length, mfe, chimeric_read_count, evidence_class,
                 mechanism_tag, species, cell_line_tissue, pub_id, source_id, ago_support)
VALUES %s
            """,
            rows_to_insert,
            page_size=5000,
        )
        conn.commit()
        total_inserted += len(rows_to_insert)
    cur.close()
    print(
        f"[{species_key}] Inserted: {total_inserted:,} | skipped (no BSJ): {skipped_no_bsj:,}"
    )
    return total_inserted
