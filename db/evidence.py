"""Evidence functions for CRITIC research data."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import os
import json
import csv
from psycopg2.extras import execute_values, Json
from db.common import CODE, run_root, TransactionView
import db.evidence_ingest as ing
from db.assays import AssayMap, classify_source


def ingest(c, m):
    v = TransactionView(c)
    counts = {}
    for source, sp, order, key, delimiter, mapper in [
        ("TarBase9", "Homo sapiens", 10, "tarbase_human", "\t", ing.tarbase_mapper),
        ("TarBase9", "Mus musculus", 11, "tarbase_mouse", "\t", ing.tarbase_mapper),
        ("miRTarBase2025", "Homo sapiens", 20, "mirtarbase_human", ",", ing.mirtarbase_mapper),
        ("miRTarBase2025", "Mus musculus", 21, "mirtarbase_mouse", ",", ing.mirtarbase_mapper),
    ]:
        spec = ing.SourceFile(
            source,
            sp,
            str(m["_files"][key]),
            delimiter,
            "utf-8-sig" if delimiter == "," else "utf-8",
            load_order=order,
            mapper=mapper,
        )
        fid, n = ing.ingest(v, spec)
        counts[key] = {"rows": n}
    return counts


def classify(c, m):
    v = TransactionView(c)
    amap = AssayMap()
    with c.cursor() as q:
        q.execute("""SELECT DISTINCT f.source,r.assay_sym,r.support_label_sym
FROM mirna_mrna_evidence_raw r
JOIN evidence_source_file f USING(file_id)
ORDER BY 1,2,3""")
        combinations = q.fetchall()
    rules = []
    for i, (source_name, assay, label) in enumerate(combinations):
        main = classify_source(source_name, assay, label, amap=amap)
        restricted = classify_source(source_name, assay, label, restricted=True, amap=amap)
        rules.append(
            dict(
                rule_id=str(i + 1),
                source=source_name,
                assay_sym=assay,
                support_label_sym=label,
                classes=main["classes"],
                main_status=main["status"],
                restricted_status=restricted["status"],
                reason=main["reason"],
                tokens=main["tokens"],
                partial=main["partial"],
            )
        )
    with c.cursor() as q:
        q.execute("SELECT count(*) FROM source_annotation_rule")
        assert q.fetchone()[0] == 0, "Source mapping already exists"
        execute_values(
            q,
            "INSERT INTO source_annotation_rule VALUES %s",
            [
                (
                    r["rule_id"],
                    r["source"],
                    r["assay_sym"],
                    r["support_label_sym"],
                    r["classes"],
                    r["main_status"],
                    r["restricted_status"],
                    r["reason"],
                    Json(r["tokens"]),
                    r["partial"],
                )
                for r in rules
            ],
        )
        q.execute("""SELECT DISTINCT f.source,r.assay_sym,r.support_label_sym
FROM mirna_mrna_evidence_raw r
JOIN evidence_source_file f USING(file_id)
LEFT JOIN source_annotation_rule s ON s.source=f.source
AND s.assay_sym=r.assay_sym
AND s.support_label_sym=r.support_label_sym
WHERE s.rule_id IS NULL""")
        missing = q.fetchall()
        if missing:
            raise ValueError(
                "Unmapped source tuples require an explicit new policy manifest: "
                + repr(missing)
            )
        counts = []
        for rule, priority, status, predicate in scopes:
            query = """INSERT INTO source_exception_member
SELECT %s,r.evidence_id,%s,%s
FROM mirna_mrna_evidence_raw r
JOIN evidence_source_file f USING(file_id)
JOIN source_annotation_rule s ON s.source=f.source
AND s.assay_sym=r.assay_sym
AND s.support_label_sym=r.support_label_sym
WHERE """ + predicate.replace("%", "%%")
            q.execute(query, (rule, priority, status))
            counts.append({"rule": rule, "rows": q.rowcount})
            (run_root() / "queries" / ("exception_" + rule + ".sql")).write_text(query + ";\n")
        sql = """SELECT e.rule_code,e.priority,e.status,r.evidence_id,r.raw_record AS ordinal0,r.mirna_sym,r.gene_sym,
       r.pmid_norm,f.source,f.species_file
