"""Exact-key annotation completion and its explicit run stages."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import csv, json, os, argparse
from db.common import resolve_path, CODE, run_root


def configure(run_dir, database, coverage=None):
    global RUN, COVERAGE, DB
    import re

    if not re.fullmatch("critic_build_repo_[a-z0-9_]+", database):
        raise ValueError("A dedicated build database is required")
    RUN = resolve_path(run_dir)
    COVERAGE = resolve_path(coverage) if coverage else None
    DB = database
    os.environ.update(CRITIC_RUN_DIR=str(RUN), CRITIC_TEST_DBNAME=DB)
    for name in ["results", "evidence", "table_figure_inputs"]:
        (RUN / name).mkdir(parents=True, exist_ok=True)


def connect(readonly=False):
    from db.common import connect as build_connection

    return build_connection(readonly=readonly)


def save(p, x):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists():
        raise FileExistsError(p)
    p.write_text(json.dumps(x, indent=2, default=str) + "\n")


def tsv(p, fields, rows):
    with open(p, "x") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(fields)
        w.writerows(rows)


import csv
import json
import collections
from psycopg2.extras import execute_values, Json
from db.common import run_root, CODE
from db.load_catalog import source
import db.load_isoforms as isoforms
import db.load_sites as mirna_sites
import db.sequences as sequences
from pyfaidx import Fasta

ASSEMBLY = {"hg38": "GRCh38", "GRCh38": "GRCh38", "mm10": "GRCm38", "GRCm38": "GRCm38"}


def scientific_key(species, assembly, chrom, start, end, strand):
    return (
        species,
        ASSEMBLY.get(assembly, assembly),
        chrom,
        int(start),
        int(end),
        strand.strip(),
    )


def classify(key, catalog, unresolved):
    hits = catalog.get(key, [])
    if not hits:
        return (None, "exact_key_absent")
    if len(hits) != 1:
        return (None, "ambiguous_exact_key")
    if hits[0] in unresolved:
        return (None, "unresolved_mapping")
    return (hits[0], "accepted_exact_key")


def validate_isoform(row, key):
    starts = list(map(int, row["exon_start"].split(",")))
    ends = list(map(int, row["exon_end"].split(",")))
    if len(starts) != len(ends) or not starts or any((a > b for a, b in zip(starts, ends))):
        raise ValueError("Invalid exon geometry")
    if any((b >= a for b, a in zip(ends, starts[1:]))):
        raise ValueError("Unordered or overlapping exons")
    if (row["chr"], starts[0], ends[-1], row["strand"]) != key[2:]:
        raise ValueError("Exon/BSJ/strand disagreement")
    if sum((b - a + 1 for a, b in zip(starts, ends))) != int(row["len"]):
        raise ValueError("Inclusive exon length disagreement")
    uid = f"{row['chr']}|{row['exon_start']}|{row['exon_end']}|{row['strand']}"
    if uid != row["isoform_ID"] or len(uid) > 1000:
        raise ValueError("Source UID disagreement or truncation")
    if row["species"].lower() != ("human" if key[0] == "Homo sapiens" else "mouse"):
        raise ValueError("Species disagreement")
    return (uid, isoforms.build_exon_chain(row["exon_start"], row["exon_end"]))


def complete(c, m):
    scope = Path(m["completion_scope"]["path"])
    with c.cursor() as q:
        q.execute("SELECT current_database()")
        if not q.fetchone()[0].startswith("critic_build_repo_"):
            raise ValueError("A dedicated build database is required")
        q.execute(
            "SELECT bsj_id,species,genome_assembly,chr,bsj_start,bsj_end,strand FROM catalog.circ_bsj_master"
        )
        catalog = collections.defaultdict(list)
        for bid, *key in q.fetchall():
            catalog[scientific_key(*key)].append(bid)
        q.execute("SELECT DISTINCT bsj_id FROM catalog.mapping_status")
        unresolved = {r[0] for r in q.fetchall()}
    selected = {}
    decisions = []
    for r in csv.DictReader(scope.open(), delimiter="\t"):
        key = scientific_key(
            r["species"],
            r["assembly"],
            r["chromosome"],
            r["start_1based"],
            r["end_inclusive"],
            r["strand"],
        )
        bid, reason = classify(key, catalog, unresolved)
        decisions.append([*key, bid, reason])
        if bid is not None:
            selected[key] = bid
    out = run_root() / "results"
    out.mkdir(parents=True, exist_ok=True)
    with (out / "completion_key_decisions.tsv").open("w") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(
            [
                "species",
                "assembly",
                "chromosome",
                "start",
                "end",
                "strand",
                "bsj_id",
                "decision",
            ]
        )
        w.writerows(decisions)
    if len(selected) != len(decisions):
        raise ValueError(
            "Scope contains held keys; inspect decisions and issue a new scoped manifest"
        )
    sid = source(c, "FL-circAS")
    counts = collections.Counter()
    uidmap = {}
    seqchecks = []
    for sp, species, assembly in [
        ("human", "Homo sapiens", "GRCh38"),
        ("mouse", "Mus musculus", "GRCm38"),
    ]:
        scoped = {k[2:]: v for k, v in selected.items() if k[:2] == (species, assembly)}
        if not scoped:
            continue
        for name in ["isoforms_" + sp, "sites_" + sp, "genome_" + sp]:
            if not m["_files"][name].is_file():
                raise FileNotFoundError(m["_files"][name])
        fasta = Fasta(
            str(m["_files"]["genome_" + sp]),
            indexname=str(out / (sp + "_completion.fai")),
            sequence_always_upper=True,
        )
        with c.cursor() as q:
            q.execute(
                "SELECT isoform_uid,bsj_id,exon_chain,isoform_length,isoform_id FROM catalog.circ_isoform_master WHERE bsj_id=ANY(%s)",
                (list(scoped.values()),),
            )
            existing = {r[0]: r[1:] for r in q.fetchall()}
        iso_rows = []
        raw_isos = []
        seen = set()
        for ordinal, row in enumerate(csv.DictReader(m["_files"]["isoforms_" + sp].open())):
            coord = isoforms.parse_bsj_coords(row["BSJ_ID"])
            bid = scoped.get(coord)
            if bid is None:
                continue
            key = (species, assembly, *coord)
            uid, chain = validate_isoform(row, key)
            if uid in seen:
                raise ValueError("Repeated source UID in selected cohort")
            seen.add(uid)
            if uid in existing:
                if existing[uid][:3] != (bid, chain, int(row["len"])):
                    raise ValueError("Existing isoform UID collision")
                uidmap[uid] = existing[uid][3]
                counts["existing_isoforms"] += 1
                continue
            seq = sequences.extract_mature_sequence(fasta, coord[0], chain, coord[-1])
            if seq is None or len(seq) != int(row["len"]):
                raise ValueError("Sequence reconstruction length failure")
            chrom = coord[0] if coord[0] in fasta else coord[0].removeprefix("chr")
            direct = "".join(
                (
                    str(fasta[chrom][int(a) - 1 : int(b)])
                    for a, b in zip(row["exon_start"].split(","), row["exon_end"].split(","))
                )
            )
            if coord[-1] == "-":
                direct = direct.translate(str.maketrans("ACGTacgt", "TGCAtgca"))[::-1]
            assert seq == direct
            tech = isoforms.infer_detection_tech(row["algorithm"])
            origin = (
                "nanopore"
                if tech in ("CIRI-long", "isoCirc", "circFL-seq", "CHRIS")
                else "short_read_reconstruction"
            )
            expressed = isoforms.get_expressed_in(row, set(row))
            iso_rows.append(
                (
                    bid,
                    uid,
                    chain,
                    int(row["len"]),
                    origin,
                    tech,
                    json.dumps(expressed) if expressed else None,
                    sid,
                    seq,
                    int(row["len"]) < 200,
                )
            )
            raw_isos.append((ordinal, row))
            seqchecks.append([uid, bid, len(seq), True])
        with c.cursor() as q:
            if iso_rows:
                q.execute(
                    "SELECT isoform_uid,bsj_id FROM catalog.circ_isoform_master WHERE isoform_uid=ANY(%s)",
                    ([r[1] for r in iso_rows],),
                )
                if q.fetchall():
                    raise ValueError("Global source UID collision")
                inserted = execute_values(
                    q,
                    """INSERT INTO catalog.circ_isoform_master(bsj_id,
                        isoform_uid, exon_chain, isoform_length, isoform_source, detection_tech,
                        expressed_in, source_id, sequence, is_partial)
