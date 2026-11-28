"""Read-only BSJ search with shared predicates and bounded optional queries."""

import csv
import io
import json
import time
from typing import Optional
import psycopg2
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.routing import APIRoute
from app.database import get_db, get_db_stream
from app.responses import StreamingResponse
from app.identifiers import location_prefix, location_condition, attach_mapping_status
from app.routers.circrna import _escape_like
from app.routers import source_release
from app.routers.axis_filters import MAIN
from app.identifiers import release_metadata
from app.responses import header
from app.export_schema import serialize


class SearchRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        def names(dep):
            return {p.alias for p in dep.query_params}.union(
                *(names(d) for d in dep.dependencies)
            )

        allowed = names(self.dependant)

        async def checked(request: Request):
            unknown = set(request.query_params) - allowed
            if unknown:
                raise HTTPException(
                    422, "Unknown query parameter: " + ", ".join(sorted(unknown))
                )
            return await handler(request)

        return checked


router = APIRouter(prefix="/api/search", route_class=SearchRoute, tags=["Catalog search"])
EVIDENCE = ("predicted_only", "ago_clip_supported", "chimeric_read_supported")
AXES = "CASE WHEN cc.axis_count IS NOT NULL THEN cc.axis_count WHEN NOT EXISTS (SELECT 1 FROM circ_mirna_profile cp WHERE cp.bsj_id=b.bsj_id) THEN 0 END"
BASE = "catalog.circ_bsj_master b LEFT JOIN public.release_bsj_cache cc ON cc.bsj_id=b.bsj_id AND cc.release_id=%s"
CHIMERIC = "(SELECT count(*) FROM catalog.interaction_pair ip WHERE ip.bsj_id=b.bsj_id AND ip.evidence_class='chimeric_read_supported')"
FIELDS = (
    "b.bsj_id,b.circrna_id,b.gene_symbol,b.chr,b.bsj_start,b.bsj_end,b.strand,b.species,b.genome_assembly,b.circrna_type,b.circrna_id_alt,b.isoform_count,b.interaction_count,"
    + AXES
    + " AS cerna_axis_count,"
    + CHIMERIC
    + " AS chimeric_record_count"
)
SORTS = {
    "circrna_id": "b.circrna_id",
    "isoform_count": "b.isoform_count",
    "interaction_count": "b.interaction_count",
    "cerna_axis_count": "cerna_axis_count",
}
GROUPS = {
    "availability": ("has_isoform", "has_interaction", "has_axes", "has_chimeric"),
    "evidence": ("evidence_class", "evidence_classes"),
    "mapping": ("mapping",),
}


def filters(
    q: Optional[str] = None,
    species: Optional[str] = None,
    chr: Optional[str] = None,
    has_isoform: Optional[bool] = None,
    has_interaction: Optional[bool] = None,
    evidence_class: Optional[str] = None,
    evidence_classes: Optional[str] = None,
    has_axes: Optional[bool] = None,
    has_chimeric: Optional[bool] = None,
    mapping: Optional[str] = None,
):
    values = dict(
        q=q,
        species=species,
        chr=chr,
        has_isoform=has_isoform,
        has_interaction=has_interaction,
        evidence_class=evidence_class,
        evidence_classes=evidence_classes,
        has_axes=has_axes,
        has_chimeric=has_chimeric,
        mapping=mapping,
    )
    if species and species not in ("Homo sapiens", "Mus musculus"):
        raise HTTPException(422, "Unknown species")
    if mapping not in (None, "", "unresolved"):
        raise HTTPException(422, "Only explicit unresolved mapping status can be selected")
    if any(v not in EVIDENCE for v in evidence_values(values)):
        raise HTTPException(422, "Unknown evidence class")
    location_prefix(q)
    return values


def evidence_values(f):
    return sorted(
        set(
            ([f["evidence_class"]] if f.get("evidence_class") else [])
            + (f.get("evidence_classes") or "").split(",")
        )
        - {""}
    )


