"""Table and case exports from a prepared research database and completed outputs."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import csv, json, os, collections, argparse, math
from types import SimpleNamespace
from db import annotation_completion as context
from analysis.common import resolve_path


def resolve_case(cur, identifier, species="Homo sapiens"):
    """Resolve a case by exact source identity and species, never by a stored integer."""
    cur.execute(
        """SELECT b.bsj_id
FROM catalog.circ_bsj_master b
WHERE b.species=%s
    AND (b.circrna_id=%s
         OR EXISTS
             (SELECT 1
              FROM catalog.bsj_alias a
              WHERE a.bsj_id=b.bsj_id
                  AND a.species=b.species
                  AND a.alias=%s))
ORDER BY b.bsj_id""",
        (species, identifier, identifier),
    )
    rows = cur.fetchall()
    if not rows:
        raise ValueError("Case identifier not found: " + identifier)
    if len(rows) != 1:
        raise ValueError("Ambiguous case identifier: " + identifier)
    return rows[0][0]


def percent(value, denominator):
    """A zero denominator has no defined percentage."""
    return 100 * value / denominator if denominator else None


def case_and_table_data(ctx):
    RUN, COVERAGE, DB = (ctx.RUN, ctx.COVERAGE, ctx.DB)
    connect, save, tsv = (ctx.connect, ctx.save, ctx.tsv)
    CODE = ctx.CODE
    import collections

    rel = {
        v: json.loads((RUN / "results" / f"release_{v}.json").read_text())["release"]
        for v in ["main", "restricted"]
    }
    out = RUN / "table_figure_inputs"
    out.mkdir(exist_ok=True)
    with connect(readonly=True) as c:
        with c.cursor() as q:
            q.execute(
                "SET search_path TO public,catalog;SET max_parallel_workers_per_gather=0;SET work_mem='128MB';SET statement_timeout='30min'"
            )
            main = rel["main"]
            cases = {}
            mirnas = []
            target_panel = []
            component = []
            for label, accession in [
                ("bard1", "hsa-BARD1_0004"),
                ("cirs7", "hsa_circ_0001946"),
            ]:
                bid = resolve_case(q, accession)
                q.execute(
                    """SELECT bsj_id,circrna_id,circrna_id_alt,species,chr,bsj_start,bsj_end,strand,isoform_count,
       interaction_count
FROM catalog.circ_bsj_master
WHERE bsj_id=%s""",
                    (bid,),
                )
                identity = q.fetchone()
                q.execute(
                    "SELECT * FROM release_axis WHERE release_id=%s AND circ_bsj_id=%s ORDER BY mirna_id,mrna_id",
                    (main, bid),
                )
                fields = [d[0] for d in q.description]
                axes = [dict(zip(fields, r)) for r in q.fetchall()]
                tsv(out / (label + "_axes.tsv"), fields, [[r[k] for k in fields] for r in axes])
                q.execute(
                    "SELECT DISTINCT partner_symbol FROM circ_mrna_chimeric_d WHERE bsj_id=%s",
                    (bid,),
                )
                D = {r[0] for r in q.fetchall()}
                conv = [r for r in axes if r["mrna_id"] in D]
                summary = {
                    "identity": identity,
                    "axes": len(axes),
                    "miRNAs": len({r["mirna_id"] for r in axes}),
                    "targets": len({r["mrna_id"] for r in axes}),
                    "overlap_axes": len(conv),
                    "overlap_targets": len({r["mrna_id"] for r in conv}),
                }
                cases[label] = summary
                groups = collections.defaultdict(list)
                for r in axes:
                    groups[r["mirna_id"]].append(r)
                for mi, aa in groups.items():
                    mirnas.append(
                        [
                            label,
                            mi,
                            len(aa),
                            len({r["mrna_id"] for r in aa}),
                            max((r["distinct_isoform_count"] for r in aa)),
                            max((r["circ_evidence_records"] for r in aa)),
                            main,
                        ]
                    )
                if label == "bard1":
                    for g in sorted({r["mrna_id"] for r in conv} | {"BCL2", "MYH9", "XRCC5"}):
                        aa = [r for r in axes if r["mrna_id"] == g]
                        q.execute(
                            """SELECT count(*),array_agg(DISTINCT binding_region_circ)