VALUES %s RETURNING isoform_uid,isoform_id""",
                    iso_rows,
                    page_size=1000,
                    fetch=True,
                )
                uidmap.update(inserted)
                execute_values(
                    q,
                    "INSERT INTO catalog.fl_completion_isoform VALUES %s",
                    [
                        ("FL-circAS:isoforms:" + sp, n, uidmap[r["isoform_ID"]], Json(r))
                        for n, r in raw_isos
                    ],
                    page_size=1000,
                )
        counts["inserted_isoforms"] += len(iso_rows)
        fasta.close()
        site_rows = []
        site_raw = []
        with c.cursor() as q:
            q.execute(
                """SELECT bsj_id,isoform_id,partner_type,partner_id,partner_symbol,interaction_class,
       binding_region_circ,duplex_length,mfe,evidence_class,species,source_id,ago_support
FROM catalog.interaction_pair
WHERE bsj_id=ANY(%s)
    AND source_id=%s
    AND partner_type='miRNA'""",
                (list(scoped.values()), sid),
            )
            existing_sites = collections.Counter(q.fetchall())

        def flush():
            if not site_rows:
                return
            with c.cursor() as q:
                ids = execute_values(
                    q,
                    """INSERT INTO catalog.interaction_pair(bsj_id,
                        isoform_id, partner_type, partner_id, partner_symbol, interaction_class,
                        binding_region_circ, duplex_length, mfe, evidence_class, species, source_id, ago_support)
