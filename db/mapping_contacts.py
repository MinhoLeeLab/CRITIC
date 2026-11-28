"""Mapping contacts functions for CRITIC research data."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import os
from db.common import DATA_DIR, RESULT_DIR
import csv
import psycopg2
import psycopg2.extras
from pyliftover import LiftOver

CIRCTARGET_FILE = os.path.join(DATA_DIR, "circtarget", "all.txt")
BED_FILE = os.path.join(DATA_DIR, "circbase", "hsa_hg19_circRNA.bed")
CHAIN_FILE = os.path.join(DATA_DIR, "hg19ToHg38.over.chain.gz")
COORD_TOL = 10
LNCRNA_TYPES = {
    "lincRNA",
    "antisense",
    "sense intronic",
    "sense_intronic",
    "sense overlapping",
    "sense_overlapping",
    "processed transcript",
    "processed_transcript",
    "3prime overlapping ncrna",
    "3prime_overlapping_ncrna",
    "bidirectional promoter lncRNA",
    "macro_lncRNA",
}


def gene_type_to_partner(gene_type):
    gt = gene_type.strip().lower()
    if gt == "mirna":
        return ("miRNA", "circRNA_miRNA")
    if gt in {x.lower() for x in LNCRNA_TYPES}:
        return ("lncRNA", "circRNA_lncRNA")
    return ("mRNA", "circRNA_mRNA")


def parse_species(s):
    s = s.strip().lower()
    if s == "human":
        return "Homo sapiens"
    if s == "mouse":
        return "Mus musculus"
    return s


def load_circbase_liftover():
    """circBase BED hg19 → hg38 liftover: {circ_id: (chr, start, end, strand)}"""
    lo = LiftOver(CHAIN_FILE)
    records = {}
    failed = 0
    with open(BED_FILE) as f:
        for line in f:
            if line.startswith("#"):
                continue
            cols = line.strip().split("\t")
            if len(cols) < 6:
                continue
            chrom, start, end, circ_id, _, strand = cols[:6]
            start, end = (int(start), int(end))
            from db.mapping import lift_interval

            coords, reason = lift_interval(lo, chrom, start, end, strand)
            if coords is None:
                failed += 1
                continue
            records[circ_id] = coords
    print(f"  circBase liftover: {len(records):,} records, {failed:,} failed", flush=True)
    return records


def build_coord_index(conn):
    cur = conn.cursor()
    cur.execute(
        "SELECT bsj_id, chr, bsj_start, bsj_end, strand FROM circ_bsj_master WHERE genome_assembly='hg38'"
    )
    exact_idx = {}
    for bsj_id, chrom, s, e, strand in cur.fetchall():
        exact_idx[chrom, s, e, strand] = bsj_id
    cur.close()
    print(f"  circ_bsj_master hg38: {len(exact_idx):,} entries", flush=True)
    return exact_idx


def match_circbase_id(circ_id, circbase_liftover, coord_idx):
    if circ_id not in circbase_liftover:
        return None
    chrom, s, e, strand = circbase_liftover[circ_id]
    key = (chrom, s, e, strand)
    if key in coord_idx:
        return (coord_idx[key], False)
    for tol in range(1, COORD_TOL + 1):
        for ds in range(-tol, tol + 1):
            for de in range(-tol, tol + 1):
                k = (chrom, s + ds, e + de, strand)
                if k in coord_idx:
                    return (coord_idx[k], True)
    return None


def build_id_lookup(conn):
    cur = conn.cursor()
    cur.execute("SELECT bsj_id, circrna_id FROM circ_bsj_master")
    lookup = {row[1]: row[0] for row in cur.fetchall()}
    cur.close()
    return lookup