FROM catalog.interaction_pair
WHERE bsj_id=%s
    AND partner_symbol=%s
    AND evidence_class='chimeric_read_supported'""",
                            (bid, g),
                        )
                        n, regions = q.fetchone()
                        target_panel.append(
                            [
                                g,
                                len(aa),
                                ";".join((r["mirna_id"] for r in aa)),
                                g in D,
                                n,
                                ";".join(x for x in (regions or []) if x is not None),
                                main,
                            ]
                        )
                else:
                    a = next(
                        (
                            r
                            for r in axes
                            if r["mirna_id"] == "hsa-miR-7-5p" and r["mrna_id"] == "EGFR"
                        ),
                        None,
                    )
                    if a is None:
                        summary["component_status"] = "axis_absent"
                        continue
                    for comp, metric, value in [
                        (
                            "circRNA-miRNA",
                            "distinct_isoform_models",
                            a["distinct_isoform_count"],
                        ),
                        ("circRNA-miRNA", "annotation_records", a["circ_evidence_records"]),
                        ("miRNA-target", "distinct_PMIDs", a["distinct_pmid_count"]),
                        (
                            "miRNA-target",
                            "source_publication_groups",
                            a["selected_group_count"],
                        ),
                        ("miRNA-target", "eligible_source_records", a["evidence_row_count"]),
                    ]:
                        component.append(
                            ["ciRS-7|hsa-miR-7-5p|EGFR", comp, metric, value, main]
                        )
            q.execute("""SELECT count(*),count(*) FILTER(
                                WHERE isoform_count>0),count(*) FILTER(
                                                                       WHERE interaction_count>0),sum(isoform_count),
                                                                sum(interaction_count)
FROM catalog.circ_bsj_master""")
            total, ni, ninter, isoc, interc = q.fetchone()
            q.execute(
                "SELECT count(*) FROM release_bsj_cache WHERE release_id=%s AND axis_count>0",
                (main,),
            )
            naxis = q.fetchone()[0]
            tsv(
                out / "figure3_coverage.tsv",
                [
                    "category",
                    "BSJ_entries",
                    "percent_of_catalog",
                    "catalog_denominator",
                    "axis_label",
                    "release",
                ],
                [
                    [k, n, percent(n, total), total, "Number of BSJ entries", main]
                    for k, n in [
                        ("With isoforms", ni),
                        ("With interactions", ninter),
                        ("With candidate axes", naxis),
                    ]
                ],
            )
            q.execute(
                "SELECT evidence_class,count(*) FROM catalog.interaction_pair GROUP BY 1 ORDER BY 1"
            )
            ev = q.fetchall()
            tsv(
                out / "table3_figure3_evidence.tsv",
                [
                    "evidence_class",
                    "annotation_records",
                    "percent_of_interactions",
                    "denominator",
                ],
                [[k, n, percent(n, interc), interc] for k, n in ev],
            )
            table2 = [
                ["catalog_BSJ_entries", total],
                ["isoform_records", isoc],
                ["interaction_records", interc],
                ["BSJs_with_isoforms", ni],
                ["BSJs_with_interactions", ninter],
                ["BSJs_with_main_axes", naxis],
            ]
            convergence = {}
            for v, rid in rel.items():
                q.execute(
                    "SELECT payload FROM source_release_summary WHERE release_id=%s", (rid,)
                )
                s = q.fetchone()[0]
                table2.extend(
                    [
                        [v + "_" + k, s[k]]
                        for k in ["axes", "R", "pairs", "D_intersection", "Db_intersection"]
                    ]
                )
                for d in ["all", "bsj"]:
                    clause = " AND binding_region_circ='BSJ supported'" if d == "bsj" else ""
                    q.execute(
                        "SELECT count(DISTINCT d.bsj_id),count(DISTINCT d.bsj_id) FILTER(WHERE EXISTS(SELECT 1 FROM release_relation r WHERE r.release_id=%s AND r.species=d.species AND r.bsj_id=d.bsj_id AND r.gene=d.partner_symbol)) FROM circ_mrna_chimeric_d d WHERE EXISTS(SELECT 1 FROM release_bsj_cache cc WHERE cc.release_id=%s AND cc.bsj_id=d.bsj_id AND cc.axis_count>0)"
                        + clause,
                        (rid, rid),
                    )
                    both, shared = q.fetchone()
                    convergence[v + "_" + d] = {
                        "BSJs_in_both_layers": both,
                        "BSJs_with_shared_target": shared,
                        "percent": percent(shared, both),
                    }
            tsv(out / "table2.tsv", ["metric", "value"], table2)
            save(out / "convergence_BSJ_counts.json", convergence)
            tsv(
                out / "figure4_mirna_panel.tsv",
                [
                    "case",
                    "mirna",
                    "candidate_axes",
                    "unique_targets",
                    "circ_component_isoform_models",
                    "circ_annotation_records",
                    "release",
                ],
                sorted(mirnas, key=lambda r: (r[0], -r[2], r[1])),
            )
            tsv(
                out / "figure4_target_panel.tsv",
                [
                    "target",
                    "candidate_axes",
                    "mirnas",
                    "protein_coding_contact_overlap",
                    "contact_records",
                    "contact_regions",
                    "release",
                ],
                sorted(target_panel, key=lambda r: (-r[1], r[0])),
            )
            tsv(
                out / "figure4_component_panel.tsv",
                ["axis", "component", "measure", "value", "release"],
                component,
            )
    save(out / "case_summary.json", cases)
    print(json.dumps(cases), flush=True)


def case_contact_metrics(ctx):
    RUN, COVERAGE, DB = (ctx.RUN, ctx.COVERAGE, ctx.DB)
    connect, save, tsv = (ctx.connect, ctx.save, ctx.tsv)
    CODE = ctx.CODE

    values = []
    host = []
    for database in [DB]:
        with connect(readonly=True) as c:
            with c.cursor() as q:
                bid = resolve_case(q, "hsa-BARD1_0004")
                q.execute(
                    "SELECT count(*) FROM catalog.interaction_pair WHERE bsj_id=%s AND evidence_class='chimeric_read_supported'",
                    (bid,),
                )
                total = q.fetchone()[0]
                q.execute(
                    """SELECT pair_id,partner_symbol,chimeric_read_count,cell_line_tissue,binding_region_circ
