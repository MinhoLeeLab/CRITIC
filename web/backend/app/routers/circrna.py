from app.identifiers import (
    location_prefix,
    location_condition,
    attach_mapping_status,
    attach_isoform_link,
)
from app.identifiers import resolve_bsj, identity_metadata, release_metadata
from app.responses import StrictQueryRoute
from fastapi import APIRouter, Query, HTTPException
from fastapi.responses import Response
from typing import Optional
from app.database import get_db
from app.routers import source_release


def _escape_like(value: str) -> str:
    """Escape LIKE special characters so user input is treated as a literal string."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


router = APIRouter(route_class=StrictQueryRoute, prefix="/api/circrna", tags=["CircRNA"])


def require_catalog(cur, requirements):
    for table, columns in requirements.items():
        cur.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_schema='catalog' AND table_name=%s",
            (table,),
        )
        found = {r["column_name"] for r in cur.fetchall()}
        if not set(columns).issubset(found):
            raise HTTPException(
                503,
                "Catalog data are unavailable in this validation dataset; candidate axes remain available",
            )


def _active_policy(cur):
    return source_release.active(cur)["release_id"]


_SORT_COLS = {
    "circrna_id": "b.circrna_id",
    "interaction_count": "b.interaction_count",
    "isoform_count": "b.isoform_count",
}


@router.get("/search")
def search_circrna(
    q: Optional[str] = Query(None, description="gene symbol, circRNA ID, or chromosome"),
    species: Optional[str] = Query(None, description="Homo sapiens or Mus musculus"),
    chr: Optional[str] = Query(None),
    has_isoform: Optional[bool] = Query(None),
    has_interaction: Optional[bool] = Query(None),
    evidence_class: Optional[str] = Query(None),
    sort_by: str = Query("circrna_id"),
    sort_order: str = Query("asc"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    offset = (page - 1) * page_size
    conditions = []
    params = []
    location = location_prefix(q)
    if q:
        if location is not None:
            condition, values = location_condition(location)
            conditions.append(condition)
            params.extend(values)
        elif q.lower().startswith("chr"):
            conditions.append("b.chr = %s")
            params.append(q)
        else:
            conditions.append(
                "\n                (b.gene_symbol ILIKE %s ESCAPE '\\'\n                 OR b.circrna_id ILIKE %s ESCAPE '\\'\n                 OR b.circrna_id_alt ILIKE %s ESCAPE '\\' OR EXISTS (SELECT 1 FROM catalog.bsj_alias ba WHERE ba.bsj_id=b.bsj_id AND ba.alias ILIKE %s ESCAPE '\\'))\n            "
            )
            like = f"%{_escape_like(q)}%"
            params += [like, like, like, like]
    if species:
        conditions.append("b.species = %s")
        params.append(species)
    if chr:
        conditions.append("b.chr = %s")
        params.append(chr)
    if has_isoform is True:
        conditions.append("b.isoform_count > 0")
    elif has_isoform is False:
        conditions.append("b.isoform_count = 0")
    if has_interaction is True:
        conditions.append("b.interaction_count > 0")
    if evidence_class:
        conditions.append(
            "\n            EXISTS (SELECT 1 FROM interaction_pair ip\n                    WHERE ip.bsj_id = b.bsj_id AND ip.evidence_class = %s)\n        "
        )
        params.append(evidence_class)
    where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""
    with get_db() as cur:
        selected_release = _active_policy(cur)
        if not conditions:
            cur.execute("SELECT count(*) AS total FROM circ_bsj_master")
            total = cur.fetchone()["total"]
        else:
            cur.execute(
                f"SELECT COUNT(*) AS total FROM circ_bsj_master b {where_clause}", params
            )
            total = cur.fetchone()["total"]
        order_col = _SORT_COLS.get(sort_by, "b.circrna_id")
        order_dir = "DESC" if sort_order.lower() == "desc" else "ASC"
        cur.execute(
            f"""
            SELECT
                b.bsj_id, b.circrna_id, b.gene_symbol,
                b.chr, b.bsj_start, b.bsj_end, b.strand,
                b.species, b.genome_assembly, b.circrna_type, b.circrna_id_alt,
                b.isoform_count, b.interaction_count,
                CASE WHEN cc.axis_count IS NOT NULL THEN cc.axis_count WHEN NOT EXISTS (SELECT 1 FROM circ_mirna_profile cp WHERE cp.bsj_id=b.bsj_id) THEN 0 END AS cerna_axis_count,
                cc.circ_evidence_total AS cerna_circ_evidence_total
            FROM circ_bsj_master b
            LEFT JOIN release_bsj_cache cc
                   ON cc.bsj_id = b.bsj_id
                  AND cc.release_id = %s
            {where_clause}
            ORDER BY {order_col} {order_dir} NULLS LAST, b.bsj_id
            LIMIT %s OFFSET %s
        """,
            [selected_release] + params + [page_size, offset],
        )
        results = [dict(r) for r in cur.fetchall()]
        if any((r.get("cerna_axis_count") is None for r in results)):
            raise HTTPException(503, "Release cache entry missing")
        attach_mapping_status(cur, results)
        return {
            "release_id": selected_release,
            "catalog_scope": "Full catalog snapshot",
            "total": total,
            "page": page,
            "page_size": page_size,
            "results": results,
        }


@router.get("/{circrna_id}")
def get_circrna_detail(circrna_id: str, species: Optional[str] = Query(None)):
    with get_db() as cur:
        rel = source_release.active(cur)
        row = resolve_bsj(cur, circrna_id, species)
        if not row:
            raise HTTPException(404, "CircRNA not found")
        out = dict(row)
        out.update(identity_metadata(cur, out["bsj_id"]))
        out["candidate_metadata"] = release_metadata(cur)
        out["queried_identifier"] = circrna_id
        cache = source_release.bsj_cache(cur, rel["release_id"], out["bsj_id"])
        out.pop("triplet_count", None)
        out.pop("unique_triplet_pair_count", None)
        out["catalog_scope"] = "Full catalog snapshot"
        out.update(
            release_id=rel["release_id"],
            selection_policy=rel["policy_version"],
            cerna_axis_count=cache["axis_count"],
            cerna_circ_evidence_total=cache["circ_evidence_total"],
            cerna_mirna_count=cache["distinct_mirna_count"],
            cerna_mrna_count=cache["distinct_mrna_count"],
        )
        return out


@router.get("/{circrna_id}/isoforms")
def get_isoforms(circrna_id: str, species: Optional[str] = Query(None)):
    with get_db() as cur:
        require_catalog(cur, {"circ_isoform_master": ["isoform_uid", "isoform_length"]})
        row = resolve_bsj(cur, circrna_id, species)
        if not row:
            raise HTTPException(status_code=404, detail="CircRNA not found")
        bsj_id = row["bsj_id"]
        cur.execute(
            """
            SELECT isoform_id, isoform_uid, exon_chain, isoform_length, isoform_source, detection_tech, expressed_in,
       sequence
