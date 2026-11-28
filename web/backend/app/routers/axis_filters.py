from app.identifiers import resolve_bsj, resolve_numeric_bsj, release_metadata
import os
from app.responses import header, data_release, resolve_release_selector
from app.export_schema import AXIS_HEADERS, AXIS_SELECT, serialize

"""Shared server filters for CRITIC axis lists, convergence and downloads."""
import csv
import io
import json
from fastapi import HTTPException
from app.responses import StreamingResponse
from app.database import get_db, get_db_stream

MAIN = os.environ["CRITIC_MAIN_RELEASE"]
RESTRICTED = os.environ["CRITIC_RESTRICTED_RELEASE"]
CLASSES = {"reporter", "target_RNA", "target_protein", "expression_profile"}
SOURCES = {"miRTarBase2025", "TarBase9"}
ORDER = "a.selected_group_count DESC,a.species,a.circ_bsj_id,a.mirna_id,a.mrna_id"


def choices(value, allowed, label):
    values = sorted(set(value.split(","))) if value else []
    if any((v not in allowed for v in values)):
        raise HTTPException(422, "Unknown " + label)
    return values


def prepare(
    cur,
    release_id=None,
    restricted=False,
    species=None,
    assay=None,
    source=None,
    convergence=False,
    bsj_supported=False,
    bsj_id=None,
    mirna_symbol=None,
    mrna_symbol=None,
    identity_resolved=False,
):
    from app.routers.source_release import active, bsj_cache

    rid = resolve_release_selector(release_id) or (RESTRICTED if restricted else MAIN)
    if restricted and rid != RESTRICTED:
        raise HTTPException(422, "Restricted option conflicts with release_id")
    if rid not in {MAIN, RESTRICTED}:
        raise HTTPException(
            422, "This endpoint supports the configured default and restricted networks"
        )
    rel = active(cur, rid)
    selected = choices(assay, CLASSES, "assay")
    sources = choices(source, SOURCES, "source")
    allowed = sorted(CLASSES - ({"expression_profile"} if rid == RESTRICTED else set()))
    if rid == RESTRICTED and "expression_profile" in selected:
        raise HTTPException(422, "Profiling cannot select pairs under restricted")
    if species and species not in {"Homo sapiens", "Mus musculus"}:
        raise HTTPException(422, "Unknown species")
    if bsj_supported and (not convergence):
        raise HTTPException(422, "BSJ-supported applies to the chimeric contact in convergence")
    if bsj_id is not None:
        if not identity_resolved:
            bsj_id = resolve_numeric_bsj(cur, bsj_id, species)["bsj_id"]
        bsj_cache(cur, rid, bsj_id)
    row_where = [
        "e.release_id=a.release_id",
        "e.species=a.species",
        "e.mirna_id=a.mirna_id",
        "e.mrna_id=a.mrna_id",
    ]
    row_args = []
    if selected:
        row_where.append("e.classes && %s::text[]")
        row_args.append(selected)
    if sources:
        row_where.append("e.source=ANY(%s::text[])")
        row_args.append(sources)
    row_sql = " AND ".join(row_where)
    where = ["a.release_id=%s"]
    args = [rid]
    for column, value in [
        ("species", species),
        ("circ_bsj_id", bsj_id),
        ("mirna_id", mirna_symbol),
        ("mrna_id", mrna_symbol),
    ]:
        if value is not None and value != "":
            where.append("a." + column + "=%s")
            args.append(value)
    if selected or sources:
        where.append("EXISTS (SELECT 1 FROM web_eligible_evidence e WHERE " + row_sql + ")")
        args += row_args
    if convergence:
        contact = " AND d.binding_region_circ='BSJ supported'" if bsj_supported else ""
        where.append(
            "EXISTS (SELECT 1 FROM circ_mrna_chimeric_d d WHERE d.species=a.species AND d.bsj_id=a.circ_bsj_id AND d.partner_symbol=a.mrna_id"
            + contact
            + ")"
        )
    contributing = (
        "ARRAY(SELECT DISTINCT cl FROM web_eligible_evidence e CROSS JOIN LATERAL unnest(e.classes) cl WHERE "
        + row_sql
        + " AND cl=ANY(%s::text[]) ORDER BY cl)"
    )
    return (rel, " AND ".join(where), args, contributing, row_args + [selected or allowed])


