"""Run functions for CRITIC research data."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import argparse
import os
import json
from db.common import resolve_path, CODE, check_output, atomic, connect, TransactionView

STAGES = [
    "schema",
    "atlas",
    "isoforms",
    "sites",
    "mapping",
    "contacts",
    "completion",
    "sequences",
    "profiles",
    "raw_evidence",
    "classification",
    "releases",
    "graphs",
    "small_permutation",
    "summary",
]
REQUIRED = [
    "atlas_human",
    "atlas_mouse",
    "atlas_sequence_human",
    "atlas_sequence_mouse",
    "isoforms_human",
    "isoforms_mouse",
    "sites_human",
    "sites_mouse",
    "circbase_human",
    "circbase_mouse",
    "mouse_accession_map",
    "chain_human",
    "chain_mouse",
    "genome_human",
    "genome_mouse",
    "circtarget",
    "tarbase_human",
    "tarbase_mouse",
    "mirtarbase_human",
    "mirtarbase_mouse",
]


def preflight(manifest, data, reference, out):
    m = json.loads(resolve_path(manifest).read_text())
    from db.mapping import validate_contact_mode

    validate_contact_mode(m.get("contact_category_mode", "source_annotation"))
    m["_files"] = {}
    for name in sorted(set(REQUIRED) | set(m["files"])):
        if name not in m["files"]:
            raise ValueError("Missing input manifest entry: " + name)
        entry = m["files"][name]
        if entry.get("root") not in {"data", "reference"}:
            raise ValueError("Input root must be data or reference: " + name)
        root = reference if entry["root"] == "reference" else data
        p = resolve_path(entry["path"], resolve_path(root))
        if not p.is_file():
            raise FileNotFoundError("Missing " + name + ": " + str(p))
        m["_files"][name] = p
    if m.get("catalog_order") != "atlas_isoforms_sites_before_circbase":
        raise ValueError("Explicit catalog inclusion order is required")
    if (
        m["files"]["genome_human"].get("assembly") != "GRCh38"
        or m["files"]["genome_mouse"].get("assembly") != "GRCm38"
    ):
        raise ValueError(
            "Expected GRCh38 and GRCm38 references; never silently substitute GRCm39"
        )
    if m.get("profile") == "synthetic" and "sequence_validation" not in m["_files"]:
        raise ValueError("Synthetic fixture requires exact sequence references")
    if m.get("profile") != "synthetic" and "annotation_human" not in m["_files"]:
        raise ValueError("Full inputs require annotation_human GTF for missing host genes")
    if m.get("profile") != "synthetic" and "circbase_sequence_human" not in m["_files"]:
        raise ValueError("Full inputs require the preserved circBase human FASTA")
    if m.get("profile") != "synthetic" and (
        not {
            "historical_accession_mapping",
            "catalog_unresolved_snapshot",
            "exact_reassignments",
        }
        <= m["_files"].keys()
    ):
        raise ValueError(
            "Full-source reproduction requires the versioned historical identity and unresolved mapping inputs"
        )
    if m.get("profile") != "synthetic" and m.get("target_scope") not in (
        "source_rule_mRNA",
        "A_broad",
        "B_protein_coding",
    ):
        raise ValueError(
            "Select an explicit target_scope in a new input manifest before any database mutation"
        )
    return m


def schema(c, m):
    with c.cursor() as q:
        q.execute("""SELECT count(*)
