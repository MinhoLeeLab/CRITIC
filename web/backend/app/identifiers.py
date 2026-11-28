"""Resolve all preserved identities without silently choosing ambiguous aliases."""

from fastapi import HTTPException


def resolve_bsj(cur, identifier, species=None):
    if identifier.startswith("bsj:"):
        try:
            number = int(identifier[4:])
        except ValueError:
            raise HTTPException(422, "Invalid canonical BSJ identifier")
        sql = "SELECT b.* FROM catalog.circ_bsj_master b WHERE b.bsj_id=%s"
        args = [number]
    else:
        sql = """SELECT b.*
FROM catalog.circ_bsj_master b
WHERE EXISTS
        (SELECT 1
         FROM catalog.bsj_alias a
         WHERE a.bsj_id=b.bsj_id
             AND a.alias=%s)"""
        args = [identifier]
    if species:
        sql += " AND b.species=%s"
        args.append(species)
    cur.execute(sql + " ORDER BY b.bsj_id", args)
    rows = cur.fetchall()
    if not rows:
        raise HTTPException(404, "CircRNA identifier not found")
    if len(rows) != 1:
        raise HTTPException(
            409,
            {
                "message": "Ambiguous identifier; specify species or use bsj:<canonical numeric ID>",
                "candidates": [
                    {
                        "bsj_id": r["bsj_id"],
                        "circrna_id": r["circrna_id"],
                        "species": r["species"],
                    }
                    for r in rows
                ],
            },
        )
    return dict(rows[0])


def identity_metadata(cur, bsj_id):
    cur.execute(
        """SELECT alias,alias_kind,species,assembly,source_key,basis
FROM catalog.bsj_alias
WHERE bsj_id=%s
ORDER BY alias,alias_kind""",
        (bsj_id,),
    )
    aliases = [dict(r) for r in cur.fetchall()]
    cur.execute(
        """SELECT source_accession,status,reason,source_snapshot_key
FROM catalog.mapping_status
WHERE bsj_id=%s
ORDER BY source_accession""",
        (bsj_id,),
    )
    status = [dict(r) for r in cur.fetchall()]
    return {
        "queryable_aliases": sorted({r["alias"] for r in aliases}),
        "alias_provenance": aliases,
        "mapping_status": status,
        "coordinate_status": "unresolved" if status else "no_explicit_unresolved_status",
        "coordinate_status_note": "Absence of an unresolved status does not certify independent coordinate validation.",
    }


def release_metadata(cur):
    from app.routers.axis_filters import MAIN, RESTRICTED

    cur.execute("SELECT payload FROM catalog.candidate_metadata WHERE singleton")
    row = cur.fetchone()
    if not row:
        raise HTTPException(503, "Catalog metadata unavailable")
    stored = row["payload"]
    cur.execute(
        "SELECT release_id,release_label FROM public.analysis_release WHERE release_id=ANY(%s)",
        ([MAIN, RESTRICTED],),
    )
    labels = {r["release_id"]: r["release_label"] for r in cur.fetchall()}
    # IDs identify this build; they are not file hashes or historical approval records.
    out = {
        k: stored[k]
        for k in ("software_version", "target_scope", "catalog_id", "statistics_run")
        if k in stored
    }
    out.update(
        catalog_data_release=stored["catalog_id"],
        candidate_revision=f"{labels.get(MAIN, 'default')} ({MAIN})",
        main_restricted_releases={"main": MAIN, "restricted": RESTRICTED},
    )
    return out