def list_axes(
    circrna_id=None,
    bsj_id=None,
    page=1,
    page_size=50,
    compat=False,
    include_contact_support=False,
    **filters
):
    if include_contact_support and not filters.get("convergence"):
        raise HTTPException(422, "Contact support requires convergence=true")
    with get_db() as cur:
        if circrna_id is not None:
            row = resolve_bsj(cur, circrna_id, filters.get("species"))
            if not row:
                raise HTTPException(404, "CircRNA not found")
            bsj_id = row["bsj_id"]
        rel, where, args, contributing, cargs = prepare(
            cur, bsj_id=bsj_id, identity_resolved=circrna_id is not None, **filters
        )
        candidate = release_metadata(cur)
        cur.execute(
            "SELECT count(*) n,count(DISTINCT (a.species,a.circ_bsj_id,a.mrna_id)) relations FROM release_axis a WHERE "
            + where,
            args,
        )
        counts = dict(cur.fetchone())
        cur.execute(
            "SELECT " + AXIS_SELECT
            + contributing
            + " AS contributing_evidence_classes FROM release_axis a WHERE "
            + where
            + " ORDER BY "
            + ORDER
            + " LIMIT %s OFFSET %s",
            cargs + args + [page_size, (page - 1) * page_size],
        )
        rows = []
        for row in cur.fetchall():
            x = dict(row)
            x.update(
                mirna_symbol=x["mirna_id"],
                mrna_symbol=x["mrna_id"],
                unique_isoform_count=x["distinct_isoform_count"],
                evidence_group_count=x["selected_group_count"],
                mirna_mrna_source_set=x["source_eligible"],
                triplet_class="source_annotation_candidate",
                evidence_observation_count=None,
            )
            if compat:
                x["isoform_support_count"] = x["selected_combination_count"]
            rows.append(x)
        if include_contact_support and rows:
            keys = sorted({(r["species"], r["circ_bsj_id"], r["mrna_id"]) for r in rows})
            values = ",".join(["(%s,%s,%s)"] * len(keys))
            cur.execute(
                """SELECT d.species,d.bsj_id,d.partner_symbol,bool_or(d.binding_region_circ='BSJ supported') AS bsj,
       bool_or(d.binding_region_circ='nonBSJ supported') AS non_bsj
FROM public.circ_mrna_chimeric_d d
JOIN (
VALUES """
                + values
                + ") AS k(species,bsj_id,target) ON d.species=k.species AND d.bsj_id=k.bsj_id AND d.partner_symbol=k.target GROUP BY d.species,d.bsj_id,d.partner_symbol",
                [v for key in keys for v in key],
            )
            support = {
                (r["species"], r["bsj_id"], r["partner_symbol"]): r for r in cur.fetchall()
            }
            for row in rows:
                flags = support.get((row["species"], row["circ_bsj_id"], row["mrna_id"]))
                row["contact_bsj_support"] = (
                    "BSJ-supported"
                    if flags and flags["bsj"]
                    else "non-BSJ-supported" if flags and flags["non_bsj"] else None
                )
                row["contact_support_flags"] = (
                    {"bsj": flags["bsj"], "non_bsj": flags["non_bsj"]} if flags else None
                )
        return dict(
            candidate_metadata=candidate,
            total=counts["n"],
            relation_total=counts["relations"],
            results=rows,
            page=page,
            page_size=page_size,
            release_id=rel["release_id"],
            selection_policy=rel["policy_version"],
            schema_version="critic-web-v3",
            unit="unique BSJ-miRNA-mRNA axis",
            support_scope="full selected release pair; filters select pairs without redefining stored support counts",
            filters=filters,
        )


HEADERS = AXIS_HEADERS


def export_axes(circrna_id=None, **filters):
    with get_db() as cur:
        if circrna_id is not None:
            resolved=resolve_bsj(cur,circrna_id,filters.get("species"))
            if filters.get("bsj_id") is not None and filters["bsj_id"]!=resolved["bsj_id"]:
                raise HTTPException(422,"Conflicting numeric and explicit identifiers")
            filters.update(bsj_id=resolved["bsj_id"],identity_resolved=True)
        rel, where, args, contributing, cargs = prepare(cur, **filters)
        candidate=release_metadata(cur)
        data_release(candidate)
    query = 'SELECT '+AXIS_SELECT + contributing + ' AS contributing_evidence_classes FROM release_axis a WHERE ' + where + ' ORDER BY ' + ORDER

    def stream():
        applied = dict(filters, network='restricted' if rel['release_id']==RESTRICTED else 'default')
        if circrna_id is not None:
            applied.pop('bsj_id', None); applied['circrna_id']=circrna_id
        yield header(candidate, 'unique BSJ-miRNA-mRNA axis', applied)
        with get_db_stream() as cur:
            cur.execute(query, cargs + args)
            buf = io.StringIO()
            csv.writer(buf, delimiter='\t').writerow(HEADERS)
            yield buf.getvalue()
            while True:
                rows = cur.fetchmany(1000)
                if not rows:
                    break
                buf = io.StringIO()
                writer = csv.writer(buf, delimiter='\t')
                for row in rows:
                    writer.writerow(serialize(row, HEADERS))
                yield buf.getvalue()
    return StreamingResponse(stream(), media_type='text/tab-separated-values', headers={'Content-Disposition': 'attachment; filename=CRITIC_axes.tsv'})
