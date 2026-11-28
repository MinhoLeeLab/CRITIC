"""Exon-inclusive mature sequence reconstruction and exact, structure-matched circBase comparison."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import os
import psycopg2
import psycopg2.extras
from pyfaidx import Fasta
from db.common import get_conn, DATA_DIR

GENOME_FA_HUMAN = os.path.join(DATA_DIR, "Gencode", "GRCh38.primary_assembly.genome.fa")
GENOME_FA_MOUSE = os.path.join(DATA_DIR, "Gencode", "GRCm38.primary_assembly.genome.fa")
BATCH_SIZE = 5000
COMPLEMENT = str.maketrans("ACGTacgt", "TGCAtgca")


def reverse_complement(seq: str) -> str:
    return seq.translate(COMPLEMENT)[::-1]


def parse_exon_chain(exon_chain: str):
    exons = []
    for part in exon_chain.split(","):
        coords = part.split(":")[1]
        start, end = coords.split("-")
        exons.append((int(start), int(end)))
    return exons


def extract_mature_sequence(
    fasta: Fasta, chr_: str, exon_chain: str, strand: str
) -> str | None:
    chr_key = chr_
    if chr_key not in fasta:
        chr_key = chr_.replace("chr", "")
    if chr_key not in fasta:
        return None
    exons = parse_exon_chain(exon_chain)
    seq_parts = []
    for start, end in exons:
        try:
            seq = str(fasta[chr_key][start - 1 : end])
        except Exception:
            return None
        if strand == "-":
            seq = reverse_complement(seq)
        seq_parts.append(seq)
    if strand == "-":
        return "".join(reversed(seq_parts))
    else:
        return "".join(seq_parts)


def process_species(conn, fasta, species_name):
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur2 = conn.cursor()
    cur.execute(
        """
        SELECT im.isoform_id, im.exon_chain, bm.chr, bm.strand
FROM circ_isoform_master im
JOIN circ_bsj_master bm ON im.bsj_id = bm.bsj_id
WHERE im.sequence IS NULL
    AND im.exon_chain IS NOT NULL
    AND bm.species = %s
ORDER BY im.isoform_id
    """,
        (species_name,),
    )
    targets = cur.fetchall()
    total = len(targets)
    print(f"\nTarget isoforms: {total:,} ({species_name}, sequence=NULL)")
    updates = []
    skipped = processed = 0
    for row in targets:
        seq = extract_mature_sequence(fasta, row["chr"], row["exon_chain"], row["strand"])
        if seq:
            updates.append((seq, row["isoform_id"]))
        else:
            skipped += 1
        processed += 1
        if len(updates) >= BATCH_SIZE:
            cur2.executemany(
                "UPDATE circ_isoform_master SET sequence = %s WHERE isoform_id = %s", updates
            )
            conn.commit()
            print(
                f"  [{processed:,}/{total:,}] Updated {len(updates):,} | Skipped: {skipped:,}"
            )
            updates = []
    if updates:
        cur2.executemany(
            "UPDATE circ_isoform_master SET sequence = %s WHERE isoform_id = %s", updates
        )
        conn.commit()
    print(f"  Done — saved: {processed - skipped:,} | skipped: {skipped:,}")
    cur.close()
    cur2.close()


import csv
import re
from db.common import run_root, CODE


def compare(c, manifest):
    import db.sequence_reference as reference

    files = manifest["_files"]
    reference.BED = str(files["circbase_human"])
    reference.FASTA = str(files["circbase_sequence_human"])
    reference.CHAIN = str(files["chain_human"])
    bed, failures, total = reference.load_bed_lifted()
    fasta = reference.load_fasta()
    counts = dict(
        BED_records=total,
        BED_liftover_failures=failures,
        candidate_isoforms=0,
        missing_reference=0,
        structural_mismatch=0,
        comparable=0,
        exact_matches=0,
    )
    with c.cursor() as q:
        q.execute(
            """SELECT b.circrna_id_alt,i.isoform_uid,i.exon_chain,i.sequence,b.strand,b.chr
FROM catalog.circ_isoform_master i
JOIN catalog.circ_bsj_master b USING(bsj_id)
WHERE b.species='Homo sapiens'
    AND b.circrna_id_alt ~ '^hsa_circ_[0-9]+$'
    AND i.is_partial=FALSE
    AND i.sequence IS NOT NULL
ORDER BY b.circrna_id_alt,i.isoform_id"""
        )
        rows = q.fetchall()
    with (run_root() / "results/circbase_sequence_validation.tsv").open("w") as out:
        w = csv.writer(out, delimiter="\t", lineterminator="\n")
        w.writerow(
            [
                "circbase_id",
                "isoform_uid",
                "observed_length",
                "reference_length",
                "exact_match",
                "reverse_complement_match",
            ]
        )
        for accession, uid, chain, sequence, strand, chrom in rows:
            counts["candidate_isoforms"] += 1
            if accession not in bed or accession not in fasta:
                counts["missing_reference"] += 1
                continue
            bchrom, bstrand, exons = bed[accession]
            parsed = [
                (int(a), int(b)) for a, b in re.findall("e\\d+:(\\d+)-(\\d+)", chain or "")
            ]
            if chrom != bchrom or strand.strip() != bstrand or sorted(parsed) != sorted(exons):
                counts["structural_mismatch"] += 1
                continue
            observed, expected = (sequence.upper(), fasta[accession].upper())
            match = observed == expected
            counts["comparable"] += 1
            counts["exact_matches"] += int(match)
            w.writerow(
                [
                    accession,
                    uid,
                    len(observed),
                    len(expected),
                    match,
                    observed == reference.rc(expected),
                ]
            )
    return {
        **counts,
        "comparison": "Exact sequence; reverse complement is diagnostic only; no circular rotation rescue",
        "reference": "Human circBase hg19 sequence with exon-structure liftover to GRCh38; not mouse validation",
    }