def condition(f, exclude=None):
    f = {k: v for k, v in f.items() if k not in GROUPS.get(exclude, ())}
    clauses, args = [], []
    q = f.get("q")
    if q:
        location = location_prefix(q)
        if location:
            sql, values = location_condition(location)
            clauses.append(sql)
            args.extend(values)
        elif q.lower().startswith("chr"):
            clauses.append("b.chr=%s")
            args.append(q)
        else:
            pattern = "%" + _escape_like(q) + "%"
            clauses.append(
                "b.bsj_id IN (SELECT bsj_id FROM catalog.circ_bsj_master WHERE gene_symbol ILIKE %s ESCAPE '\\' UNION SELECT bsj_id FROM catalog.circ_bsj_master WHERE circrna_id ILIKE %s ESCAPE '\\' UNION SELECT bsj_id FROM catalog.circ_bsj_master WHERE circrna_id_alt ILIKE %s ESCAPE '\\' UNION SELECT bsj_id FROM catalog.bsj_alias WHERE alias ILIKE %s ESCAPE '\\')"
            )
            args.extend([pattern] * 4)
    for key in ("species", "chr"):
        if f.get(key):
            clauses.append("b." + key + "=%s")
            args.append(f[key])
    for key, col in [("has_isoform", "b.isoform_count"), ("has_axes", AXES)]:
        if f.get(key) is not None:
            clauses.append("(" + col + ")" + (">0" if f[key] else "=0"))
    if f.get("has_interaction") is True:
        clauses.append("b.interaction_count>0")
    if f.get("has_chimeric") is not None:
        if f["has_chimeric"]:
            clauses.append(
                "b.bsj_id = ANY(ARRAY(SELECT DISTINCT ip.bsj_id FROM catalog.interaction_pair ip WHERE ip.evidence_class='chimeric_read_supported' AND ip.bsj_id IS NOT NULL))"
            )
        else:
            clauses.append(
                "NOT EXISTS (SELECT 1 FROM catalog.interaction_pair ip WHERE ip.bsj_id=b.bsj_id AND ip.evidence_class='chimeric_read_supported')"
            )
    evidence = evidence_values(f)
    if evidence:
        clauses.append(
            "EXISTS (SELECT 1 FROM catalog.interaction_pair ip WHERE ip.bsj_id=b.bsj_id AND ip.evidence_class=ANY(%s::text[]))"
        )
        args.append(evidence)
    if f.get("mapping"):
        clauses.append(
            "EXISTS (SELECT 1 FROM catalog.mapping_status ms WHERE ms.bsj_id=b.bsj_id AND ms.status='unresolved')"
        )
    return (" AND ".join(clauses) or "TRUE"), args


def ready(cur):
    rel = source_release.active(cur)
    if rel["release_id"] != MAIN:
        raise HTTPException(503, "Expected default network is not active")
    return rel


def interpretation(f):
    q = f.get("q")
    if not q:
        return "All catalog BSJs matching the selected filters."
    if location_prefix(q):
        return "Genomic-location prefix: chromosome and decimal BSJ start prefix, with selected species and filters."
    if q.lower().startswith("chr"):
        return "Exact chromosome query, with selected species and filters."
    return "Literal substring query across host gene, primary identifier and preserved aliases; selected filters are applied before pagination."


def decorate(cur, rows, f):
    if any(r["cerna_axis_count"] is None for r in rows):
        raise HTTPException(503, "Release cache entry missing; this is not a zero count")
    attach_mapping_status(cur, rows)
    if not rows:
        return
    cur.execute(
        """SELECT DISTINCT bsj_id,alias
FROM catalog.bsj_alias
WHERE bsj_id=ANY(%s::integer[])
    AND alias ILIKE %s ESCAPE '\\'
ORDER BY bsj_id,alias""",
        ([r["bsj_id"] for r in rows], "%" + _escape_like(f.get("q") or "") + "%"),
    )
    aliases = {}
    canonical = {r["bsj_id"]: r["circrna_id"] for r in rows}
    for r in cur.fetchall():
        if r["alias"] != canonical[r["bsj_id"]]:
            aliases.setdefault(r["bsj_id"], []).append(r["alias"])
    for r in rows:
        r["matched_aliases"] = aliases.get(r["bsj_id"], []) if f.get("q") else []


