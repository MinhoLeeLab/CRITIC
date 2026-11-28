"""Validate optional statistics against the configured catalog and networks."""

import json
from datetime import datetime

SCHEMA_VERSION = "verified-statistics-v1"
BSJ = "species-specific canonical BSJ entries"
CMP = "accession-isoform comparisons"
REC = "retained source contact records"
PAIR = "species-specific BSJ-target pairs"
# source ID, selector, unit, denominator metric, scope key
METRICS = {
    "coverage.catalog_bsjs": ("nodes", "catalog_total", BSJ, None, "catalog"),
    "coverage.with_isoforms": (
        "coverage",
        "category=With isoforms:BSJ_entries",
        BSJ,
        "coverage.catalog_bsjs",
        "catalog",
    ),
    "coverage.with_interactions": (
        "coverage",
        "category=With interactions:BSJ_entries",
        BSJ,
        "coverage.catalog_bsjs",
        "catalog",
    ),
    "coverage.with_default_axes": (
        "coverage",
        "category=With candidate axes:BSJ_entries",
        BSJ,
        "coverage.catalog_bsjs",
        "main",
    ),
    "coverage.with_chimeric_contacts": (
        "contact",
        "scope=all_contact,species=all_species:junctions",
        BSJ,
        "coverage.catalog_bsjs",
        "catalog",
    ),
    "sequence.candidate_comparisons": ("sequence", "candidate_isoforms", CMP, None, "human"),
    "sequence.missing_reference": (
        "sequence",
        "missing_reference",
        CMP,
        "sequence.candidate_comparisons",
        "human",
    ),
    "sequence.structural_mismatch": (
        "sequence",
        "structural_mismatch",
        CMP,
        "sequence.candidate_comparisons",
        "human",
    ),
    "sequence.comparable": ("sequence", "comparable", CMP, None, "human"),
    "sequence.exact_matches": (
        "sequence",
        "exact_matches",
        CMP,
        "sequence.comparable",
        "human",
    ),
    "sequence.length_matches": (
        "sequence",
        "length_matches",
        CMP,
        "sequence.comparable",
        "human",
    ),
    "sequence.same_length_mismatches": (
        "sequence",
        "same_length_mismatches",
        CMP,
        "sequence.comparable",
        "human",
    ),
    "sequence.different_length_mismatches": (
        "sequence",
        "different_length_mismatches",
        CMP,
        "sequence.comparable",
        "human",
    ),
    "contact.annotation_records": (
        "contact",
        "scope=all_contact,species=all_species:source_rows",
        REC,
        None,
        "catalog",
    ),
    "contact.bsj_supported_records": (
        "contact",
        "scope=all_contact,species=all_species:bsj_supported_rows",
        REC,
        "contact.annotation_records",
        "catalog",
    ),
    "contact.non_bsj_records": (
        "contact",
        "scope=all_contact,species=all_species:other_rows",
        REC,
        "contact.annotation_records",
        "catalog",
    ),
    "contact.bsjs": (
        "contact",
        "scope=all_contact,species=all_species:junctions",
        BSJ,
        None,
        "catalog",
    ),
    "contact.bsj_supported_bsjs": (
        "contact",
        "scope=all_contact,species=all_species:supported_junctions",
        BSJ,
        "contact.bsjs",
        "catalog",
    ),
    "contact.protein_coding_records": (
        "contact",
        "scope=protein_coding,species=all_species:source_rows",
        REC,
        "contact.annotation_records",
        "catalog",
    ),
    "contact.protein_coding_pairs": ("nodes", "input_keys.D_all.rows", PAIR, None, "catalog"),
    "contact.protein_coding_bsj_pairs": (
        "nodes",
        "input_keys.D_bsj.rows",
        PAIR,
        None,
        "catalog",
    ),
}
SCOPES = {
    "catalog": "catalog; human and mouse",
    "main": "main/default; human and mouse",
    "human": "human exon-matched subset; reported orientation; no rotation rescue",
}


class VerificationError(ValueError):
    """Expose only a stable check ID, never source paths or raw exceptions."""


def require(condition, check):
    if not condition:
        raise VerificationError(check)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate_json_key")
        result[key] = value
    return result


def decode_json(data):
    return json.loads(
        data,
        object_pairs_hook=unique_object,
        parse_constant=lambda _: (_ for _ in ()).throw(VerificationError("invalid_number")),
    )


def release_identity(metadata):
    return dict(
        catalog=metadata["catalog_id"],
        main=metadata["main_restricted_releases"]["main"],
        restricted=metadata["main_restricted_releases"]["restricted"],
        run=metadata["statistics_run"],
    )


def validate_identity(identity):
    require(set(identity) == {"catalog", "main", "restricted", "run"}, "identity_fields")
    require(
        all(isinstance(v, str) and bool(v.strip()) for v in identity.values()),
        "identity_values",
    )
    require(identity["main"] != identity["restricted"], "distinct_selections")


