"""Identifier mapping and BED half-open to destination-inclusive liftover; ambiguous endpoints are held."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import csv
from psycopg2.extras import execute_values


def populate_aliases(c, m, mapped):
    with c.cursor() as q:
        for field, kind in [("circrna_id", "primary"), ("circrna_id_alt", "display_alt")]:
            q.execute(
                "INSERT INTO catalog.bsj_alias SELECT species,genome_assembly,"
                + field
                + ",bsj_id,%s,%s,'loaded catalog identity' FROM catalog.circ_bsj_master WHERE "
                + field
                + " IS NOT NULL AND "
                + field
                + "<>'' ON CONFLICT DO NOTHING",
                (kind, "circAtlas3.0"),
            )
        q.execute("""INSERT INTO catalog.bsj_alias
SELECT h.species,b.genome_assembly,h.source_accession,h.bsj_id,'historical',h.source_snapshot_key,
       'explicit historical identity input'
FROM catalog.historical_accession_mapping h
JOIN catalog.circ_bsj_master b USING(bsj_id) ON CONFLICT DO NOTHING""")
        q.execute("""INSERT INTO catalog.bsj_alias
SELECT b.species,b.genome_assembly,s.source_accession,s.bsj_id,'unresolved',s.source_snapshot_key,
       s.reason
FROM catalog.mapping_status s
JOIN catalog.circ_bsj_master b USING(bsj_id) ON CONFLICT DO NOTHING""")
        q.execute("SELECT bsj_id,genome_assembly FROM catalog.circ_bsj_master")
        assemblies = dict(q.fetchall())
        values = [
            (
                species,
                assemblies[bid],
                cid,
                bid,
                "source_accession",
                "circBase:" + species,
                "explicit mapping-stage output",
            )
            for species, cid, bid, *coords in mapped
        ]
        if values:
            execute_values(
                q, "INSERT INTO catalog.bsj_alias VALUES %s ON CONFLICT DO NOTHING", values
            )
        path = m["_files"].get("exact_reassignments")
        count = 0
        if path:
            for row in csv.DictReader(path.open(), delimiter="\t"):
                expected = (
                    row["species"],
                    row["assembly"],
                    row["chromosome"],
                    int(row["start_inclusive"]),
                    int(row["end_inclusive"]),
                    row["strand"],
                )
                q.execute(
                    """SELECT bsj_id
FROM catalog.circ_bsj_master
WHERE species=%s
    AND genome_assembly=%s
    AND chr=%s
    AND bsj_start=%s
    AND bsj_end=%s
    AND strand=%s""",
                    expected,
                )
                found = q.fetchall()
                if len(found) != 1:
                    raise ValueError(
                        "Reviewed destination has no unique exact rebuilt identity: "
                        + row["source_accession"]
                    )
                bid = found[0][0]
                q.execute(
                    "SELECT DISTINCT bsj_id FROM catalog.bsj_alias WHERE species=%s AND alias=%s",
                    (row["species"], row["canonical_accession"]),
                )
                if {r[0] for r in q.fetchall()} != {bid}:
                    raise ValueError(
                        "Reviewed destination accession does not resolve to its exact coordinates"
                    )
                q.execute(
                    "SELECT DISTINCT bsj_id FROM catalog.bsj_alias WHERE species=%s AND alias=%s",
                    (row["species"], row["source_accession"]),
                )
                if {r[0] for r in q.fetchall()} != {bid}:
                    raise ValueError(
                        "Mapping-stage reassignment differs from reviewed crosswalk"
                    )
                for alias, kind in [
                    (row["source_accession"], "exact_reassignment"),
                    ("legacy-bsj:" + row["legacy_bsj_id"], "legacy_numeric"),
                ]:
                    q.execute(
                        "INSERT INTO catalog.bsj_alias VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                        (
                            row["species"],
                            row["assembly"],
                            alias,
                            bid,
                            kind,
                            "exact_reassignments",
                            row["basis"],
                        ),
                    )
                count += 1
        q.execute("SELECT count(*) FROM catalog.bsj_alias")
        total = q.fetchone()[0]
        q.execute("ANALYZE catalog.bsj_alias")
    return {"alias_rows": total, "reviewed_exact_reassignments": count}


def restore_historical(c, manifest):
    path = manifest["_files"].get("historical_accession_mapping")
    if path is None:
        return []
    from db.load_catalog import source

    mapped = []
    with path.open() as handle, c.cursor() as q:
        for row in csv.DictReader(handle, delimiter="\t"):
            if row["species"] not in ("Homo sapiens", "Mus musculus"):
                raise ValueError("Unknown historical mapping species")
            coords = (
                row["chromosome"],
                int(row["start_inclusive"]),
                int(row["end_inclusive"]),
                row["strand"],
            )
            q.execute(
                "SELECT bsj_id,chr,bsj_start,bsj_end,strand FROM catalog.circ_bsj_master WHERE species=%s AND circrna_id=%s",
                (row["species"], row["primary_id"]),
            )
            existing = q.fetchall()
            if len(existing) > 1 or (existing and tuple(existing[0][1:]) != coords):
                raise ValueError(
                    "Historical identity snapshot conflicts with the loaded parent"
                )
            if existing:
                bid = existing[0][0]
            else:
                if row["source_name"] == "circAtlas3.0":
                    raise ValueError(
                        "Historical atlas mapping requires its original atlas parent"
                    )
                sid = source(c, row["source_name"])
                q.execute(
                    """INSERT INTO catalog.circ_bsj_master(species,
                        circrna_id, genome_assembly, chr, bsj_start, bsj_end, strand, source_id)
VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING bsj_id""",
                    (row["species"], row["primary_id"], row["assembly"], *coords, sid),
                )
                bid = q.fetchone()[0]
            if row["preferred_alias"]:
                q.execute(
                    "UPDATE catalog.circ_bsj_master SET circrna_id_alt=%s WHERE bsj_id=%s",
                    (row["preferred_alias"], bid),
                )
            q.execute(
                """INSERT INTO catalog.historical_accession_mapping(species,
                        source_accession, bsj_id, source_snapshot_key)
VALUES (%s,%s,%s,%s)""",
                (row["species"], row["source_accession"], bid, "historical_accession_mapping"),
            )
            mapped.append([row["species"], row["source_accession"], bid, *coords])
    return mapped


def restore_unresolved(c, manifest):
    path = manifest["_files"].get("catalog_unresolved_snapshot")
    if path is None:
        return 0
    from db.load_catalog import source

    sid = source(c, "circBase")
    n = 0
    with path.open() as handle, c.cursor() as q:
        for row in csv.DictReader(handle, delimiter="\t"):
            if row["species"] not in ("Homo sapiens", "Mus musculus") or row["reason"] not in (
                "source_accession_absent",
                "unmapped",
                "split_mapping",
                "different_chain_endpoints",
                "reversed_interval_requires_review",
            ):
                raise ValueError("Unrecognized unresolved snapshot record")
            coords = (
                row["chromosome"],
                int(row["start_inclusive"]),
                int(row["end_inclusive"]),
                row["strand"],
            )
            q.execute(
                "SELECT bsj_id,chr,bsj_start,bsj_end,strand FROM catalog.circ_bsj_master WHERE species=%s AND circrna_id=%s",
                (row["species"], row["accession"]),
            )
            existing = q.fetchall()
            if len(existing) > 1 or (existing and tuple(existing[0][1:]) != coords):
                raise ValueError("Unresolved snapshot identity conflicts with existing catalog")
            if not existing and row.get("source_name") == "circAtlas3.0":
                raise ValueError("Unresolved atlas alias requires its original atlas parent")
            if existing:
                bid = existing[0][0]
            else:
                q.execute(
                    """INSERT INTO catalog.circ_bsj_master(species,
                        circrna_id, genome_assembly, chr, bsj_start, bsj_end, strand, source_id)
VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING bsj_id""",
                    (row["species"], row["accession"], row["assembly"], *coords, sid),
                )
                bid = q.fetchone()[0]
            alternate = row.get("alternate_accession")
            if alternate:
                q.execute(
                    """UPDATE catalog.circ_bsj_master
SET circrna_id_alt=%s
WHERE bsj_id=%s
    AND (circrna_id_alt IS NULL
         OR circrna_id_alt=%s
         OR circrna_id_alt='')""",
                    (alternate, bid, alternate),
                )
                if q.rowcount != 1:
                    raise ValueError(
                        "Unresolved alternate accession conflicts with existing catalog"
                    )
            q.execute(
                """INSERT INTO catalog.mapping_status(bsj_id,
                        source_accession, status, reason, source_snapshot_key)