FROM circ_isoform_master
WHERE bsj_id = %s
ORDER BY isoform_length DESC NULLS LAST
        """,
            (bsj_id,),
        )
        return [dict(r) for r in cur.fetchall()]


@router.get("/{circrna_id}/fasta")
def download_fasta(circrna_id: str, species: Optional[str] = Query(None)):
    """FASTA file of all isoform sequences for a circRNA"""
    with get_db() as cur:
        require_catalog(cur, {"circ_isoform_master": ["sequence", "is_partial"]})
        row = resolve_bsj(cur, circrna_id, species)
        if not row:
            raise HTTPException(status_code=404, detail="CircRNA not found")
        bsj_id = row["bsj_id"]
        canonical_id = row["circrna_id"]
        metadata = identity_metadata(cur, bsj_id)
        candidate = release_metadata(cur)
        cur.execute(
            """
            SELECT isoform_uid, isoform_length, sequence, is_partial
FROM circ_isoform_master
WHERE bsj_id = %s
    AND sequence IS NOT NULL
ORDER BY isoform_length DESC NULLS LAST
        """,
            (bsj_id,),
        )
        isoforms = cur.fetchall()
    if not isoforms:
        raise HTTPException(status_code=404, detail="No sequences available for this circRNA")
    lines: list[str] = []
    for iso in isoforms:
        uid = iso["isoform_uid"] or "isoform"
        length = iso["isoform_length"] or 0
        seq = iso["sequence"]
        partial_flag = "length_lt_200=true" if iso["is_partial"] else "length_lt_200=false"
        lines.append(
            f'>{canonical_id}|{uid}|{length}bp|{partial_flag}|mapping_status={metadata["coordinate_status"]}'
        )
        for i in range(0, len(seq), 60):
            lines.append(seq[i : i + 60])
    safe_name = canonical_id.replace("/", "_").replace(" ", "_")
    return Response(
        content="\n".join(lines) + "\n",
        media_type="text/plain",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_name}.fasta"',
            "X-CRITIC-Target-Scope": str(candidate.get("target_scope") or "unspecified"),
            "X-CRITIC-Mapping-Status": metadata["coordinate_status"],
        },
    )


@router.get("/{circrna_id}/interactions")
def get_interactions(
    circrna_id: str,
    species: Optional[str] = Query(None),
    partner_type: Optional[str] = Query(None),
    evidence_class: Optional[str] = Query(None),
    partner_symbol: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    partner_symbol_exact: bool = False,
):
    if partner_symbol_exact and (
        not partner_symbol
        or not partner_symbol.strip()
        or "\x00" in partner_symbol
        or len(partner_symbol) > 100
    ):
        raise HTTPException(
            422,
            "Exact partner lookup requires a nonempty symbol of at most 100 characters without NUL.",
        )
    offset = (page - 1) * page_size
    with get_db() as cur:
        require_catalog(
            cur,
            {
                "publication_master": ["journal", "title", "year"],
                "interaction_pair": ["pair_id", "mfe", "isoform_id"],
                "circ_isoform_master": ["isoform_id", "isoform_uid", "bsj_id"],
            },
        )
        row = resolve_bsj(cur, circrna_id, species)
        if not row:
            raise HTTPException(status_code=404, detail="CircRNA not found")
        bsj_id = row["bsj_id"]
        conditions = ["ip.bsj_id = %s"]
        params = [bsj_id]
        if partner_type:
            conditions.append("ip.partner_type = %s")
            params.append(partner_type)
        if evidence_class:
            conditions.append("ip.evidence_class = %s")
            params.append(evidence_class)
        if partner_symbol:
            if partner_symbol_exact:
                conditions.append('ip.partner_symbol COLLATE "C" = %s COLLATE "C"')
                params.append(partner_symbol)
            else:
                conditions.append("ip.partner_symbol ILIKE %s ESCAPE '\\'")
                params.append(f"%{_escape_like(partner_symbol)}%")
        where = "WHERE " + " AND ".join(conditions)
        cur.execute(f"SELECT COUNT(*) AS total FROM interaction_pair ip {where}", params)
        total = cur.fetchone()["total"]
        cur.execute(
            f"""
            SELECT ip.pair_id, ip.isoform_id, ip.bsj_id AS _interaction_bsj_id, iso.isoform_id AS _linked_isoform_id, iso.bsj_id AS _linked_bsj_id, iso.isoform_uid AS _linked_isoform_uid, ip.partner_type, ip.partner_id, ip.partner_symbol,
                   ip.interaction_class, ip.evidence_class, ip.ago_support, ip.mfe,
                   ip.chimeric_read_count, ip.species, ip.cell_line_tissue,
                   ip.mechanism_tag, ip.binding_region_circ,
                   CASE WHEN ca.pair_id IS NOT NULL THEN jsonb_build_object('source_key',ca.source_key,'ordinal0',ca.ordinal0,'source_accession',ca.source_accession,'gene_symbol',ca.gene_symbol,'raw_biotype',ca.raw_biotype,'normalized_biotype',ca.normalized_biotype,'biotype_category',ca.biotype_category,'include_A',ca.include_a,'include_B',ca.include_b,'inclusion_reason',CASE WHEN ca.include_b THEN 'source protein-coding; included in B' WHEN ca.biotype_category='unresolved' THEN 'source biotype unresolved; excluded from A and B' ELSE 'retained source contact; outside B' END) END AS target_annotation,
                   pm.pmid        AS pub_pmid,
                   pm.title       AS pub_title,
                   pm.journal     AS pub_journal,
                   pm.year        AS pub_year
            FROM interaction_pair ip
            LEFT JOIN catalog.circ_isoform_master iso ON iso.isoform_id=ip.isoform_id
            LEFT JOIN catalog.contact_source_annotation ca ON ca.pair_id=ip.pair_id
            LEFT JOIN publication_master pm ON ip.pub_id = pm.pub_id
            {where}
            ORDER BY
                CASE ip.evidence_class
                    WHEN 'chimeric_read_supported' THEN 1
                    WHEN 'ago_clip_supported'      THEN 2
                    WHEN 'predicted_only'          THEN 3
                    ELSE 4
                END,
                ip.mfe ASC NULLS LAST, ip.pair_id
            LIMIT %s OFFSET %s
        """,
            params + [page_size, offset],
        )
        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "results": [attach_isoform_link(dict(r)) for r in cur.fetchall()],
        }


@router.get("/{circrna_id}/triplets")
def get_triplets(
    circrna_id: str,
    mirna_symbol: Optional[str] = Query(None),
    mrna_symbol: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    release_id: Optional[str] = Query(None),
):
    return source_release.triplets(
        circrna_id, mirna_symbol, mrna_symbol, page, page_size, release_id, compat=True
    )


@router.get("/search/autocomplete")
def autocomplete(q: str = Query(..., min_length=2, max_length=100)):
    with get_db() as cur:
        cur.execute(
            """
            SELECT DISTINCT gene_symbol, species
FROM circ_bsj_master
WHERE gene_symbol ILIKE %s ESCAPE '\\'
ORDER BY gene_symbol
LIMIT 10
        """,
            (f"{_escape_like(q)}%",),
        )
        return [dict(r) for r in cur.fetchall()]
