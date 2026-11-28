"""Release-selected BSJ-miRNA-target axes and distinct species-BSJ-target relations; contact scope is protein-coding."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import os
import json
import csv
import gzip
import time
import datetime

CODE = Path(__file__).resolve().parent
RAW = "mirna_mrna_evidence_raw"


def execute(c, name, sql, args=None):
    (run_root() / "queries" / (name + ".sql")).write_text(sql + ";\n")
    t = time.monotonic()
    try:
        with c.cursor() as q:
            q.execute(sql, args)
            n = q.rowcount
    except Exception:
        c.rollback()
        raise
    print(name, n, round(time.monotonic() - t, 2), flush=True)
    with open(run_root() / "logs/build_steps.jsonl", "a") as f:
        f.write(
            json.dumps(
                {
                    "name": name,
                    "args": args,
                    "rowcount": n,
                    "seconds": round(time.monotonic() - t, 3),
                    "completed_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                }
            )
            + "\n"
        )
    return n


def scalar(c, sql, args=None):
    with c.cursor() as q:
        q.execute(sql, args)
        return q.fetchone()[0]


def export(c, name, sql, args=None):
    p = run_root() / "results" / (name + ".tsv.gz")
    with gzip.open(p, "wt") as f, c.cursor() as q:
        query = q.mogrify(sql, args).decode() if args else sql
        q.copy_expert(
            "COPY (" + query + ") TO STDOUT WITH(FORMAT CSV,HEADER,DELIMITER E'\\t')", f
        )
    return {"path": str(p)}


PAIR_SQL = """WITH eligible AS MATERIALIZED
    (SELECT f.species_file AS species,r.mirna_sym,r.gene_sym,r.pmid_norm,f.source,r.evidence_id,s.classes
     FROM resolved_record_decision d
     JOIN mirna_mrna_evidence_raw r USING(evidence_id)
     JOIN evidence_source_file f USING(file_id)
     JOIN source_annotation_rule s ON s.source=f.source
     AND s.assay_sym=r.assay_sym
     AND s.support_label_sym=r.support_label_sym
     WHERE d.release_id=%(rid)s
         AND d.status='eligible'), cnt AS
    (SELECT species,mirna_sym,gene_sym,count(*) AS n,count(DISTINCT pmid_norm) AS npmid,
            count(DISTINCT(source,
                      COALESCE(pmid_norm, '@row:'||evidence_id::text))) AS ngroup, array_agg(DISTINCT source
                                                                                             ORDER BY source) AS sources
     FROM eligible
     GROUP BY 1,2,3),
                                   cls AS
    (SELECT species,mirna_sym,gene_sym,array_agg(DISTINCT x
                                                 ORDER BY x) AS classes
     FROM eligible,LATERAL unnest(classes) x
     GROUP BY 1,2,3)
INSERT INTO release_pair_selected(release_id,
                species, mirna_symbol, mrna_symbol, eligible_evidence_rows,
                eligible_observation_count, review_evidence_rows, excluded_evidence_rows, distinct_pmid_count, source_all,
                source_eligible, selected_group_count, evidence_classes)
SELECT %(rid)s,c.species,c.mirna_sym,c.gene_sym,c.n,0,0,0,c.npmid,c.sources,c.sources,c.ngroup,
       k.classes
FROM cnt c
JOIN cls k USING(species,mirna_sym,gene_sym)"""
ALL_SUPPORT_SQL = """WITH x AS
    (SELECT p.species,p.mirna_symbol,p.mrna_symbol,
            array_agg(DISTINCT f.source
                      ORDER BY f.source) AS sources, count(*) FILTER(
                                                                     WHERE d.status='review') AS nr,
            count(*) FILTER(
                            WHERE d.status='excluded') AS ne
     FROM release_pair_selected p
     JOIN mirna_mrna_evidence_raw r ON r.mirna_sym=p.mirna_symbol
     AND r.gene_sym=p.mrna_symbol
     JOIN evidence_source_file f ON f.file_id=r.file_id
     AND f.species_file=p.species
     JOIN resolved_record_decision d ON d.evidence_id=r.evidence_id
     AND d.release_id=p.release_id
     WHERE p.release_id=%(rid)s
     GROUP BY 1,2,3)
UPDATE release_pair_selected p
SET source_all=x.sources,review_evidence_rows=x.nr,excluded_evidence_rows=x.ne
FROM x
WHERE p.release_id=%(rid)s
    AND p.species=x.species
    AND p.mirna_symbol=x.mirna_symbol
    AND p.mrna_symbol=x.mrna_symbol"""
AXIS_SQL = """INSERT INTO release_axis(release_id,
                circ_bsj_id, mirna_id, mrna_id, species, circ_evidence_records,
                distinct_isoform_count, null_isoform_records, evidence_observation_count, evidence_row_count,
                distinct_pmid_count, source_eligible, selected_combination_count, selected_group_count,
                evidence_classes)
