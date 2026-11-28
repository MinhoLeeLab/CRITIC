"""Bounded, read-only custom exports; legacy downloads remain independent."""

import csv, io, json, time, threading
from dataclasses import dataclass, field
from app.responses import header, data_release, SOFTWARE_VERSION
from app.export_schema import INTERACTION_HEADERS, INTERACTION_FROM, INTERACTION_SELECT, EVIDENCE_HEADERS, EVIDENCE_SELECT, RULE_MATCH, MEMBER, interaction_condition, serialize
from typing import Any
import anyio
import psycopg2
from fastapi import APIRouter, Request, HTTPException
from starlette.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool
from app.database import get_db, get_db_stream
from app.identifiers import resolve_bsj, release_metadata
from app.routers import search, axis_filters, source_release

router = APIRouter(prefix="/api/export", tags=["Custom export"])
COMMON = {"species"}
FILTERS = {
    "catalog": set(search.filters.__annotations__) - {"return"},
    "interactions": COMMON | {"circrna_id", "evidence_class", "partner_symbol"},
    "axes": COMMON
    | {
        "network",
        "assay",
        "source",
        "convergence",
        "bsj_supported",
        "mirna_symbol",
        "mrna_symbol",
        "circrna_id",
    },
    "evidence": COMMON | {"network", "contribution", "mirna_symbol", "mrna_symbol", "source"},
}
BOOLS = {
    "has_isoform",
    "has_interaction",
    "has_axes",
    "has_chimeric",
    "convergence",
    "bsj_supported",
}




def parse(table, items):
    if table not in FILTERS:
        raise HTTPException(404, "Unknown export table")
    values = {}
    for key, value in items:
        if key not in FILTERS[table]:
            raise HTTPException(422, "Unsupported filter: " + key)
        if key in values:
            raise HTTPException(422, "Duplicate filter: " + key)
        if "\x00" in value or len(value) > 200:
            raise HTTPException(422, "Invalid filter value: " + key)
        values[key] = value
    values = {k: v for k, v in values.items() if v != ""}
    for key in BOOLS & values.keys():
        if values[key] not in ("true", "false"):
            raise HTTPException(422, "Expected true or false: " + key)
        values[key] = values[key] == "true"
    if values.get("species") not in (None, "Homo sapiens", "Mus musculus"):
        raise HTTPException(422, "Unknown species")
    if table == "catalog":
        return search.filters(**values)
    if table in ("axes", "evidence"):
        values.setdefault("network", "default")
        if values["network"] not in ("default", "restricted"):
            raise HTTPException(422, "Unknown network")
    if table == "interactions":
        if values.get("evidence_class") not in (None, *search.EVIDENCE):
            raise HTTPException(422, "Unknown evidence class")
        if values.get("partner_symbol") is not None and (
            not values["partner_symbol"].strip() or len(values["partner_symbol"]) > 100
        ):
            raise HTTPException(422, "Invalid exact partner symbol")
        if not values.get("circrna_id"):
            raise HTTPException(422, "Choose a circRNA ID to export interaction records.")
    if table == "axes":
        axis_filters.choices(values.get("assay"), axis_filters.CLASSES, "assay")
        axis_filters.choices(values.get("source"), axis_filters.SOURCES, "source")
        if values.get("bsj_supported") and not values.get("convergence"):
            raise HTTPException(422, "BSJ-supported requires protein-coding convergence")
        if values["network"] == "restricted" and "expression_profile" in (
            values.get("assay") or ""
        ).split(","):
            raise HTTPException(422, "Profiling cannot select pairs under restricted")
        if not values.get("circrna_id"):
            raise HTTPException(422, "Choose a circRNA ID to export candidate axes.")
    if table == "evidence":
        values.setdefault("contribution", "all")
        if values["contribution"] not in ("all", "used", "not_used"):
            raise HTTPException(422, "Unknown contribution filter")
        axis_filters.choices(values.get("source"), axis_filters.SOURCES, "source")
        if not values.get("mirna_symbol") or not values.get("mrna_symbol"):
            raise HTTPException(
                422, "Choose an exact miRNA and target to export evidence records."
            )
    return values


class DeadlineExceeded(Exception):
    pass


class BudgetCursor:
    """One monotonic deadline across all preparation and count statements."""

    def __init__(self, cur, deadline):
        self.cur = cur
        self.deadline = deadline

    def execute(self, sql, args=None):
        remaining = int(1000 * (self.deadline - time.monotonic()))
        if remaining <= 0:
            raise DeadlineExceeded()
        self.cur.execute("SELECT set_config('statement_timeout',%s,true)", (str(remaining),))
        self.cur.execute(sql, args)
        if time.monotonic() > self.deadline:
            raise DeadlineExceeded()

    def __getattr__(self, key):
        return getattr(self.cur, key)