FROM catalog.interaction_pair
WHERE bsj_id=%s
    AND partner_symbol='BARD1'
    AND evidence_class='chimeric_read_supported'
ORDER BY pair_id""",
                    (bid,),
                )
                rows = q.fetchall()
                values.append(
                    {
                        "total_contact_records": total,
                        "host_records": len(rows),
                        "host_read_sum": (
                            sum(r[2] for r in rows)
                            if rows and all(r[2] is not None for r in rows)
                            else None
                        ),
                        "host_read_missing": sum(r[2] is None for r in rows),
                        "host_context_labels": len({r[3] for r in rows}),
                        "binding_region_labels": sorted(
                            {r[4] for r in rows if r[4] is not None}
                        ),
                    }
                )
                host.append(rows)
    save(RUN / "evidence/case_contact_metrics.json", {"candidate": values[0]})
    tsv(
        RUN / "table_figure_inputs/bard1_host_contact_records.tsv",
        ["pair_id", "target", "chimeric_read_count", "cell_line_tissue", "contact_region"],
        host[0],
    )
    print(json.dumps(values[0]))


def source_coverage_tables(ctx):
    RUN, COVERAGE, DB = (ctx.RUN, ctx.COVERAGE, ctx.DB)
    connect, save, tsv = (ctx.connect, ctx.save, ctx.tsv)
    CODE = ctx.CODE
    import collections

    if COVERAGE is None:
        raise ValueError(
            "--coverage must supply the directory containing fl_circas_coverage.tsv"
        )
    source = list(csv.DictReader(open(COVERAGE / "fl_circas_coverage.tsv"), delimiter="\t"))
    if not source:
        raise ValueError("Empty coverage ledger")
    seen = set()
    for row in source:
        key = (row["species"], row["reason"])
        if row["species"] not in ("Homo sapiens", "Mus musculus") or key in seen:
            raise ValueError("Unknown species or duplicate coverage category")
        seen.add(key)
        if int(row["BSJs"]) < 0 or int(row["isoform_records"]) < int(row["BSJs"]):
            raise ValueError("Invalid BSJ/isoform coverage counts")
    output = []
    for sp in ["Homo sapiens", "Mus musculus"]:
        rows = [r for r in source if r["species"] == sp]
        for metric, col in [
            ("source_distinct_BSJs", "BSJs"),
            ("source_isoform_records", "isoform_records"),
        ]:
            output.append(
                [
                    sp,
                    metric,
                    sum((int(r[col]) for r in rows)),
                    "all provider rows; source coverage ledger",
                ]
            )
        for metric, col in [
            ("retained_distinct_BSJs", "BSJs"),
            ("retained_isoform_records", "isoform_records"),
        ]:
            output.append(
                [
                    sp,
                    metric,
                    sum(
                        (
                            int(r[col])
                            for r in rows
                            if r["reason"]
                            in [
                                "linked_at_original_atlas_stage",
                                "excluded_by_atlas_only_rule_final_exact_match",
                            ]
                        )
                    ),
                    "retained exact-key source annotations",
                ]
            )
        for r in rows:
            if r["reason"] in [
                "final_exact_key_but_unresolved_mapping",
                "FL_circAS_only_exact_key_absent_from_final_catalog",
            ]:
                output.append(
                    [
                        sp,
                        r["reason"] + "_BSJs",
                        int(r["BSJs"]),
                        "not included; not a biological-quality classification",
                    ]
                )
                output.append(
                    [
                        sp,
                        r["reason"] + "_isoforms",
                        int(r["isoform_records"]),
                        "not included; not a biological-quality classification",
                    ]
                )
    folder = RUN / "table_figure_inputs"
    folder.mkdir(exist_ok=True)
    tsv(
        folder / "table1_figure2_source_coverage.tsv",
        ["species", "metric", "value", "definition_and_evidence"],
        output,
    )
    for species in ["Homo sapiens", "Mus musculus"]:
        values = {r[1]: r[2] for r in output if r[0] == species}
        for unit in ["distinct_BSJs", "isoform_records"]:
            if not 0 <= values["retained_" + unit] <= values["source_" + unit]:
                raise ValueError("Retained coverage is not a subset of source coverage")
    print("Source/retained counting units and species ledger exported")


def species_counts(ctx):
    RUN, COVERAGE, DB = (ctx.RUN, ctx.COVERAGE, ctx.DB)
    connect, save, tsv = (ctx.connect, ctx.save, ctx.tsv)
    CODE = ctx.CODE

    rows = []
    with connect(readonly=True) as c:
        with c.cursor() as q:
            for variant in ["main", "restricted"]:
                r = json.loads((RUN / "results" / f"release_{variant}.json").read_text())
                q.execute(
                    """SELECT species,sum(axis_count),sum(distinct_mrna_count),count(*) FILTER(
                                                                        WHERE axis_count>0)
