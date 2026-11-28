"""Load atlas functions for CRITIC research data."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import os
import re
import psycopg2
import psycopg2.extras
from tqdm import tqdm
from db.common import get_conn, get_or_create_source, DATA_DIR

CIRCATLAS_DIR = os.path.join(DATA_DIR, "circAtlas3")
SPECIES_META = {
    "human": {
        "bed": "human_bed_v3.0.txt",
        "seq": "human_sequence_v3.0.txt",
        "species": "Homo sapiens",
        "assembly": "hg38",
        "prefix": "hsa-",
    },
    "mouse": {
        "bed": "mouse_bed_v3.0.txt",
        "seq": "mouse_sequence_v3.0.txt",
        "species": "Mus musculus",
        "assembly": "mm10",
        "prefix": "mmu-",
    },
}


def load_sequences(seq_file):
    seqs = {}
    with open(seq_file) as f:
        for line in f:
            parts = line.rstrip("\n").split(" ", 1)
            if len(parts) == 2:
                seqs[parts[0]] = parts[1] if parts[1] != "unknown" else None
    return seqs


def parse_gene_symbol(circrna_id, prefix):
    name = circrna_id.replace(prefix, "")
    gene = re.sub("_\\d+$", "", name)
    if gene.lower() in ("intergenic",):
        return None
    return gene


def infer_circrna_type(circrna_id):
    lower = circrna_id.lower()
    if "intergenic" in lower:
        return "intergenic"
    return "exonic"


def parse_and_load(species_key, source_id, conn):
    meta = SPECIES_META[species_key]
    bed_path = os.path.join(CIRCATLAS_DIR, meta["bed"])
    seq_path = os.path.join(CIRCATLAS_DIR, meta["seq"])
    print(f"[{species_key}] Loading sequences...")
    seqs = load_sequences(seq_path)
    print(f"  → {len(seqs):,} sequences loaded")
    rows = []
    with open(bed_path) as f:
        next(f)
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 5:
                continue
            chr_, start, end, strand, circrna_id = (
                parts[0],
                int(parts[1]),
                int(parts[2]),
                parts[3],
                parts[4],
            )
            gene_symbol = parse_gene_symbol(circrna_id, meta["prefix"])
            circrna_type = infer_circrna_type(circrna_id)
            sequence = seqs.get(circrna_id)
            rows.append(
                (
                    circrna_id,
                    gene_symbol,
                    chr_,
                    start,
                    end,
                    strand,
                    meta["species"],
                    meta["assembly"],
                    circrna_type,
                    None,
                    source_id,
                )
            )
    print(f"[{species_key}] Inserting {len(rows):,} BSJ records...")
    cur = conn.cursor()
    psycopg2.extras.execute_values(
        cur,
        """
        INSERT INTO circ_bsj_master (circrna_id,
                 gene_symbol, chr, bsj_start, bsj_end, strand, species, genome_assembly,
                 circrna_type, circrna_id_alt, source_id)
VALUES %s ON CONFLICT (circrna_id) DO
UPDATE
SET gene_symbol = EXCLUDED.gene_symbol, chr = EXCLUDED.chr, bsj_start = EXCLUDED.bsj_start,
    bsj_end = EXCLUDED.bsj_end, strand = EXCLUDED.strand, genome_assembly = EXCLUDED.genome_assembly,
    circrna_type = EXCLUDED.circrna_type, source_id = EXCLUDED.source_id
        """,
        [(r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9], r[10]) for r in rows],
        page_size=5000,
    )
    conn.commit()
    cur.close()
    print(f"[{species_key}] Done. {len(rows):,} records upserted.")
    return len(rows)