@dataclass
class Plan:
    query: str
    args: list
    count_query: str
    count_args: list
    headers: list
    unit: str
    order: str
    release_id: str
    catalog_id: str
    filters: dict
    metadata: dict = field(default_factory=dict)


def prepare(cur,table,values):
    metadata=release_metadata(cur)
    data_release(metadata)
    rid=axis_filters.RESTRICTED if values.get('network')=='restricted' else axis_filters.MAIN
    applied={k:v for k,v in values.items() if v is not None};where=[];args=[]
    if table=='catalog':
        search.ready(cur);query,args=search.export_query(values);condition,cargs=search.condition(values)
        return Plan(query,args,'SELECT count(*) n FROM '+search.BASE+' WHERE '+condition,[axis_filters.MAIN]+cargs,search.HEADERS,'species-specific BSJ','bsj_id',rid,metadata['catalog_data_release'],applied,metadata)
    bsj=None
    if values.get('circrna_id'):
        bsj=resolve_bsj(cur,values['circrna_id'],values.get('species'))['bsj_id'];applied['resolved_bsj_id']=bsj
    if table=='axes':
        filters={k:v for k,v in values.items() if k not in ('network','circrna_id')}
        rel,where,args,contributing,cargs=axis_filters.prepare(cur,restricted=values['network']=='restricted',bsj_id=bsj,identity_resolved=True,**filters)
        query='SELECT '+axis_filters.AXIS_SELECT+contributing+' AS contributing_evidence_classes FROM release_axis a WHERE '+where+' ORDER BY '+axis_filters.ORDER
        return Plan(query,cargs+args,'SELECT count(*) n FROM release_axis a WHERE '+where,args,axis_filters.HEADERS,'unique species-specific BSJ-miRNA-target axis',axis_filters.ORDER,rel['release_id'],metadata['catalog_data_release'],applied,metadata)
    if table=='interactions':
        source_release.active(cur,rid)
        condition,args=interaction_condition(bsj,values.get('species'),values.get('evidence_class'),values.get('partner_symbol'))
        base=INTERACTION_FROM+' WHERE '+condition
        order='b.circrna_id,ip.evidence_class,ip.pair_id'
        # The count needs no display joins. Parent/annotation/isoform uniqueness
        # is verified separately; no DISTINCT or result cap masks duplication.
        return Plan('SELECT '+INTERACTION_SELECT+base+' ORDER BY '+order,args,
            'SELECT count(*) n FROM catalog.interaction_pair ip WHERE '+condition,args,
            INTERACTION_HEADERS,'original interaction record',order,rid,metadata['catalog_data_release'],applied,metadata)
    axis_filters.prepare(cur,release_id=rid,species=values.get('species'))
    args=[rid];where=['d.release_id=%s']
    for column,key in [('f.species_file','species'),('r.mirna_sym','mirna_symbol'),('r.gene_sym','mrna_symbol')]:
        if values.get(key):where.append(column+'=%s');args.append(values[key])
    if values.get('source'):where.append('f.source=ANY(%s::text[])');args.append(axis_filters.choices(values['source'],axis_filters.SOURCES,'source'))
    if values['contribution']!='all':where.append(('NOT ' if values['contribution']=='not_used' else '')+MEMBER)
    base=' FROM public.mirna_mrna_evidence_raw r JOIN public.evidence_source_file f USING(file_id) JOIN LATERAL (SELECT decision.* FROM public.resolved_record_decision decision WHERE decision.evidence_id=r.evidence_id AND decision.release_id=%s OFFSET 0) d ON true JOIN public.source_annotation_rule s ON s.source=f.source AND s.assay_sym=r.assay_sym AND s.support_label_sym=r.support_label_sym WHERE '+' AND '.join(where)
    count_base=' FROM public.mirna_mrna_evidence_raw r JOIN public.evidence_source_file f USING(file_id) JOIN LATERAL (SELECT decision.* FROM public.resolved_record_decision decision WHERE decision.evidence_id=r.evidence_id AND decision.release_id=%s OFFSET 0) d ON true WHERE '+' AND '.join(where)+' AND EXISTS (SELECT 1 FROM public.source_annotation_rule s WHERE '+RULE_MATCH+')'
    return Plan('SELECT '+EVIDENCE_SELECT+base+' ORDER BY r.evidence_id',[rid]+args,
        'SELECT count(*) n'+count_base,[rid]+args,EVIDENCE_HEADERS,'original miRNA–target evidence record','r.evidence_id',rid,metadata['catalog_data_release'],applied,metadata)