FROM pg_class c
JOIN pg_namespace n ON n.oid=c.relnamespace
WHERE n.nspname IN ('public','catalog')
    AND c.relkind IN ('r','v','m')""")
        if q.fetchone()[0]:
            raise ValueError("Schema stage requires an empty dedicated database")
        q.execute((CODE / "schema.sql").read_text())
        q.execute("SET search_path TO public,catalog")
    return {"execution": "schema applied to an empty dedicated database"}


def main():
    ap = argparse.ArgumentParser(
        description="CRITIC source-to-summary dedicated database pipeline"
    )
    ap.add_argument("command", choices=["check", "run", "stages", "link-statistics"])
    ap.add_argument("--manifest", type=resolve_path)
    ap.add_argument("--data-root", type=resolve_path)
    ap.add_argument("--reference-root", type=resolve_path)
    ap.add_argument("--run-dir", type=resolve_path)
    ap.add_argument("--database")
    ap.add_argument(
        "--cohort", type=resolve_path, help="Explicit exact-BSJ completion cohort TSV"
    )
    ap.add_argument("--through", choices=STAGES, default="summary")
    ap.add_argument(
        "--allow-full",
        action="store_true",
        help="Explicitly permit the supplied full source manifest; does not enable full permutation tests",
    )
    ap.add_argument("--statistics-run", type=resolve_path)
    a = ap.parse_args()
    if a.command == "link-statistics":
        if not a.database or not a.statistics_run:
            ap.error("--database and --statistics-run are required")
        os.environ["CRITIC_TEST_DBNAME"] = a.database
        from db.networks import link_statistics

        c = connect()
        try:
            print(json.dumps(link_statistics(c, a.statistics_run)))
            c.commit()
        finally:
            c.close()
        return
    if a.command == "stages":
        print("\n".join(STAGES))
        return
    for name in ["manifest", "data_root", "reference_root", "run_dir", "database"]:
        if getattr(a, name) is None:
            ap.error("--" + name.replace("_", "-") + " is required")
    if not __import__("re").fullmatch("critic_build_repo_[a-z0-9_]+", a.database):
        raise ValueError("Target must be a dedicated critic_build_repo_<run> database")
    m = preflight(a.manifest, a.data_root, a.reference_root, a.run_dir)
    if m["profile"] != "synthetic" and (not a.allow_full):
        raise ValueError(
            "Full-source execution requires --allow-full; no automatic full rebuild"
        )
    os.environ.update(
        CRITIC_RUN_DIR=str(a.run_dir.resolve()),
        CRITIC_DATA_DIR=str(a.data_root.resolve()),
        CRITIC_REFERENCE_DIR=str(a.reference_root.resolve()),
        CRITIC_TEST_DBNAME=a.database,
    )
    if a.command == "check":
        print(json.dumps({"checked_inputs": len(m["_files"]), "database_contacted": False}))
        return
    if a.cohort is not None:
        if not a.cohort.is_file():
            raise FileNotFoundError(a.cohort)
        m["completion_scope"] = {"path": str(a.cohort)}
    if (
        m.get("profile") != "synthetic"
        and STAGES.index(a.through) >= STAGES.index("completion")
        and a.cohort is None
    ):
        raise ValueError(
            "Final source build requires --cohort with the explicit annotation-completion keys"
        )
    check_output(a.run_dir)
    import db.load_catalog as catalog
    import db.evidence as evidence
    import db.networks as analysis
    from db.annotation_completion import complete

    functions = {
        "schema": schema,
        "atlas": catalog.load_atlas,
        "isoforms": catalog.load_isoforms,
        "sites": catalog.load_sites,
        "mapping": catalog.map_circbase,
        "contacts": catalog.load_contacts,
        "completion": complete,
        "sequences": catalog.reconstruct,
        "profiles": catalog.profiles,
        "raw_evidence": evidence.ingest,
        "classification": evidence.classify,
        "releases": evidence.build,
        "graphs": analysis.graphs,
        "small_permutation": analysis.small_permutation,
        "summary": analysis.summary,
    }
    out = a.run_dir.resolve()
    c = connect()
    try:
        for name in STAGES[: STAGES.index(a.through) + 1]:
            if name == "completion" and "completion_scope" not in m:
                continue
            try:
                with c.cursor() as q:
                    q.execute("SET search_path TO public,catalog")
                result = functions[name](c, m)
                c.commit()
                atomic(out / "results" / (name + ".json"), result)
                print("Completed " + name, flush=True)
            except BaseException:
                c.rollback()
                raise
    finally:
        c.close()


if __name__ == "__main__":
    main()
