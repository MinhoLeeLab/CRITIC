"""Sequence reference functions for CRITIC research data."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
COMP = str.maketrans("ACGTNacgtn", "TGCANtgcan")
import os
import re
from collections import Counter
import psycopg2
from pyliftover import LiftOver
from pyfaidx import Fasta

REJECTIONS = {}
REJECTION_DETAILS = {}
MAPPING_NOTES = {}


def rc(s):
    return s.translate(COMP)[::-1]


def load_bed_lifted():
    """BED12 half-open exons to destination 1-based inclusive exons.

    Chain gaps mark boundary-resolved spans, not basewise sequence identity.
    Record rejection reasons are exposed in REJECTIONS and REJECTION_DETAILS.
    """
    from db.mapping import lift_interval

    lo = LiftOver(CHAIN)
    out, fail, total = ({}, 0, 0)
    REJECTIONS.clear()
    REJECTION_DETAILS.clear()
    MAPPING_NOTES.clear()
    with open(BED) as handle:
        for line in handle:
            if line.startswith("#") or not line.strip():
                continue
            f = line.rstrip("\n").split("\t")
            if len(f) < 12:
                raise ValueError("Sequence reference requires BED12 records")
            total += 1
            chrom, start, end, name, strand = (f[0], int(f[1]), int(f[2]), f[3], f[5])
            sizes = [int(x) for x in f[10].rstrip(",").split(",") if x]
            offsets = [int(x) for x in f[11].rstrip(",").split(",") if x]
            n = int(f[9])
            reason, dest, exons, notes = (None, None, [], [])
            chains = set()
            if (
                n <= 0
                or n != len(sizes)
                or n != len(offsets)
                or (end <= start)
                or any((a + size > b for a, size, b in zip(offsets, sizes, offsets[1:])))
            ):
                reason = "invalid_blocks"
            else:
                for size, offset in zip(sizes, offsets):
                    if size <= 0 or offset < 0 or start + offset + size > end:
                        reason = "invalid_blocks"
                        break
                    coords, status = lift_interval(
                        lo, chrom, start + offset, start + offset + size, strand
                    )
                    if coords is None:
                        reason = status
                        break
                    if hasattr(lo, "chain_file"):
                        chains.add(id(lo.chain_file.query(chrom, start + offset)[0][2][1]))
                        if len(chains) > 1:
                            reason = "different_chain_exons"
                            break
                    label = (coords[0], coords[3])
                    if dest is not None and label != dest:
                        reason = "inconsistent_exon_mapping"
                        break
                    dest = label
                    exons.append((coords[1], coords[2]))
                    notes.append(status)
            if reason is None:
                expected_order = sorted(exons, reverse=dest[1] != strand)
                if exons != expected_order:
                    reason = "inconsistent_exon_order"
                ordered = sorted(exons)
                if any((x[1] >= y[0] for x, y in zip(ordered, ordered[1:]))):
                    reason = "overlapping_destination_exons"
            if reason is None:
                out[name] = (*dest, ordered)
                MAPPING_NOTES[name] = sorted(set(notes))
            else:
                fail += 1
                REJECTIONS[reason] = REJECTIONS.get(reason, 0) + 1
                REJECTION_DETAILS[name] = reason
    return (out, fail, total)


def load_fasta():
    seqs, name, buf = ({}, None, [])
    for line in open(FASTA):
        if line.startswith(">"):
            if name:
                seqs[name] = "".join(buf)
            name = line[1:].split("|")[0].strip()
            buf = []
        else:
            buf.append(line.strip())
    if name:
        seqs[name] = "".join(buf)
    return seqs