def validate_rows(plan, rows):
    if "cerna_axis_count" in plan.headers and any(
        row["cerna_axis_count"] is None for row in rows
    ):
        raise HTTPException(503, "Release cache entry missing during export")





def context(plan):return dict(data_release=data_release(plan.metadata),software_version=SOFTWARE_VERSION,unit=plan.unit,filters={k:v for k,v in plan.filters.items() if k!="resolved_bsj_id"},order=plan.order)


class CancelState:
    def __init__(self):
        self.lock = threading.Lock()
        self.conn = None
        self.stopped = False

    def attach(self, conn):
        with self.lock:
            if self.stopped:
                raise GeneratorExit()
            self.conn = conn

    def detach(self):
        with self.lock:
            self.conn = None

    def cancel(self):
        with self.lock:
            self.stopped = True
            if self.conn is not None:
                self.conn.cancel()


class CustomStream(StreamingResponse):
    """Cancel only this response's active query before closing its generator."""

    def __init__(self, iterator, state, **kwargs):
        self.iterator = iterator
        self.state = state
        super().__init__(iterator, **kwargs)

    async def __call__(self, scope, receive, send):
        try:
            async with anyio.create_task_group() as group:

                async def disconnect():
                    while True:
                        if (await receive())["type"] == "http.disconnect":
                            await run_in_threadpool(self.state.cancel)
                            group.cancel_scope.cancel()
                            return

                group.start_soon(disconnect)
                try:
                    await self.stream_response(send)
                finally:
                    group.cancel_scope.cancel()
        finally:
            with anyio.CancelScope(shield=True):
                await run_in_threadpool(self.state.cancel)
                await run_in_threadpool(self.iterator.close)
        if self.background is not None:
            await self.background()


def stream(plan, state):
    try:
        with get_db_stream(
            name="critic_custom_export", itersize=500, statement_timeout_ms=10000
        ) as cur:
            state.attach(cur.connection)
            try:
                cur.execute(plan.query, plan.args)
                # Execute and fetch the first bounded batch before writing file content.
                rows = cur.fetchmany(500)
                validate_rows(plan, rows)
                yield header(plan.metadata, plan.unit, plan.filters)
                buf = io.StringIO()
                csv.writer(buf, delimiter="\t", lineterminator="\n").writerow(plan.headers)
                yield buf.getvalue()
                while rows:
                    validate_rows(plan, rows)
                    buf = io.StringIO()
                    writer = csv.writer(buf, delimiter="\t", lineterminator="\n")
                    writer.writerows(serialize(row, plan.headers) for row in rows)
                    yield buf.getvalue()
                    rows = cur.fetchmany(500)
            finally:
                state.detach()
    except psycopg2.errors.QueryCanceled:
        if not state.stopped:
            raise
    finally:
        state.detach()


@router.get("/{table}/{operation}")
def custom_export(table: str, operation: str, request: Request):
    if operation not in ("preview", "count", "tsv"):
        raise HTTPException(404, "Unknown export operation")
    values = parse(table, request.query_params.multi_items())
    if operation == "count":
        deadline = time.monotonic() + 2
        try:
            with get_db() as raw:
                cur = BudgetCursor(raw, deadline)
                plan = prepare(cur, table, values)
                cur.execute(plan.count_query, plan.count_args)
                total = cur.fetchone()["n"]
                if time.monotonic() > deadline:
                    raise DeadlineExceeded()
            return dict(status="complete", total=total, **context(plan))
        except (psycopg2.errors.QueryCanceled, DeadlineExceeded):
            return dict(status="timeout", total=None)
    with get_db() as cur:
        plan = prepare(cur, table, values)
        if operation == "preview":
            cur.execute(plan.query + " LIMIT 10", plan.args)
            rows = cur.fetchmany(10)
            validate_rows(plan, rows)
            return dict(
                headers=plan.headers,
                rows=[serialize(row, plan.headers) for row in rows],
                **context(plan),
            )
    state = CancelState()
    return CustomStream(
        stream(plan, state),
        state,
        media_type="text/tab-separated-values",
        headers={
            "Content-Disposition": f'attachment; filename="CRITIC_{table}.tsv"',
        },
    )