SELECT %(rid)s,c.bsj_id,c.partner_id,p.mrna_symbol,c.species,c.evidence_records,
       c.distinct_isoforms,c.null_isoform_records, 0,p.eligible_evidence_rows,p.distinct_pmid_count,
       p.source_eligible, c.evidence_records::bigint*p.selected_group_count,p.selected_group_count,
       p.evidence_classes
FROM circ_mirna_profile c
JOIN release_pair_selected p ON p.mirna_symbol=c.partner_id
AND p.species=c.species
WHERE p.release_id=%(rid)s"""
CACHE_SQL = """WITH axes AS (
 SELECT circ_bsj_id AS bsj_id,min(species) AS species,count(*) AS n,count(DISTINCT mirna_id) AS nm,count(DISTINCT mrna_id) AS ng
 FROM release_axis WHERE release_id=%(rid)s GROUP BY 1
), cm AS (
 SELECT c.bsj_id,sum(c.evidence_records) AS nc FROM circ_mirna_profile c
 WHERE EXISTS(SELECT 1 FROM release_pair_selected p WHERE p.release_id=%(rid)s AND p.species=c.species AND p.mirna_symbol=c.partner_id) GROUP BY 1
), universe AS (SELECT bsj_id,species FROM circ_mirna_profile GROUP BY 1,2 UNION SELECT bsj_id,species FROM circ_bsj_master)
 INSERT INTO release_bsj_cache(release_id,bsj_id,species,axis_count,distinct_mirna_count,distinct_mrna_count,circ_evidence_total)
 SELECT %(rid)s,u.bsj_id,u.species,COALESCE(a.n,0),COALESCE(a.nm,0),COALESCE(a.ng,0),COALESCE(cm.nc,0)
 FROM universe u LEFT JOIN axes a USING(bsj_id) LEFT JOIN cm USING(bsj_id)"""


def build(c, variant):
    assert variant in {"main", "restricted"}
    with c.cursor() as q:
        q.execute("SELECT current_database()")
        assert q.fetchone()[0] == os.environ.get("CRITIC_TEST_DBNAME", "critic_build")
        q.execute(
            "SET statement_timeout='120min'; SET work_mem='64MB'; SET maintenance_work_mem='128MB'; SET max_parallel_workers_per_gather=0"
        )
        q.execute("SELECT file_id,raw_rows FROM evidence_source_file ORDER BY file_id")
        sources = q.fetchall()
    c.commit()
    import uuid

    rid = str(uuid.uuid4())
    with c.cursor() as q:
        q.execute(
            "INSERT INTO analysis_release(release_id,release_label,variant) VALUES (%s,%s,%s)",
            (rid, "source_" + variant, variant),
        )
    (run_root() / "results" / ("release_" + variant + ".json")).write_text(
        json.dumps({"release": rid}) + "\n"
    )
    args = {"rid": rid}
    input_count = sum(r[1] for r in sources)

    def stage(name, fn, expected=None):
        n = fn()
        if expected is not None and n != expected:
            raise RuntimeError((name, n, expected))

    def resolve():
        execute(
            c,
            variant + "_clear_resolved",
            "DELETE FROM resolved_record_decision WHERE release_id=%(rid)s",
            args,
        )
        col = "main_status" if variant == "main" else "restricted_status"
        sql = f"""INSERT INTO resolved_record_decision(release_id,evidence_id,status,reason_codes,observation_ids,partial_row,integrity_hold)
 SELECT %(rid)s,r.evidence_id,COALESCE(e.status,s.{col}),ARRAY[COALESCE(e.rule_code,CASE WHEN s.{col}='excluded' AND s.main_status='eligible' THEN 'profiling_not_in_restricted' ELSE s.reason END)],'{{}}',s.partial_row AND e.evidence_id IS NULL,(e.status='review') IS TRUE
 FROM mirna_mrna_evidence_raw r JOIN evidence_source_file f USING(file_id)
 JOIN source_annotation_rule s ON s.source=f.source AND s.assay_sym=r.assay_sym AND s.support_label_sym=r.support_label_sym
 LEFT JOIN source_exception_resolved e USING(evidence_id)"""
        n = execute(c, variant + "_resolved", sql, args)
        return n

    stage("resolved", resolve, input_count)

    def pair():
        execute(
            c,
            variant + "_clear_pair",
            "DELETE FROM release_pair_selected WHERE release_id=%(rid)s",
            args,
        )
        n = execute(c, variant + "_pair", PAIR_SQL, args)
        execute(c, variant + "_all_support", ALL_SUPPORT_SQL, args)
        x = export(
            c,
            variant + "_pairs",
            """SELECT species,mirna_symbol,mrna_symbol,eligible_evidence_rows,selected_group_count,source_all,
       source_eligible,evidence_classes
