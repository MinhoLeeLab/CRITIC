"""Load isoforms functions for CRITIC research data."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import os
import csv
import json
import psycopg2
import psycopg2.extras
from tqdm import tqdm
from db.common import get_conn, get_or_create_source, DATA_DIR

FL_DIR = os.path.join(DATA_DIR, "FL_circAS")
SPECIES_META = {
    "human": {"isoform": "isoform_human.csv", "species": "Homo sapiens", "prefix": "chr"},
    "mouse": {"isoform": "isoform_mouse.csv", "species": "Mus musculus", "prefix": "chr"},
}
EXPR_SAMPLES = [
    ("HEK293_CIRI", "HEK293_isoc"),
    ("HEK293T_CIRI", "HEK293T_isoc"),
    ("HeLa_CIRI", "HeLa_isoc"),
    ("MCF-7_CIRI", "MCF-7_isoc"),
    ("SH-SY5Y_CIRI", "SH-SY5Y_isoc"),
    ("SKOV3_CIRI", "SKOV3_isoc"),
    ("VCaP_CIRI", "VCaP_isoc"),
    ("Adipose_CIRI", "Adipose_isoc"),
    ("Adrenal_gland_CIRI", "Adrenal_gland_isoc"),
    ("Blood_CIRI", "Blood_isoc"),
    ("Brain_CIRI", "Brain_isoc"),
    ("Cortex_CIRI", "Cortex_isoc"),
    ("Heart_CIRI", "Heart_isoc"),
    ("Kidney_CIRI", "Kidney_isoc"),
    ("Liver_CIRI", "Liver_isoc"),
    ("Lung_CIRI", "Lung_isoc"),
    ("Prostate_CIRI", "Prostate_isoc"),
    ("Skeletal_muscle_CIRI", "Skeletal_muscle_isoc"),
    ("Smooth_muscle_CIRI", "Smooth_muscle_isoc"),
    ("Testis_CIRI", "Testis_isoc"),
]


def build_bsj_lookup(conn):
    print("Building BSJ coordinate lookup table...")
    cur = conn.cursor()
    cur.execute("SELECT bsj_id, chr, bsj_start, bsj_end, strand FROM circ_bsj_master")
    lookup = {}
    for bsj_id, chr_, start, end, strand in cur.fetchall():
        key = (chr_, int(start), int(end), strand.strip())
        lookup[key] = bsj_id
    cur.close()
    print(f"  → {len(lookup):,} BSJ coordinates indexed")
    return lookup


def parse_bsj_coords(bsj_id_str):
    parts = bsj_id_str.split("|")
    if len(parts) != 4:
        return None
    chr_, start_str, end_str, strand = parts
    start = int(start_str.split(",")[0])
    end = int(end_str.split(",")[-1])
    return (chr_, start, end, strand)


def build_exon_chain(exon_start_str, exon_end_str):
    """
    exon_start: '100042282,100048758,...'
    exon_end:   '100042573,100048876,...'
    → 'e1:100042282-100042573,e2:100048758-100048876,...'
    """
    starts = exon_start_str.split(",")
    ends = exon_end_str.split(",")
    if len(starts) != len(ends):
        return exon_start_str
    return ",".join((f"e{i + 1}:{s}-{e}" for i, (s, e) in enumerate(zip(starts, ends))))


def get_expressed_in(row, available_cols):
    expressed = []
    for ciri_col, isoc_col in EXPR_SAMPLES:
        if ciri_col not in available_cols and isoc_col not in available_cols:
            continue
        ciri_val = float(row.get(ciri_col, 0) or 0)
        isoc_val = float(row.get(isoc_col, 0) or 0)
        if ciri_val > 0 or isoc_val > 0:
            sample_name = ciri_col.replace("_CIRI", "")
            expressed.append(sample_name)
    return expressed


def infer_detection_tech(algorithm):
    alg = str(algorithm).strip()
    mapping = {
        "CIRI-long": "CIRI-long",
        "isoCirc": "isoCirc",
        "circFL-seq": "circFL-seq",
        "CHRIS": "CHRIS",
    }
    return mapping.get(alg, alg)


def parse_and_load(species_key, source_id, bsj_lookup, conn):
    meta = SPECIES_META[species_key]
    isoform_path = os.path.join(FL_DIR, meta["isoform"])
    print(f"[{species_key}] Reading {meta['isoform']}...")
    rows_to_insert = []
    skipped_no_bsj = 0
    skipped_total = 0
    with open(isoform_path, newline="") as f:
        reader = csv.DictReader(f)
        available_cols = set(reader.fieldnames or [])
        for row in tqdm(reader, desc=f"  Parsing {species_key}", unit="rows"):
            bsj_id_str = row.get("BSJ_ID", "")
            isoform_id_str = row.get("isoform_ID", "")
            coords = parse_bsj_coords(bsj_id_str)
            if coords is None:
                skipped_total += 1
                continue
            bsj_id = bsj_lookup.get(coords)
            if bsj_id is None:
                skipped_no_bsj += 1
                continue
            exon_start = row.get("exon_start", "")
            exon_end = row.get("exon_end", "")
            exon_chain = build_exon_chain(exon_start, exon_end)
            try:
                isoform_length = int(row.get("len", 0) or 0)
            except ValueError:
                isoform_length = None
            algorithm = row.get("algorithm", "")
            detection_tech = infer_detection_tech(algorithm)
            if detection_tech in ("CIRI-long", "isoCirc", "circFL-seq", "CHRIS"):
                isoform_source = "nanopore"
            else:
                isoform_source = "short_read_reconstruction"
            expressed_in_list = get_expressed_in(row, available_cols)
            expressed_in = json.dumps(expressed_in_list) if expressed_in_list else None
            rows_to_insert.append(
                (
                    bsj_id,
                    isoform_id_str[:1000] if isoform_id_str else None,
                    exon_chain,
                    isoform_length,
                    isoform_source,
                    detection_tech,
                    expressed_in,
                    source_id,
                )
            )
    print(
        f"[{species_key}] Parsed: {len(rows_to_insert):,} isoforms | skipped (no BSJ match): {skipped_no_bsj:,}"
    )
    print(f"[{species_key}] Inserting {len(rows_to_insert):,} isoform records...")
    cur = conn.cursor()
    psycopg2.extras.execute_values(
        cur,
        """
        INSERT INTO circ_isoform_master (bsj_id,
                 isoform_uid, exon_chain, isoform_length, isoform_source, detection_tech,
                 expressed_in, source_id)
VALUES %s ON CONFLICT (isoform_uid) DO NOTHING
        """,
        rows_to_insert,
        page_size=2000,
    )
    conn.commit()
    cur.close()
    print(f"[{species_key}] Done.")
    return len(rows_to_insert)