VALUES (%s,%s,'unresolved',%s,%s)""",
                (
                    bid,
                    row.get("source_accession", row["accession"]),
                    row["reason"],
                    "catalog_unresolved_snapshot",
                ),
            )
            n += 1
    return n


import json


def validate_contact_mode(mode):
    if mode != "source_annotation":
        raise ValueError(
            f"Unsupported contact category mode: {mode!r}; only source_annotation is supported"
        )


def lift_interval(lo, chrom, start, end, strand):
    if (
        not isinstance(start, int)
        or not isinstance(end, int)
        or start < 0
        or (end <= start)
        or (strand not in ("+", "-"))
    ):
        return (None, "invalid_interval")
    a = lo.convert_coordinate(chrom, start, strand)
    b = lo.convert_coordinate(chrom, end - 1, strand)
    if not a or not b:
        return (None, "unmapped")
    if len(a) != 1 or len(b) != 1:
        return (None, "multiple_mapping")
    a, b = (a[0], b[0])
    if a[0] != b[0] or a[2] != b[2]:
        return (None, "split_mapping")
    if start == end - 1:
        if a[1] != b[1]:
            return (None, "inconsistent_single_base")
    elif a[1] == b[1]:
        return (None, "collapsed_interval")
    elif (a[2] != strand) != (a[1] > b[1]):
        return (None, "reversed_interval_requires_review")
    reason = "mapped"
    chain_file = getattr(lo, "chain_file", None)
    if chain_file is not None:
        left = chain_file.query(chrom, start)
        right = chain_file.query(chrom, end - 1)
        if len(left) != 1 or len(right) != 1 or left[0][2][1] is not right[0][2][1]:
            return (None, "different_chain_endpoints")
        if left[0][:2] != right[0][:2]:
            reason = "mapped_with_chain_gaps"
    elif abs(b[1] - a[1]) != end - start - 1:
        return (None, "length_change_without_chain_evidence")
    return ((a[0], min(a[1], b[1]) + 1, max(a[1], b[1]) + 1, a[2]), reason)


from collections import defaultdict


def parse_gtf_genes(gtf_file):
    print("Parsing Gencode GTF...")
    genes = defaultdict(list)
    with open(gtf_file) as f:
        for line in f:
            if line.startswith("#"):
                continue
            cols = line.strip().split("\t")
            if len(cols) < 9 or cols[2] != "gene":
                continue
            chrom = cols[0]
            start = int(cols[3])
            end = int(cols[4])
            strand = cols[6]
            attrs = cols[8]
            gene_name = ""
            gene_type = ""
            for attr in attrs.split(";"):
                attr = attr.strip()
                if attr.startswith("gene_name"):
                    gene_name = attr.split('"')[1]
                elif attr.startswith("gene_type"):
                    gene_type = attr.split('"')[1]
            if gene_name:
                genes[chrom].append((start, end, strand, gene_name, gene_type))
    total = sum((len(v) for v in genes.values()))
    print(f"  Loaded {total:,} genes across {len(genes):,} chromosomes")
    return genes


def find_overlapping_gene(chrom, bsj_start, bsj_end, strand, genes_by_chr):
    candidates = genes_by_chr.get(chrom, [])
    best_gene = None
    best_overlap = 0
    best_is_coding = False
    for g_start, g_end, g_strand, gene_name, gene_type in candidates:
        if g_strand != strand:
            continue
        overlap = min(bsj_end, g_end) - max(bsj_start, g_start)
        if overlap <= 0:
            continue
        is_coding = gene_type == "protein_coding"
        if (
            is_coding
            and (not best_is_coding)
            or (is_coding == best_is_coding and overlap > best_overlap)
        ):
            best_gene = gene_name
            best_overlap = overlap
            best_is_coding = is_coding
    return best_gene


LNCRNA = {
    "lincrna",
    "antisense",
    "sense intronic",
    "sense overlapping",
    "processed transcript",
    "3prime overlapping ncrna",
    "bidirectional promoter lncrna",
    "macro lncrna",
}
OTHER_NON_CODING = {
    "pseudogene",
    "snrna",
    "snorna",
    "misc rna",
    "polymorphic pseudogene",
    "mt rrna",
    "processed pseudogene",
    "mt trna",
    "transcribed unprocessed pseudogene",
    "rrna",
    "transcribed processed pseudogene",
    "scarna",
    "ribozyme",
}


def classify_biotype(raw):
    normalized = " ".join(raw.strip().lower().replace("_", " ").split())
    if normalized == "protein coding":
        category = "protein_coding"
    elif normalized in LNCRNA:
        category = "lncRNA"
    elif normalized == "mirna":
        category = "miRNA"
    elif normalized in OTHER_NON_CODING:
        category = "other_non_coding"
    else:
        category = "unresolved"
    return {
        "raw": raw,
        "normalized": normalized,
        "category": category,
        "include_A": category in ("protein_coding", "lncRNA", "other_non_coding"),
        "include_B": category == "protein_coding",
    }