FROM release_pair_selected
WHERE release_id=%(rid)s
ORDER BY species COLLATE \"C\",mirna_symbol COLLATE \"C\",mrna_symbol COLLATE \"C\"""",
            args,
        )
        (run_root() / "results" / (variant + "_pair_export.json")).write_text(
            json.dumps(x, indent=2) + "\n"
        )
        return n

    stage("pair", pair)
    expected = int(
        scalar(
            c,
            "SELECT COALESCE(sum(x.n),0) FROM release_pair_selected p JOIN(SELECT species,partner_id,count(*) n FROM circ_mirna_profile GROUP BY 1,2)x ON x.species=p.species AND x.partner_id=p.mirna_symbol WHERE release_id=%s",
            (rid,),
        )
    )
    print(
        "expected axes",
        expected,
        "available bytes",
        os.statvfs(run_root()).f_bavail * os.statvfs(run_root()).f_frsize,
        flush=True,
    )

    def axes():
        execute(
            c,
            variant + "_clear_axes",
            "DELETE FROM release_axis WHERE release_id=%(rid)s",
            args,
        )
        n = execute(c, variant + "_axes", AXIS_SQL, args)
        return n

    stage("axes", axes, expected)

    def cache():
        execute(
            c,
            variant + "_clear_cache",
            "DELETE FROM release_bsj_cache WHERE release_id=%(rid)s",
            args,
        )
        n = execute(c, variant + "_cache", CACHE_SQL, args)
        assert (
            int(
                scalar(
                    c,
                    "SELECT sum(axis_count) FROM release_bsj_cache WHERE release_id=%s",
                    (rid,),
                )
                or 0
            )
            == expected
        )
        x = export(
            c,
            variant + "_cache",
            "SELECT * FROM release_bsj_cache WHERE release_id=%(rid)s ORDER BY bsj_id",
            args,
        )
        return n

    stage("cache", cache)

    def relation():
        execute(
            c,
            variant + "_clear_R",
            "DELETE FROM release_relation WHERE release_id=%(rid)s",
            args,
        )
        n = execute(
            c,
            variant + "_R",
            """INSERT INTO release_relation
SELECT release_id,species,circ_bsj_id,mrna_id
FROM release_axis
WHERE release_id=%(rid)s
GROUP BY 1,2,3,4""",
            args,
        )
        x = export(
            c,
            variant + "_R",
            """SELECT species,bsj_id,gene
FROM release_relation
WHERE release_id=%(rid)s
ORDER BY species COLLATE \"C\",bsj_id,gene COLLATE \"C\"""",
            args,
        )
        (run_root() / "results" / (variant + "_R_export.json")).write_text(
            json.dumps(x, indent=2) + "\n"
        )
        return n

    stage("R", relation)
    summary = {
        "release": rid,
        "variant": variant,
        "axes": expected,
        "R": int(
            scalar(c, "SELECT count(*) FROM release_relation WHERE release_id=%s", (rid,))
        ),
        "pairs": int(
            scalar(c, "SELECT count(*) FROM release_pair_selected WHERE release_id=%s", (rid,))
        ),
    }
    with c.cursor() as q:
        q.execute(
            """SELECT f.source,f.species_file,d.status,d.reason_codes[1],count(*)
FROM resolved_record_decision d
JOIN mirna_mrna_evidence_raw r USING(evidence_id)
JOIN evidence_source_file f USING(file_id)
WHERE release_id=%s
GROUP BY 1,2,3,4
ORDER BY 1,2,3,4""",
            (rid,),
        )
        rows = q.fetchall()
        summary["status_counts"] = {
            k: sum((x[4] for x in rows if x[2] == k))
            for k in ["eligible", "excluded", "review"]
        }
        assert sum(summary["status_counts"].values()) == input_count
        with open(run_root() / "results" / (variant + "_selection_summary.tsv"), "w") as f:
            w = csv.writer(f, delimiter="\t")
            w.writerow(["source", "species", "status", "reason", "rows"])
            w.writerows(rows)
        q.execute(
            """SELECT count(*),count(*) FILTER(
                                WHERE d.is_bsj)
FROM
    (SELECT species,bsj_id,partner_symbol,bool_or(binding_region_circ='BSJ supported') is_bsj
     FROM circ_mrna_chimeric_d
     GROUP BY 1,2,3)d
JOIN release_relation r ON r.species=d.species
AND r.bsj_id=d.bsj_id
AND r.gene=d.partner_symbol
WHERE release_id=%s""",
            (rid,),
        )
        summary["D_intersection"], summary["Db_intersection"] = q.fetchone()
        q.execute(
            "INSERT INTO source_release_summary VALUES (%s,%s)", (rid, json.dumps(summary))
        )
    (run_root() / "results" / ("summary_" + variant + ".json")).write_text(
        json.dumps(summary, indent=2) + "\n"
    )
    print(json.dumps(summary), flush=True)
    return rid