def resolve_numeric_bsj(cur, number, species=None):
    sql = """SELECT b.*
FROM catalog.circ_bsj_master b
WHERE (b.bsj_id=%s
       OR EXISTS
           (SELECT 1
            FROM catalog.bsj_alias a
            WHERE a.bsj_id=b.bsj_id
                AND a.alias=%s
                AND a.alias_kind='legacy_numeric'))"""
    args = [number, "legacy-bsj:" + str(number)]
    if species:
        sql += " AND b.species=%s"
        args.append(species)
    cur.execute(sql + " ORDER BY b.bsj_id", args)
    rows = cur.fetchall()
    if not rows:
        raise HTTPException(404, "CircRNA numeric identifier not found")
    if len(rows) > 1:
        raise HTTPException(
            409,
            {
                "message": "Numeric identifier is ambiguous between current and legacy releases; use bsj:<current ID> or legacy-bsj:<old ID> on the identifier endpoint",
                "canonical_ids": [r["bsj_id"] for r in rows],
            },
        )
    return dict(rows[0])


"""Additive search metadata and decimal genomic-start prefix predicates."""
import re

BIGINT_MAX = 2**63 - 1
LOCATION_ERROR = (
    "Invalid location prefix. Use chr2:2147 or chr2:214,767,482. "
    "Coordinate ranges are not supported."
)
COORDINATE_NOTE = (
    "Absence of an unresolved status does not certify independent coordinate validation."
)


def location_prefix(q):
    """Return a chromosome and disjoint inclusive ranges, or None for old queries."""
    if not q:
        return None
    compact = re.sub(r"\s+", "", q)
    if compact[:3].lower() != "chr" or ":" not in compact:
        return None
    chrom, digits = compact.split(":", 1)
    chrom = "chr" + chrom[3:]
    digits = digits.replace(",", "")
    if (
        not re.fullmatch(r"chr[A-Za-z0-9_][A-Za-z0-9_.-]*", chrom)
        or len(chrom) > 50
        or not re.fullmatch(r"[1-9][0-9]{0,18}", digits)
    ):
        raise HTTPException(422, LOCATION_ERROR)
    prefix = int(digits)
    if prefix > BIGINT_MAX:
        raise HTTPException(422, LOCATION_ERROR)
    ranges = []
    power = 1
    while prefix * power <= BIGINT_MAX:
        ranges.append((prefix * power, min((prefix + 1) * power - 1, BIGINT_MAX)))
        power *= 10
    return chrom, ranges


def location_condition(location):
    chrom, ranges = location
    parts = ["b.bsj_start BETWEEN %s AND %s" for _ in ranges]
    return "(b.chr = %s AND (" + " OR ".join(parts) + "))", [chrom] + [
        v for r in ranges for v in r
    ]


def attach_mapping_status(cur, rows):
    """Decorate an already paginated result without joining its counting query."""
    statuses = {r["bsj_id"]: [] for r in rows}
    if rows:
        cur.execute(
            "SELECT bsj_id,source_accession,status,reason,source_snapshot_key "
            "FROM catalog.mapping_status WHERE bsj_id=ANY(%s::integer[]) "
            "ORDER BY bsj_id,source_accession",
            (list(statuses),),
        )
        for raw in cur.fetchall():
            item = dict(raw)
            bid = item.pop("bsj_id")
            statuses[bid].append(item)
    for row in rows:
        values = statuses[row["bsj_id"]]
        row.update(
            mapping_status=values,
            coordinate_status="unresolved" if values else "no_explicit_unresolved_status",
            coordinate_status_note=COORDINATE_NOTE,
        )


def attach_isoform_link(row):
    """Preserve the source FK but withhold a UID from an inconsistent linkage."""
    linked_id = row.pop("_linked_isoform_id")
    linked_bsj = row.pop("_linked_bsj_id")
    uid = row.pop("_linked_isoform_uid")
    interaction_bsj = row.pop("_interaction_bsj_id")
    if row["isoform_id"] is None:
        state = "no_link"
    elif linked_id is None:
        state = "dangling_key"
    elif linked_bsj != interaction_bsj:
        state = "bsj_mismatch"
    elif uid is None:
        state = "uid_missing"
    else:
        state = "linked"
    row["isoform_uid"] = uid if state == "linked" else None
    row["isoform_link_status"] = state
    return row