VALUES %s RETURNING pair_id""",
                    site_rows,
                    page_size=1000,
                    fetch=True,
                )
                execute_values(
                    q,
                    "INSERT INTO catalog.fl_completion_site VALUES %s",
                    [
                        ("FL-circAS:sites:" + sp, n, pid[0], Json(r))
                        for (n, r), pid in zip(site_raw, ids)
                    ],
                    page_size=1000,
                )
            site_rows.clear()
            site_raw.clear()

        for ordinal, row in enumerate(
            csv.DictReader(m["_files"]["sites_" + sp].open(), delimiter="\t")
        ):
            coord, uid = mirna_sites.parse_ref_id(row["reference_id"].strip())
            bid = scoped.get(coord)
            if bid is None:
                continue
            if uid not in uidmap:
                raise ValueError("Selected source site has no selected isoform")
            mirna = row["query_id"].strip()
            ago = int(float(row["AGO_support_yn"].strip()))
            count = int(float(row["AGO_support"]))
            if not 0 <= count <= 32767:
                raise ValueError("AGO support out of range")
            region = f"{int(row['ref_start'])}-{int(row['ref_end'])}"
            record = (
                bid,
                uidmap[uid],
                "miRNA",
                mirna,
                mirna,
                "circRNA_miRNA",
                region,
                int(float(row["aln_length"])),
                float(row["energy"]),
                "ago_clip_supported" if ago == 1 else "predicted_only",
                species,
                sid,
                count,
            )
            if existing_sites[record] > 0:
                existing_sites[record] -= 1
                counts["existing_matching_sites"] += 1
                continue
            site_rows.append(record)
            site_raw.append((ordinal, row))
            counts["inserted_sites"] += 1
            counts["inserted_AGO_sites"] += int(ago == 1)
            if len(site_rows) >= 5000:
                flush()
        flush()
    with (out / "added_sequence_checks.tsv").open("w") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["isoform_uid", "bsj_id", "length", "independent_reconstruction_equal"])
        w.writerows(seqchecks)
    result = dict(counts, accepted_BSJs=len(selected))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=resolve_path, required=True)
    parser.add_argument(
        "--cohort",
        type=resolve_path,
        required=True,
        help="TSV: species, assembly, chromosome, start_1based, end_inclusive, strand",
    )
    parser.add_argument("--data-root", type=resolve_path, required=True)
    parser.add_argument("--reference-root", type=resolve_path, required=True)
    parser.add_argument("--run-dir", type=resolve_path, required=True)
    parser.add_argument("--database", required=True)
    args = parser.parse_args()
    from db.run import preflight
    from db.common import check_output

    m = preflight(args.manifest, args.data_root, args.reference_root, args.run_dir)
    if not args.cohort.is_file():
        raise FileNotFoundError(args.cohort)
    check_output(args.run_dir)
    configure(args.run_dir, args.database)
    m["completion_scope"] = {"path": str(args.cohort)}
    with connect() as c:
        result = complete(c, m)
        c.commit()
    save(RUN / "results/completion.json", result)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
