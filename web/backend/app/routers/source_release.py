from app.responses import header, release_context, data_release, resolve_release_selector
from app.export_schema import EVIDENCE_HEADERS, EVIDENCE_SELECT, serialize, normalized_pmid
from app.identifiers import release_metadata
from app.responses import StrictQueryRoute

"Versioned source-annotation API, pinned to one completed immutable release."
import json, csv, io
from fastapi import APIRouter, HTTPException, Query
from app.responses import StreamingResponse
from app.database import get_db, get_db_stream

router = APIRouter(
    route_class=StrictQueryRoute, prefix="/api/v2", tags=["Source-annotation ceRNA"]
)


def active(cur, release_id=None):
    from app.routers.axis_filters import MAIN, RESTRICTED

    rid = resolve_release_selector(release_id) or MAIN
    if rid not in {MAIN, RESTRICTED}:
        raise HTTPException(422, "Unknown candidate network")
    cur.execute(
        """SELECT r.release_id, r.release_label, r.variant
FROM public.analysis_release r
JOIN public.source_release_summary s USING(release_id)
WHERE r.release_id=%s""",
        (rid,),
    )
    row = cur.fetchone()
    expected = "main" if rid == MAIN else "restricted"
    if not row or row["variant"] != expected:
        raise HTTPException(503, "A completed candidate network is not available")
    return dict(row, policy_version=row["variant"])


def bsj_cache(cur, rid, bsj):
    cur.execute("SELECT * FROM release_bsj_cache WHERE release_id=%s AND bsj_id=%s", (rid, bsj))
    c = cur.fetchone()
    if c is None:
        cur.execute("SELECT 1 FROM circ_bsj_master WHERE bsj_id=%s", (bsj,))
        if not cur.fetchone():
            raise HTTPException(404, "CircRNA not found")
        cur.execute("SELECT 1 FROM circ_mirna_profile WHERE bsj_id=%s LIMIT 1", (bsj,))
        if cur.fetchone():
            raise HTTPException(503, "Release cache entry is missing; this is not a zero count")
        return dict(
            axis_count=0,
            circ_evidence_total=0,
            distinct_mirna_count=0,
            distinct_mrna_count=0,
            zero_basis="No circRNA-miRNA profile in the frozen network",
        )
    return dict(c)


def triplets(
    circrna_id,
    mirna_symbol=None,
    mrna_symbol=None,
    page=1,
    page_size=50,
    release_id=None,
    compat=False,
    bsj_id=None,
    **filters
):
    from app.routers.axis_filters import list_axes

    return list_axes(
        circrna_id=circrna_id,
        bsj_id=bsj_id,
        mirna_symbol=mirna_symbol,
        mrna_symbol=mrna_symbol,
        page=page,
        page_size=page_size,
        release_id=release_id,
        compat=compat,
        **filters
    )


@router.get("/circrna/{circrna_id}/triplets")
def get_triplets(
    circrna_id: str,
    mirna_symbol: str = None,
    mrna_symbol: str = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    release_id: str = None,
    restricted: bool = False,
    assay: str = None,
    source: str = None,
    species: str = None,
    convergence: bool = False,
    bsj_supported: bool = False,
    include_contact_support: bool = False,
):
    return triplets(
        circrna_id,
        mirna_symbol,
        mrna_symbol,
        page,
        page_size,
        release_id,
        restricted=restricted,
        assay=assay,
        source=source,
        species=species,
        convergence=convergence,
        bsj_supported=bsj_supported,
        include_contact_support=include_contact_support,
    )