FROM source_exception_member e
JOIN mirna_mrna_evidence_raw r USING(evidence_id)
JOIN evidence_source_file f USING(file_id)
ORDER BY e.rule_code,f.source,f.species_file,r.raw_record"""
        with (run_root() / "results/exception_members.tsv").open("w") as f:
            q.copy_expert(
                "COPY (" + sql + ") TO STDOUT WITH (FORMAT CSV,HEADER,DELIMITER E'\\t')", f
            )
    return {"rules": len(rules), "exception_memberships": counts}


def build(c, m):
    import db.networks as source_build

    os.environ["CRITIC_PROFILE_TSV"] = str(run_root() / "results/circ_profile.tsv")
    return {variant: source_build.build(c, variant) for variant in ["main", "restricted"]}


scopes = [
    (
        "tarbase_tdmd_associated",
        90,
        "excluded",
        "f.source='TarBase9' AND f.species_file IN ('Homo sapiens','Mus musculus') AND r.assay_sym='sRNA-Seq' AND r.pmid_norm IN ('33184234','33184237')",
    ),
    (
        "zswim8_turnover_regulator",
        90,
        "excluded",
        "f.source='miRTarBase2025' AND f.species_file='Homo sapiens'\n AND r.species_mirna_raw='hsa' AND r.species_gene_raw='hsa'\n AND r.mirna_sym='hsa-miR-7-5p' AND r.gene_sym='ZSWIM8'\n AND r.extra_json->>'mirtarbase_id'='MIRT736473'\n AND ((r.pmid_norm='33184237' AND r.assay_sym='RNA-seq//qRT-PCR' AND r.support_label_sym='Functional MTI (Weak)')\n OR (r.pmid_norm='33184234' AND r.assay_sym='Western blotting//Northern blotting//Immunoprecipitaion (IP)//RNA-seq//qRT-PCR' AND r.support_label_sym='Functional MTI'))",
    ),
    (
        "missing_identifier",
        110,
        "review",
        "r.ingest_status<>'retained' OR lower(r.mirna_sym) IN ('','na','nan','null') OR lower(r.gene_sym) IN ('','na','nan','null')",
    ),
    (
        "species_prefix_conflict",
        110,
        "review",
        "(r.mirna_sym LIKE 'hsa-%' AND (f.species_file<>'Homo sapiens' OR r.species_mirna_raw NOT IN ('hsa','Homo sapiens'))) OR (r.mirna_sym LIKE 'mmu-%' AND (f.species_file<>'Mus musculus' OR r.species_mirna_raw NOT IN ('mmu','Mus musculus'))) OR (f.species_file='Homo sapiens' AND r.species_gene_raw NOT IN ('hsa','Homo sapiens')) OR (f.species_file='Mus musculus' AND r.species_gene_raw NOT IN ('mmu','Mus musculus'))",
    ),
    (
        "non_host_mirna",
        105,
        "excluded",
        "r.mirna_sym NOT LIKE 'hsa-%' AND r.mirna_sym NOT LIKE 'mmu-%' AND r.mirna_sym ~ '^[a-z][a-z0-9]+-'",
    ),
    ("unresolved_mirna_id", 110, "review", "r.mirna_sym !~ '^[a-z][a-z0-9]+-'"),
    (
        "host_context_4T1_conflict",
        110,
        "review",
        "f.source='TarBase9' AND f.species_file='Homo sapiens' AND r.context_json->>'cell_line'='4T1'",
    ),
    ("damaged_assay_or_field", 110, "review", "s.reason='damaged_assay_or_field'"),
]