from db.common import CODE, run_root, atomic


def graphs(c, m):
    releases = {
        v: json.loads((run_root() / "results" / f"release_{v}.json").read_text())["release"]
        for v in ["main", "restricted"]
    }
    inputs = {}
    edges = {}
    with c.cursor() as q:
        for name in ["D_all", "D_bsj", "R_main", "R_restricted"]:
            if name.startswith("D_"):
                where = " WHERE binding_region_circ='BSJ supported'" if name == "D_bsj" else ""
                sql = (
                    "SELECT species,bsj_id,gene FROM (SELECT DISTINCT species,bsj_id,partner_symbol AS gene FROM circ_mrna_chimeric_d"
                    + where
                    + ') x ORDER BY species COLLATE "C",bsj_id,gene COLLATE "C"'
                )
                q.execute(sql)
            else:
                q.execute(
                    """SELECT species,bsj_id,gene
FROM release_relation
WHERE release_id=%s
    AND bsj_id IN
        (SELECT bsj_id
         FROM circ_mrna_chimeric_d)
ORDER BY species COLLATE \"C\",bsj_id,gene COLLATE \"C\"""",
                    (releases[name[2:]],),
                )
            rows = q.fetchall()
            edges[name] = set(rows)
            p = run_root() / "graphs" / (name + ".tsv")
            with p.open("w", newline="") as f:
                w = csv.writer(f, delimiter="\t", lineterminator="\n")
                w.writerow(["species", "bsj_id", "gene"])
                w.writerows(rows)
            gz = p.with_suffix(".tsv.gz")
            with gz.open("wb") as raw:
                with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as z:
                    z.write(p.read_bytes())
            inputs[name] = {"path": str(gz), "rows": len(rows), "format": "tsv.gz"}
        q.execute("SELECT DISTINCT bsj_id,species FROM circ_mrna_chimeric_d ORDER BY bsj_id")
        rows = q.fetchall()
    sm = run_root() / "graphs/species_map.tsv"
    with sm.open("w") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(["bsj_id", "species"])
        w.writerows(rows)
    observed = {
        v + "_" + contact: len(edges["D_" + contact] & edges["R_" + v])
        for v in ["main", "restricted"]
        for contact in ["all", "bsj"]
    }
    with c.cursor() as q:
        q.execute("SELECT payload FROM catalog.candidate_metadata WHERE singleton")
        catalog_id = q.fetchone()[0]["catalog_id"]
    result = {
        "catalog_id": catalog_id,
        "validation_passed": True,
        "inputs": inputs,
        "mapping_sources": [],
        "species_map": {"path": str(sm)},
        "releases": releases,
        "observed": observed,
    }
    atomic(run_root() / "graphs/input_manifest.json", result)
    with c.cursor() as q:
        q.execute("SELECT release_id,payload FROM source_release_summary ORDER BY release_id")
        summaries = [x[1] for x in q.fetchall()]
        for variant, rid in releases.items():
            q.execute(
                """SELECT species,circ_bsj_id,mrna_id
FROM release_axis
WHERE release_id=%s
GROUP BY 1,2,3
EXCEPT
SELECT species,bsj_id,gene
FROM release_relation
WHERE release_id=%s""",
                (rid, rid),
            )
            assert not q.fetchall()
            q.execute(
                """SELECT species,bsj_id,gene
FROM release_relation
WHERE release_id=%s
EXCEPT
SELECT species,circ_bsj_id,mrna_id
FROM release_axis
WHERE release_id=%s
GROUP BY 1,2,3""",
                (rid, rid),
            )
            assert not q.fetchall()
    atomic(
        run_root() / "results/convergence.json",
        {
            "observed": observed,
            "release_summaries": summaries,
            "bidirectional_full_R_difference": 0,
        },
    )
    return result