@router.get("/circrna/{circrna_id}/mirnas")
def mirna_options(
    circrna_id: str, species: str = None, release_id: str = None, restricted: bool = False
):
    from app.identifiers import resolve_bsj
    from app.routers.axis_filters import prepare

    with get_db() as cur:
        row = resolve_bsj(cur, circrna_id, species)
        if not row:
            raise HTTPException(404, "CircRNA not found")
        rel, where, args, _, _ = prepare(
            cur,
            release_id=release_id,
            restricted=restricted,
            species=species,
            bsj_id=row["bsj_id"],
            identity_resolved=True,
        )
        cur.execute(
            "SELECT a.mirna_id AS symbol,count(*) AS axis_count FROM release_axis a WHERE "
            + where
            + ' GROUP BY a.mirna_id ORDER BY a.mirna_id COLLATE "C"',
            args,
        )
        rows = [dict(r) for r in cur.fetchall()]
        return dict(
            results=rows,
            total_symbols=len(rows),
            total_axes=sum(r["axis_count"] for r in rows),
            release_id=rel["release_id"],
            species=row["species"],
            circ_bsj_id=row["bsj_id"],
            unit="unique BSJ-miRNA-target axis",
            scope="all axes for this circRNA in the selected network; independent of table filters",
        )


@router.get("/bsj/{bsj_id}/triplets")
def get_bsj_triplets(
    bsj_id: int,
    mirna_symbol: str = None,
    mrna_symbol: str = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    release_id: str = None,
    restricted: bool = False,
    assay: str = None,
    source: str = None,
    species: str = None,
    convergence: bool = False,
    bsj_supported: bool = False,
    include_contact_support: bool = False,
):
    return triplets(
        None,
        mirna_symbol,
        mrna_symbol,
        page,
        page_size,
        release_id,
        bsj_id=bsj_id,
        restricted=restricted,
        assay=assay,
        source=source,
        species=species,
        convergence=convergence,
        bsj_supported=bsj_supported,
        include_contact_support=include_contact_support,
    )


@router.get("/stats/summary")
def summary(release_id: str = None, include_verified: bool = False):
    with get_db() as cur:
        rel = active(cur, release_id)
        rid = rel["release_id"]
        cur.execute("SELECT payload FROM source_release_summary WHERE release_id=%s", (rid,))
        r = cur.fetchone()
        if not r:
            raise HTTPException(503, "Release summary missing")
        p = r["payload"]
        out = {
            "release_id": rid,
            "selection_policy": rel["policy_version"],
            "selection_basis": "source_annotation",
            "schema_version": "source-evidence-v2",
            "axis_total": p["axes"],
            "mirna_mrna_pair_total": p["pairs"],
            "R_total": p["R"],
            "D_intersection": p["D_intersection"],
            "Db_intersection": p["Db_intersection"],
            "mirna_mrna_evidence_row_total": sum(p["status_counts"].values()),
            "selected_evidence_row_total": p["status_counts"]["eligible"],
            "review_evidence_row_total": p["status_counts"]["review"],
            "counts_exact": True,
            "isoform_total": None,
            "interaction_total": None,
            "with_circbase_id": None,
            "top_circrnas": [],
            "top_mirnas": [],
            "evidence_breakdown": [],
            "species_breakdown": [],
            "count_scope": "full source/profile network; catalog metadata availability is reported separately",
        }
        cur.execute("SELECT count(*) n FROM circ_bsj_master")
        out["catalog_metadata_rows"] = cur.fetchone()["n"]
        out["candidate_metadata"] = release_metadata(cur)
        out["bsj_total"] = None
        cur.execute(
            "SELECT sum(selected_group_count) n FROM release_pair_selected WHERE release_id=%s",
            (rid,),
        )
        out["mirna_mrna_group_total"] = cur.fetchone()["n"]
        cur.execute(
            "SELECT species,count(*) n FROM release_bsj_cache WHERE release_id=%s GROUP BY 1",
            (rid,),
        )
        out["species_breakdown"] = [dict(x) for x in cur.fetchall()]
        cur.execute(
            """SELECT count(*) AS bsj_total, COALESCE(sum(isoform_count), 0) AS isoform_total,
       COALESCE(sum(interaction_count), 0) AS interaction_total,
       count(*) FILTER (
                        WHERE circrna_id_alt IS NOT NULL
                            AND circrna_id_alt <> '') AS with_circbase_id
FROM catalog.circ_bsj_master"""
        )
        out.update(dict(cur.fetchone()))
        cur.execute(
            "SELECT species,count(*) AS n FROM catalog.circ_bsj_master GROUP BY species ORDER BY species"
        )
        out["species_breakdown"] = [dict(x) for x in cur.fetchall()]
        cur.execute(
            "SELECT partner_type,evidence_class,count(*) AS n FROM catalog.interaction_pair GROUP BY 1,2 ORDER BY 1,2"
        )
        out["evidence_breakdown"] = [dict(x) for x in cur.fetchall()]
        out["count_scope"] = "Completed candidate network and current catalog"
        if include_verified:
            from app.verified_statistics import load_verified_statistics

            out["verified_statistics"] = load_verified_statistics(
                out.get("candidate_metadata"), rid
            )
        return out


