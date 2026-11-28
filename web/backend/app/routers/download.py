from app.identifiers import resolve_bsj, release_metadata
import json
from app.responses import comments
from app.export_schema import INTERACTION_HEADERS, INTERACTION_SELECT, INTERACTION_FROM, interaction_condition, serialize
from app.responses import StrictQueryRoute
import re
from fastapi import APIRouter, HTTPException, Query
from app.responses import StreamingResponse
import io
import csv
from app.database import get_db, get_db_stream


def _safe_filename(name: str) -> str:
    """Strip characters that could break Content-Disposition headers."""
    return re.sub("[^\\w\\-.]", "_", name)


router = APIRouter(route_class=StrictQueryRoute, prefix="/api/download", tags=["Download"])


def _tsv_cell(value):
    if isinstance(value, dict) or (
        isinstance(value, (list, tuple)) and value and isinstance(value[0], dict)
    ):
        return json.dumps(value, sort_keys=True)
    if isinstance(value, (list, tuple)):
        return ",".join(("" if v is None else str(v) for v in value))
    return "" if value is None else value


def stream_tsv(query, params, headers, comment_lines=()):
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter='\t')
    for line in comment_lines:
        buf.write('# %s\n' % line)
    writer.writerow(headers)
    yield buf.getvalue()
    with get_db_stream() as cur:
        cur.execute(query, params)
        while True:
            rows = cur.fetchmany(5000)
            if not rows:
                break
            buf = io.StringIO()
            writer = csv.writer(buf, delimiter='\t')
            for row in rows:
                writer.writerow(serialize(row, headers))
            yield buf.getvalue()


@router.get('/circrna')
def download_circrna(species: str=Query(None, max_length=100), circrna_id: str=Query(None)):
    clauses=[];params=[]
    if species:clauses.append('b.species=%s');params.append(species)
    if circrna_id:
        with get_db() as cur:resolved=resolve_bsj(cur,circrna_id,species)
        clauses.append('b.bsj_id=%s');params.append(resolved['bsj_id'])
    where='WHERE '+' AND '.join(clauses) if clauses else ''
    from app.routers import search
    query, params = search.export_query(search.filters(species=species))
    if circrna_id:
        query=query.replace(' ORDER BY b.bsj_id',' AND b.bsj_id=%s ORDER BY b.bsj_id')
        params.append(resolved['bsj_id'])
    headers = search.HEADERS
    suffix = _safe_filename(species.replace(' ', '_')) if species else ''
    filename = f"CRITIC_BSJ{('_' + suffix if suffix else '')}.tsv"
    with get_db() as cur:metadata=release_metadata(cur)
    return StreamingResponse(stream_tsv(query, params, headers, comments(metadata, 'species-specific BSJ', dict(species=species,circrna_id=circrna_id))), media_type='text/tab-separated-values', headers={'Content-Disposition': f'attachment; filename="{filename}"'})


@router.get('/interactions')
def download_interactions(evidence_class: str=None, partner_type: str=None, species: str=None, circrna_id: str=None, partner_symbol: str=None):
    if species not in (None,'Homo sapiens','Mus musculus'):
        raise HTTPException(422,'Unknown species')
    bsj=None
    if circrna_id:
        with get_db() as cur:bsj=resolve_bsj(cur,circrna_id,species)['bsj_id']
    condition,params=interaction_condition(bsj,species,evidence_class,partner_symbol,partner_type)
    query='SELECT '+INTERACTION_SELECT+INTERACTION_FROM+' WHERE '+condition+' ORDER BY b.circrna_id,ip.evidence_class,ip.pair_id'
    headers=INTERACTION_HEADERS
    with get_db() as cur:metadata=release_metadata(cur)
    return StreamingResponse(stream_tsv(query, params, headers, comments(metadata, 'original interaction record', dict(species=species,circrna_id=circrna_id,evidence_class=evidence_class,partner_type=partner_type,partner_symbol=partner_symbol))), media_type='text/tab-separated-values', headers={'Content-Disposition': 'attachment; filename=CRITIC_interactions.tsv'})


@router.get("/triplets")
def download_triplets(species: str = Query(None), circrna_id: str = Query(None)):
    """Preserve legacy bookmarks with an explicit redirect to the BSJ-axis export."""
    from urllib.parse import urlencode
    from fastapi.responses import RedirectResponse

    filters = {}
    if species:
        if species not in {"Homo sapiens", "Mus musculus"}:
            raise HTTPException(422, "Unknown species")
        filters["species"] = species
    if circrna_id:
        with get_db() as cur:
            row = resolve_bsj(cur, circrna_id, species)
            if not row:
                raise HTTPException(404, "CircRNA not found")
            filters["circrna_id"] = "bsj:" + str(row["bsj_id"])
    url = "/api/v2/download/axes"
    if filters:
        url += "?" + urlencode(filters)
    return RedirectResponse(
        url,
        status_code=307,
        headers={
            "X-CRITIC-Export-Unit": "unique BSJ-miRNA-mRNA axis",
            "Link": "</api/v2/download/axes>; rel=successor-version",
        },
    )