def small_permutation(c, m):
    if m.get("profile") != "synthetic":
        return {
            "status": "not_run",
            "reason": "No automatic randomization of full real-data graphs; use the separate analysis entry point",
        }
    from analysis.run import run

    cfg = run_root() / "graphs/smoke_config.json"
    atomic(cfg, {"N": 3, "base_seed": 1, "proposals_per_edge": 2, "lazy": 0.5})
    return run(
        cfg,
        "smoke",
        run_root() / "results/permutation_smoke",
        workers=1,
        manifest=run_root() / "graphs/input_manifest.json",
    )


def summary(c, m):
    tables = []
    with c.cursor() as q:
        for label, sql in [
            ("catalog_BSJ", "SELECT count(*) FROM catalog.circ_bsj_master"),
            ("catalog_isoforms", "SELECT count(*) FROM catalog.circ_isoform_master"),
            ("catalog_interactions", "SELECT count(*) FROM catalog.interaction_pair"),
        ]:
            q.execute(sql)
            tables.append([label, q.fetchone()[0], "catalog", None])
        q.execute("SELECT release_id,payload FROM source_release_summary")
        rs = q.fetchall()
        for rid, payload in rs:
            for metric in ["pairs", "axes", "R", "D_intersection", "Db_intersection"]:
                tables.append([metric, payload[metric], payload["variant"], rid])
        q.execute("""SELECT species,gene_symbol,count(*),sum(isoform_count)
FROM catalog.circ_bsj_master
GROUP BY 1,2
ORDER BY 3 DESC,species COLLATE \"C\",gene_symbol COLLATE \"C\" NULLS LAST""")
        gene_rows = q.fetchall()
        with (run_root() / "results/gene_distribution.tsv").open("w") as f:
            w = csv.writer(f, delimiter="\t")
            w.writerow(["species", "gene", "BSJ_count", "isoform_count"])
            w.writerows(gene_rows)
    with (run_root() / "results/summary.tsv").open("w") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["metric", "value", "scope", "release_id"])
        w.writerows(tables)
    return {
        "metrics": len(tables),
        "release_role": "main primary; restricted supplementary sensitivity",
        "randomization": "Fixture smoke only; not publication statistics",
    }


def link_statistics(c, run):
    """Record a completed analysis only after its input keys match this build."""
    from analysis.common import resolve_path, read_edges
    from analysis.summary import scan

    run = resolve_path(run)
    metadata, raw, missing = scan(run)
    science = metadata["science"]
    if missing or science["mode"] != "full" or science["N"] != 1000:
        raise ValueError("Only a complete full analysis can be linked")
    if set(science.get("input_paths", {})) != {"D_all", "D_bsj", "R_main", "R_restricted"}:
        raise ValueError("Analysis must explicitly identify its input graphs")
    with c.cursor() as q:
        q.execute("SELECT payload FROM catalog.candidate_metadata WHERE singleton")
        stored = q.fetchone()[0]
        if science.get("catalog_id") != stored["catalog_id"]:
            raise ValueError("Analysis belongs to another catalog")
        if stored.get("statistics_run") not in (None, metadata["run_id"]):
            raise ValueError("Catalog is already linked to another analysis")
        for variant in ["main", "restricted"]:
            rid = science["releases"][variant]
            q.execute("SELECT variant FROM analysis_release WHERE release_id=%s", (rid,))
            row = q.fetchone()
            if not row or row[0] != variant:
                raise ValueError("Analysis network does not match this build")
        for key, path in science["input_paths"].items():
            if key.startswith("D_"):
                clause = " WHERE binding_region_circ='BSJ supported'" if key == "D_bsj" else ""
                q.execute(
                    "SELECT DISTINCT species,bsj_id,partner_symbol FROM circ_mrna_chimeric_d"
                    + clause
                )
            else:
                q.execute(
                    """SELECT species,bsj_id,gene
FROM release_relation
WHERE release_id=%s
    AND bsj_id IN
        (SELECT bsj_id
         FROM circ_mrna_chimeric_d)""",
                    (science["releases"][key[2:]],),
                )
            if set(q.fetchall()) != read_edges(resolve_path(path, run)):
                raise ValueError("Analysis graph keys differ from the current build: " + key)
        q.execute(
            """UPDATE catalog.candidate_metadata
            SET payload=payload || %s::jsonb WHERE singleton""",
            (json.dumps({"statistics_run": metadata["run_id"]}),),
        )
    return {"statistics_run": metadata["run_id"]}
