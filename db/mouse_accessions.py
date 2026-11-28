"""Mouse accessions functions for CRITIC research data."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pyliftover import LiftOver

REJECTIONS = {}


def log(*a):
    print(*a, flush=True)


def build_accession_to_coord():
    """mmu_circ_NNNNNNN -> (chr, bsj_start, bsj_end, strand) in mm10, 1-based."""
    REJECTIONS.clear()
    acc2name = {}
    with open(ID_MAP) as fh:
        for line in fh:
            p = line.rstrip("\n").split("\t")
            if len(p) >= 2 and p[0].startswith("mmu_circ"):
                acc2name[p[0]] = p[1]
    log(f"  accession -> mm9 name entries : {len(acc2name):,}")
    name2mm9 = {}
    with open(BED) as fh:
        for line in fh:
            f = line.rstrip("\n").split("\t")
            if len(f) < 6 or not f[1].isdigit():
                continue
            name2mm9[f[3]] = (f[0], int(f[1]), int(f[2]), f[5])
    log(f"  mm9 BED entries               : {len(name2mm9):,}")
    lo = LiftOver(CHAIN)
    out, lifted, failed = ({}, 0, 0)
    for acc, name in acc2name.items():
        rec = name2mm9.get(name)
        if rec is None:
            continue
        chrom, s0, e0, strand = rec
        from db.mapping import lift_interval

        coords, reason = lift_interval(lo, chrom, s0, e0, strand)
        if coords is None:
            REJECTIONS[acc] = reason
            failed += 1
            continue
        out[acc] = coords
        lifted += 1
    log(f"  mm9 -> mm10 lifted            : {lifted:,}   failed: {failed:,}")
    return out