FROM public.release_bsj_cache
WHERE release_id=%s
GROUP BY species
ORDER BY species""",
                    (r["release"],),
                )
                for sp, *values in q.fetchall():
                    for metric, value in zip(
                        ["axes", "whole_R_from_per_BSJ_distinct_targets", "BSJs_with_axes"],
                        values,
                    ):
                        rows.append([metric, variant, sp, int(value)])
    tsv(
        RUN / "results/species_network_counts.tsv", ["unit", "policy", "species", "value"], rows
    )


def statistics_table(ctx):
    """Export checked counts from the supplied graphs and a completed paired run."""
    from analysis.common import validate_manifest, validate_graph_inputs, read_edges
    from analysis.summary import scan, statistics_of

    manifest = validate_manifest(ctx.GRAPH_MANIFEST)
    observed = validate_graph_inputs(manifest)
    edges = {k: read_edges(v["path"]) for k, v in manifest["inputs"].items()}
    result_path = resolve_path(ctx.STATISTICS_RESULT)
    result = json.loads(result_path.read_text())
    run = resolve_path(ctx.STATISTICS_RUN) if ctx.STATISTICS_RUN else result_path.parent
    metadata, raw, missing = scan(run)
    if missing or result.get("run_id") != metadata["run_id"]:
        raise ValueError("Incomplete run or result/run identity mismatch")
    if result.get("complete") is not True and result.get("passed") is not True:
        raise ValueError("Statistics result is not complete")
    science = metadata["science"]
    if science["observed"] != observed or science.get("releases", {}) != manifest.get(
        "releases", {}
    ):
        raise ValueError("Graph observations or network IDs differ from the completed run")
    for key, path in science.get("input_paths", {}).items():
        if key not in edges or read_edges(resolve_path(path, run)) != edges[key]:
            raise ValueError("Supplied graph keys differ from run inputs")
    edge_counts = {
        key: collections.Counter(sp for sp, _, _ in values) for key, values in edges.items()
    }
    for (contact, _), envelope in raw.items():
        for row in envelope["payload"]["species_results"]:
            expected = edge_counts["D_" + contact][row["species"]]
            if row["edge_count"] != expected:
                raise ValueError("Contact graph size differs from replicate metadata")
    rows = []
    for key, obs in observed.items():
        policy, contact = key.rsplit("_", 1)
        values = [
            raw[contact, i]["payload"]["totals"]["T_" + policy]
            for i in range(1, science["N"] + 1)
        ]
        computed = statistics_of(values, obs, science["N"])
        declared = result["results"][key]
        pairs = [
            ("observed", "observed"),
            ("null_mean", "null_mean"),
            ("null_sd", "null_sd" if "null_sd" in declared else "null_sample_sd"),
            ("exceedance_count", "exceedance_count" if "exceedance_count" in declared else "k"),
            (
                "p_empirical_upper",
                "p_empirical_upper" if "p_empirical_upper" in declared else "P",
            ),
            ("fold", "fold"),
        ]
        for actual, stored in pairs:
            left, right = computed[actual], declared[stored]
            if (left is None) != (right is None) or (
                left is not None and not math.isclose(left, right, rel_tol=1e-10, abs_tol=1e-10)
            ):
                raise ValueError(
                    "Stored result disagrees with paired raw values: " + key + "/" + stored
                )
        n, k = computed["N_completed"], computed["exceedance_count"]
        prob = computed["p_empirical_upper"]
        rows.append(
            [
                key,
                policy,
                contact,
                len(edges["D_" + contact]),
                len(edges["R_" + policy]),
                obs,
                computed["null_mean"],
                computed["null_sd"],
                computed["fold"],
                k,
                f"{k+1}/{n+1}",
                f"{prob:.3f}",
                math.sqrt(prob * (1 - prob) / (n + 1)),
                *computed["exceedance_probability_wilson95"],
                metadata["run_id"],
            ]
        )
    folder = ctx.RUN / "table_figure_inputs"
    folder.mkdir(parents=True, exist_ok=True)
    ctx.tsv(
        folder / "statistics_panels.tsv",
        [
            "analysis",
            "selection_policy",
            "contact_scope",
            "D_edges",
            "statistical_domain_R",
            "observed",
            "null_mean",
            "null_sample_SD",
            "fold",
            "k",
            "exact_P",
            "rounded_P",
            "MC_SE_corrected_approx",
            "Wilson95_q_lower",
            "Wilson95_q_upper",
            "run_id",
        ],
        rows,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("table", choices=TABLES)
    parser.add_argument("--run-dir", type=resolve_path, required=True)
    parser.add_argument("--database")
    parser.add_argument("--graph-manifest", type=resolve_path)
    parser.add_argument("--statistics-result", type=resolve_path)
    parser.add_argument("--statistics-run", type=resolve_path)
    parser.add_argument("--coverage", type=resolve_path)
    args = parser.parse_args()
    if args.table == "statistics_table":
        if not args.graph_manifest or not args.statistics_result:
            parser.error("--graph-manifest and --statistics-result are required")
        ctx = SimpleNamespace(
            RUN=args.run_dir,
            GRAPH_MANIFEST=args.graph_manifest,
            STATISTICS_RESULT=args.statistics_result,
            STATISTICS_RUN=args.statistics_run,
            tsv=context.tsv,
        )
        statistics_table(ctx)
        return
    if not args.database:
        parser.error("--database is required for this table command")
    if not args.run_dir.is_dir():
        raise FileNotFoundError("Prepared run directory is missing")
    context.configure(args.run_dir, args.database, args.coverage)
    TABLES[args.table](context)


TABLES = {
    "case_and_table_data": case_and_table_data,
    "case_contact_metrics": case_contact_metrics,
    "source_coverage_tables": source_coverage_tables,
    "species_counts": species_counts,
    "statistics_table": statistics_table,
}
if __name__ == "__main__":
    main()