@router.get("/evidence/{evidence_id}")
def evidence(evidence_id: int, release_id: str = None):
    with get_db() as cur:
        rel = active(cur, release_id)
        cur.execute(
            """SELECT r.evidence_id,r.raw_record,r.mirna_raw,r.gene_raw,r.pmid_raw,r.pmid_norm,r.assay_raw,
       r.support_label_raw,r.context_json,f.source,f.file_id AS source_file_id,d.status,d.reason_codes,
       s.classes,s.tokens
FROM mirna_mrna_evidence_raw r
JOIN evidence_source_file f USING(file_id)
JOIN source_annotation_rule s ON s.source=f.source
AND s.assay_sym=r.assay_sym
AND s.support_label_sym=r.support_label_sym
JOIN resolved_record_decision d ON d.evidence_id=r.evidence_id
WHERE r.evidence_id=%s
    AND d.release_id=%s""",
            (evidence_id, rel["release_id"]),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(404, "Evidence not found")
        out = dict(row)
        out.update(release_id=rel["release_id"], selection_basis="source_annotation")
        return out


@router.get("/download/axes")
def download_axes(
    circrna_id: str = None,
    species: str = None,
    bsj_id: int = None,
    release_id: str = None,
    restricted: bool = False,
    assay: str = None,
    source: str = None,
    convergence: bool = False,
    bsj_supported: bool = False,
    mirna_symbol: str = None,
    mrna_symbol: str = None,
):
    from app.routers.axis_filters import export_axes

    return export_axes(
        circrna_id=circrna_id,
        species=species,
        bsj_id=bsj_id,
        release_id=release_id,
        restricted=restricted,
        assay=assay,
        source=source,
        convergence=convergence,
        bsj_supported=bsj_supported,
        mirna_symbol=mirna_symbol,
        mrna_symbol=mrna_symbol,
    )


@router.get("/pair/evidence")
def pair_evidence(
    species: str,
    mirna_id: str,
    mrna_id: str,
    release_id: str = None,
    restricted: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    contribution: bool = None,
):
    from app.routers.axis_filters import MAIN, RESTRICTED

    with get_db() as cur:
        rel = active(cur, release_id or (RESTRICTED if restricted else MAIN))
        query = "FROM mirna_mrna_evidence_raw r JOIN evidence_source_file f USING(file_id)\n  JOIN resolved_record_decision d ON d.evidence_id=r.evidence_id AND d.release_id=%s\n  JOIN source_annotation_rule s ON s.source=f.source AND s.assay_sym=r.assay_sym AND s.support_label_sym=r.support_label_sym\n  WHERE f.species_file=%s AND r.mirna_sym=%s AND r.gene_sym=%s"
        args = [rel["release_id"], species, mirna_id, mrna_id]
        category_totals = None
        member = "EXISTS (SELECT 1 FROM web_eligible_evidence e WHERE e.release_id=d.release_id AND e.evidence_id=r.evidence_id AND e.species=f.species_file AND e.mirna_id=r.mirna_sym AND e.mrna_id=r.gene_sym)"
        if contribution is not None:
            from app.routers.axis_filters import prepare

            prepare(cur, release_id=release_id, restricted=restricted, species=species)
            cur.execute(
                "SELECT count(*) FILTER (WHERE "
                + member
                + ") AS contributing,count(*) FILTER (WHERE NOT "
                + member
                + ") AS not_used "
                + query,
                args,
            )
            category_totals = dict(cur.fetchone())
            query += " AND " + (member if contribution else "NOT " + member)
        cur.execute("SELECT count(*) n " + query, args)
        total = cur.fetchone()["n"]
        cur.execute(
            """SELECT r.evidence_id,r.assay_raw,r.support_label_raw,r.pmid_raw,r.pmid_norm,r.raw_record,f.source,
       f.file_id source_file_id,d.status,d.reason_codes,s.classes """
            + query
            + " ORDER BY r.evidence_id LIMIT %s OFFSET %s",
            args + [page_size, (page - 1) * page_size],
        )
        rows = [dict(x) for x in cur.fetchall()]
        for x in rows:
            x["pmid_norm"] = normalized_pmid(x["pmid_norm"])
            x["contributes_to_release"] = x["status"] == "eligible"
            if contribution is not None:
                x["contributes_to_axis"] = contribution
            x["publication_url"] = (
                "https://pubmed.ncbi.nlm.nih.gov/" + x["pmid_norm"] + "/"
                if (x["pmid_norm"] or "").isdigit()
                else None
            )
        out = dict(
            total=total,
            results=rows,
            page=page,
            page_size=page_size,
            release_id=rel["release_id"],
            unit="preserved source row",
        )
        if category_totals is not None:
            out.update(
                contribution=contribution,
                category_totals=category_totals,
                all_records_total=sum(category_totals.values()),
            )
        return out





@router.get('/download/evidence')
def download_evidence(status: str=None, evidence_class: str=None, evidence_id: int=None, release_id: str=None):
    with get_db() as cur:
        rel = active(cur, release_id)
        rid = rel['release_id']
        metadata, network = release_context(release_metadata(cur), rid)
        data_release(metadata)
    if status and status not in {'eligible', 'excluded', 'review'}:
        raise HTTPException(422, 'Unknown status')
    where = ['d.release_id=%s']
    args = [rid]
    for clause, value in [('d.status=%s', status), ('%s=ANY(s.classes)', evidence_class), ('r.evidence_id=%s', evidence_id)]:
        if value is not None:
            where.append(clause)
            args.append(value)
    query = 'SELECT '+EVIDENCE_SELECT+' FROM resolved_record_decision d JOIN mirna_mrna_evidence_raw r USING(evidence_id) JOIN evidence_source_file f USING(file_id) JOIN source_annotation_rule s ON s.source=f.source AND s.assay_sym=r.assay_sym AND s.support_label_sym=r.support_label_sym WHERE '+' AND '.join(where)+' ORDER BY r.evidence_id'


    def stream():
        yield header(metadata, 'original miRNA–target evidence record', dict(status=status,evidence_class=evidence_class,evidence_id=evidence_id,network=network))
        buf = io.StringIO()
        w = csv.writer(buf, delimiter='\t')
        w.writerow(EVIDENCE_HEADERS)
        yield buf.getvalue()
        with get_db_stream() as cur:
            cur.execute(query, args)
            while True:
                rows = cur.fetchmany(5000)
                if not rows:
                    break
                buf = io.StringIO()
                w = csv.writer(buf, delimiter='\t')
                for row in rows:
                    w.writerow(serialize(row,EVIDENCE_HEADERS))
                yield buf.getvalue()
    return StreamingResponse(stream(), media_type='text/tab-separated-values', headers={'Content-Disposition': 'attachment; filename=CRITIC_evidence_rows.tsv'})