def attach_evidence_counts(cur, rows):
    """Aggregate only current-page keys; never manufacture zero for a mismatch."""
    if not rows:
        return
    keys = sorted({row["bsj_id"] for row in rows})
    # The validated NOT NULL/CHECK contract allows exactly EVIDENCE. Stating the
    # redundant class predicate enables both keys of the existing covering index.
    cur.execute(
        """SELECT bsj_id,evidence_class,count(*) AS n
FROM catalog.interaction_pair
WHERE bsj_id=ANY(%s::integer[])
    AND evidence_class=ANY(%s::text[])
GROUP BY bsj_id,evidence_class""",
        (keys, list(EVIDENCE)),
    )
    counts = {key: dict.fromkeys(EVIDENCE, 0) for key in keys}
    invalid = set()
    for item in cur.fetchall():
        if item["evidence_class"] not in EVIDENCE:
            invalid.add(item["bsj_id"])
        else:
            counts[item["bsj_id"]][item["evidence_class"]] = item["n"]
    for row in rows:
        values = counts[row["bsj_id"]]
        valid = (
            row["bsj_id"] not in invalid and sum(values.values()) == row["interaction_count"]
        )
        row["evidence_counts"] = values if valid else None
        row["evidence_counts_status"] = (
            "available" if valid else "stored_total_mismatch_or_unknown_class"
        )


@router.get("/results")
def results(
    f: dict = Depends(filters),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    sort_by: str = "circrna_id",
    sort_order: str = "asc",
    include_evidence_counts: bool = False,
):
    where, args = condition(f)
    with get_db() as cur:
        rel = ready(cur)
        cur.execute("SELECT count(*) AS total FROM " + BASE + " WHERE " + where, [MAIN] + args)
        total = cur.fetchone()["total"]
        order = (
            SORTS.get(sort_by, "b.circrna_id")
            + (" DESC" if sort_order.lower() == "desc" else " ASC")
            + " NULLS LAST,b.bsj_id"
        )
        # Keep correlated output aggregates outside pagination, including skipped rows.
        projection = "b.bsj_id" + (
            "," + AXES + " AS cerna_axis_count" if sort_by == "cerna_axis_count" else ""
        )
        page_query = (
            "SELECT "
            + projection
            + " FROM "
            + BASE
            + " WHERE "
            + where
            + " ORDER BY "
            + order
            + " LIMIT %s OFFSET %s"
        )
        cur.execute(
            "SELECT "
            + FIELDS
            + " FROM "
            + BASE
            + " JOIN ("
            + page_query
            + ") page ON page.bsj_id=b.bsj_id ORDER BY "
            + order,
            [MAIN, MAIN] + args + [page_size, (page - 1) * page_size],
        )
        rows = [dict(r) for r in cur.fetchall()]
        decorate(cur, rows, f)
        if include_evidence_counts:
            attach_evidence_counts(cur, rows)
        return dict(
            results=rows,
            total=total,
            page=page,
            page_size=page_size,
            release_id=rel["release_id"],
            network="main/default",
            unit="species-specific BSJ",
            interpretation=interpretation(f),
        )


@router.get("/facets")
def facets(f: dict = Depends(filters)):
    deadline = time.monotonic() + 2
    try:
        with get_db() as cur:

            def budget():
                remaining = int((deadline - time.monotonic()) * 1000)
                if remaining <= 0:
                    raise HTTPException(
                        504,
                        "Facet counts exceeded the 2-second budget; search results remain available",
                    )
                cur.execute("SELECT set_config('statement_timeout',%s,true)", (str(remaining),))

            budget()
            ready(cur)
            out = {}
            for group, items in [
                ("availability", [(k, True) for k in GROUPS["availability"]]),
                ("evidence", [(k, k) for k in EVIDENCE]),
                ("mapping", [("unresolved", "unresolved")]),
            ]:
                base = {k: v for k, v in f.items() if k not in GROUPS[group]}
                counts = {}
                for name, value in items:
                    selected = dict(base)
                    selected[
                        (
                            "evidence_classes"
                            if group == "evidence"
                            else "mapping" if group == "mapping" else name
                        )
                    ] = value
                    where, args = condition(selected)
                    budget()
                    cur.execute(
                        "SELECT count(*) AS n FROM " + BASE + " WHERE " + where, [MAIN] + args
                    )
                    counts[name] = cur.fetchone()["n"]
                out[group] = counts
            budget()
            return dict(
                counts=out, unit="distinct species-specific BSJ", self_group_excluded=True
            )
    except psycopg2.errors.QueryCanceled:
        raise HTTPException(
            504, "Facet counts exceeded the 2-second budget; search results remain available"
        )