def validate_payload(payload, metadata=None, requested_release=None):
    require(
        set(payload) - {"display"}
        == {"schema_version", "status", "generated_at", "identity", "metrics"},
        "payload_fields",
    )
    require(
        payload["schema_version"] == SCHEMA_VERSION and payload["status"] == "available",
        "schema_version",
    )
    require(
        datetime.fromisoformat(payload["generated_at"]).utcoffset() is not None,
        "timestamp_timezone",
    )
    validate_identity(payload["identity"])
    require(
        isinstance(payload["metrics"], dict) and set(payload["metrics"]) <= set(METRICS),
        "metric_keys",
    )
    require(bool(payload["metrics"]) or "display" in payload, "empty_statistics")
    for key, (source, selector, unit, denominator_key, scope) in METRICS.items():
        if key not in payload["metrics"]:
            continue
        metric = payload["metrics"][key]
        require(
            set(metric)
            == {
                "value",
                "unit",
                "denominator",
                "denominator_unit",
                "scope",
                "scope_release_id",
                "source_id",
                "source_selector",
            },
            "metric_fields",
        )
        require(type(metric["value"]) is int and metric["value"] >= 0, "metric_integer")
        require(
            (metric["source_id"], metric["source_selector"], metric["unit"], metric["scope"])
            == (source, selector, unit, SCOPES[scope]),
            "metric_semantics",
        )
        scope_release = payload["identity"]["main" if scope == "main" else "catalog"]
        require(metric["scope_release_id"] == scope_release, "metric_release")
        if denominator_key is None:
            require(
                metric["denominator"] is None and metric["denominator_unit"] is None,
                "no_denominator",
            )
        else:
            denominator = payload["metrics"][denominator_key]["value"]
            require(
                type(metric["denominator"]) is int
                and metric["denominator"] == denominator
                and denominator > 0
                and metric["value"] <= denominator,
                "metric_denominator",
            )
            require(
                metric["denominator_unit"] == METRICS[denominator_key][2], "denominator_unit"
            )
    if "display" in payload:
        validate_display(payload["display"], payload["identity"])
    if metadata is not None:
        require(payload["identity"] == release_identity(metadata), "current_release_identity")
        require(
            requested_release
            in (payload["identity"]["main"], payload["identity"]["restricted"]),
            "requested_release",
        )
    return payload


def validate_display(display, identity):
    import math
    import statistics

    analyses = {"main_all", "main_bsj", "restricted_all", "restricted_bsj"}
    require(
        set(display) == {"version", "run", "metrics", "analyses", "ensembles", "unavailable"},
        "display_fields",
    )
    require(
        display["version"] == "display-v1" and display["run"] == identity["run"], "display_run"
    )
    for metric in display["metrics"].values():
        require(
            set(metric)
            == {
                "value",
                "unit",
                "denominator",
                "species_scope",
                "source_id",
                "source_selector",
            },
            "display_metric_fields",
        )
        require(type(metric["value"]) is int and metric["value"] >= 0, "display_count")
        require(
            all(
                isinstance(metric[k], str) and metric[k]
                for k in ("unit", "species_scope", "source_id", "source_selector")
            ),
            "display_labels",
        )
        denominator = metric["denominator"]
        require(
            denominator is None
            or (
                type(denominator) is int and denominator > 0 and metric["value"] <= denominator
            ),
            "display_denominator",
        )
    require(set(display["analyses"]) == analyses, "display_analyses")
    require(set(display["ensembles"]) == {"all", "bsj"}, "display_ensembles")
    for scope, rows in display["ensembles"].items():
        require(len(rows) == 1000, "display_replicates")
        require(
            [r["replicate_id"] for r in rows] == list(range(1, 1001)), "display_replicate_ids"
        )
        for row in rows:
            require(
                set(row) == {"replicate_id", "main", "restricted"}, "display_replicate_fields"
            )
            require(
                all(type(row[k]) is int and row[k] >= 0 for k in ("main", "restricted")),
                "display_overlap",
            )
        for variant in ("main", "restricted"):
            result = display["analyses"][variant + "_" + scope]
            require(
                set(result)
                == {
                    "observed",
                    "null_mean",
                    "null_sd",
                    "fold",
                    "p_empirical_upper",
                    "exceedance_count",
                    "N_completed",
                },
                "display_analysis_fields",
            )
            require(
                all(
                    (k == "fold" and v is None)
                    or (type(v) in (int, float) and math.isfinite(v) and v >= 0)
                    for k, v in result.items()
                ),
                "display_analysis_numbers",
            )
            require(
                type(result["observed"]) is int and result["N_completed"] == len(rows),
                "display_analysis_N",
            )
            values = [r[variant] for r in rows]
            k = sum(v >= result["observed"] for v in values)
            mean = statistics.mean(values)
            require(result["exceedance_count"] == k, "display_exceedance")
            require(
                math.isclose(
                    result["p_empirical_upper"], (k + 1) / (len(values) + 1), abs_tol=1e-10
                ),
                "display_P",
            )
            require(math.isclose(result["null_mean"], mean, abs_tol=1e-8), "display_mean")
            require(
                math.isclose(result["null_sd"], statistics.stdev(values), abs_tol=1e-8),
                "display_SD",
            )
            require(
                (mean == 0 and result["fold"] is None)
                or (
                    mean > 0
                    and result["fold"] is not None
                    and math.isclose(result["fold"], result["observed"] / mean, abs_tol=1e-8)
                ),
                "display_fold",
            )
    require(
        isinstance(display["unavailable"], dict)
        and all(
            isinstance(k, str) and isinstance(v, str) for k, v in display["unavailable"].items()
        ),
        "display_unavailable",
    )


def load_verified_statistics(metadata, requested_release):
    """Optional results must belong to the configured catalog and both networks."""
    import os
    from pathlib import Path
    from fastapi import HTTPException

    try:
        configured = os.environ.get("CRITIC_STATISTICS_FILE")
        if not configured:
            raise ValueError("No statistics file configured")
        path = Path(configured).expanduser()
        if not path.is_absolute():
            path = Path(__file__).resolve().parents[2] / path
        with path.open("rb") as stream:
            data = stream.read(1024 * 1024 + 1)
        require(len(data) <= 1024 * 1024, "size_limit")
        return validate_payload(decode_json(data), metadata, requested_release)
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        OverflowError,
        RecursionError,
    ):
        raise HTTPException(503, "Verified statistics unavailable") from None