@router.get("/suggestions")
def suggestions(
    q: str = Query(..., min_length=2, max_length=100), species: Optional[str] = None
):
    filters(species=species)
    if sum(char.isalnum() for char in q) < 2:
        return dict(results=[])
    pattern = _escape_like(q) + "%"
    sp = " AND species=%s" if species else ""
    args = [pattern] + ([species] if species else [])
    queries = [
        (
            """SELECT DISTINCT gene_symbol AS symbol,species,'Gene' AS kind
FROM catalog.circ_bsj_master
WHERE gene_symbol ILIKE %s ESCAPE '\\'""" + sp,
            args,
        ),
        (
            """SELECT DISTINCT circrna_id AS symbol,species,'circAtlas' AS kind
FROM catalog.circ_bsj_master
WHERE circrna_id ILIKE %s ESCAPE '\\' AND circrna_id ~ '^(hsa|mmu)-'""" + sp,
            args,
        ),
        (
            """SELECT DISTINCT alias AS symbol,species,'circBase' AS kind
FROM catalog.bsj_alias
WHERE alias ILIKE %s ESCAPE '\\' AND alias ~ '^(hsa|mmu)_circ_'""" + sp,
            args,
        ),
    ]
    with get_db() as cur:
        cur.execute("SELECT set_config('statement_timeout','2000',true)")
        ready(cur)
        rows = []
        try:
            for sql, values in queries:
                cur.execute(sql + " ORDER BY symbol,species LIMIT 10", values)
                rows.extend(dict(r) for r in cur.fetchall())
        except psycopg2.errors.QueryCanceled:
            raise HTTPException(504, "Suggestions unavailable within the query budget")
    return dict(
        results=sorted(
            rows,
            key=lambda r: (
                {"Gene": 0, "circAtlas": 1, "circBase": 2}[r["kind"]],
                r["symbol"],
                r["species"],
            ),
        )[:10]
    )


HEADERS=['bsj_id','circrna_id','gene_symbol','circrna_id_alt','species','genome_assembly','chr','bsj_start','bsj_end','strand','isoform_count','interaction_count','chimeric_record_count','cerna_axis_count','mapping_status','matched_aliases','queryable_aliases']


def export_query(f):
    where,args=condition(f)
    # Correlated metadata is bounded to each streamed row, not accumulated globally.
    projection=FIELDS+",ARRAY(SELECT DISTINCT ba.alias FROM catalog.bsj_alias ba WHERE ba.bsj_id=b.bsj_id ORDER BY ba.alias) AS queryable_aliases"+",COALESCE((SELECT jsonb_agg(jsonb_build_object('source_accession',ms.source_accession,'status',ms.status,'reason',ms.reason) ORDER BY ms.source_accession) FROM catalog.mapping_status ms WHERE ms.bsj_id=b.bsj_id),'[]'::jsonb) AS mapping_status,ARRAY(SELECT DISTINCT ba.alias FROM catalog.bsj_alias ba WHERE ba.bsj_id=b.bsj_id AND ba.alias<>b.circrna_id AND %s<>'' AND ba.alias ILIKE %s ESCAPE '\\' ORDER BY ba.alias) AS matched_aliases"
    query='SELECT '+projection+' FROM '+BASE+' WHERE '+where+' ORDER BY b.bsj_id'
    return query, [f.get('q') or '', '%'+_escape_like(f.get('q') or '')+'%']+[MAIN]+args


@router.get('/export')
def export(f:dict=Depends(filters)):
    where,args=condition(f)
    with get_db() as cur:
        ready(cur); metadata=release_metadata(cur)
    query, export_args = export_query(f)
    public_header=header(metadata, 'species-specific BSJ', dict(f, network='default'))
    def stream():
        with get_db_stream(name='critic_search_export') as cur:
            cur.execute(query,export_args)
            yield public_header
            buf=io.StringIO();csv.writer(buf,delimiter='\t',lineterminator='\n').writerow(HEADERS);yield buf.getvalue()
            while True:
                rows=cur.fetchmany(500)
                if not rows:break
                if any(r['cerna_axis_count'] is None for r in rows):raise RuntimeError('Release cache entry missing during export')
                buf=io.StringIO();writer=csv.writer(buf,delimiter='\t',lineterminator='\n')
                for row in rows:writer.writerow([json.dumps(row[k],ensure_ascii=False) if isinstance(row[k],(list,dict)) else row[k] for k in HEADERS])
                yield buf.getvalue()
    return StreamingResponse(stream(),media_type='text/tab-separated-values',headers={'Content-Disposition':'attachment; filename="CRITIC_search.tsv"'})
