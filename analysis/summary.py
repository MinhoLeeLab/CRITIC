"""Summary functions for CRITIC research data."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import argparse
import csv
import hashlib
import json
import math
import statistics
from analysis.common import resolve_path, atomic, readj, ROLES


def quantile(a, p):
    a = sorted(a)
    x = (len(a) - 1) * p
    i = int(x)
    return a[i] + (a[min(i + 1, len(a) - 1)] - a[i]) * (x - i)


def statistics_of(a, obs, n_requested):
    n = len(a)
    if not n:
        return {
            "observed": obs,
            "N_requested": n_requested,
            "N_completed": 0,
            "complete": False,
        }
    mu = statistics.mean(a)
    b = sum((x >= obs for x in a))
    ph = b / n
    z = 1.959963984540054
    center = (ph + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return {
        "observed": obs,
        "N_requested": n_requested,
        "N_completed": n,
        "complete": n == n_requested,
        "exceedance_count": b,
        "null_mean": mu,
        "null_sd": statistics.stdev(a) if n > 1 else None,
        "null_sd_definition": "sample SD, ddof=1; undefined at N=1",
        "null_median": statistics.median(a),
        "null_q025": quantile(a, 0.025),
        "null_q975": quantile(a, 0.975),
        "excess": obs - mu,
        "fold": obs / mu if mu else None,
        "p_empirical_upper": (b + 1) / (n + 1),
        "minimum_p": 1 / (n + 1),
        "exceedance_probability_wilson95": [max(0, center - half), min(1, center + half)],
        "uncertainty_note": "Wilson interval for exceedance probability conditional on iid approximate draws; excludes mixing bias. Null quantiles are not an effect CI.",
    }


def expected_seed(science, rep, species, contact):
    """Re-derive one replicate seed from the manifest alone.

    Independent reimplementation of the sampler's key format; the sampler is not
    imported, so a match is corroboration rather than a tautology.
    """
    key = json.dumps(
        [
            science["algorithm"],
            int(science["base_seed"]),
            int(rep),
            species,
            contact,
            science["phase"],
        ],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return (key, str(int.from_bytes(hashlib.sha256(key.encode("utf-8")).digest(), "big")))


def _int(value, name, path, low=0, high=None):
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} is not an integer in {path}")
    if value < low or (high is not None and value > high):
        raise ValueError(f"{name} out of range in {path}")
    return value


def scan(run):
    run = resolve_path(run)
    meta = readj(run / "run_manifest.json")
    if set(meta) != {"run_id", "science"}:
        raise ValueError("Unexpected run_manifest fields: " + str(sorted(meta)))
    science = meta["science"]
    n = _int(science["N"], "science.N", run, low=1)
    seen = {}
    ppe = _int(science["proposals_per_edge"], "science.proposals_per_edge", run, low=1)
    for p in sorted((run / "raw").glob("*.json")):
        env = readj(p)
        d = env["payload"]
        contact = d["contact_set"]
        rep = d["replicate_id"]
        key = (contact, rep)
        if key in seen:
            raise ValueError("Duplicate replicate")
        if (
            contact not in ["all", "bsj"]
            or rep not in range(1, n + 1)
            or d["run_id"] != meta["run_id"]
        ):
            raise ValueError("Wrong replicate/run identity")
        if p.name != f"{contact}_{rep:06d}.json":
            raise ValueError("Wrong raw filename")
        sr = d["species_results"]
        if sorted((r["species"] for r in sr)) != sorted(science["species"]):
            raise ValueError("Species rows missing/duplicated")
        for r in sr:
            for name in [
                "T_main",
                "T_restricted",
                "attempts",
                "lazy_holds",
                "invalid_holds",
                "accepted_swaps",
                "edge_count",
                "original_edges_retained",
                "lookup_R_main",
                "lookup_R_restricted",
            ]:
                _int(r[name], name, p)
            if (
                r["T_restricted"] > r["T_main"]
                or r["T_main"] > r["edge_count"]
                or r["T_restricted"] < 0
            ):
                raise ValueError("Overlap invariant")
            if r["attempts"] != r["lazy_holds"] + r["invalid_holds"] + r["accepted_swaps"]:
                raise ValueError("Step accounting")
            if r["attempts"] != ppe * r["edge_count"]:
                raise ValueError(
                    f"Proposal budget mismatch in {p}: attempts={r['attempts']}, proposals_per_edge*edge_count={ppe * r['edge_count']}"
                )
            if r["original_edges_retained"] > r["edge_count"]:
                raise ValueError("Retention exceeds edge count")
            frac = r["original_retention_fraction"]
            if r["edge_count"]:
                if (
                    frac is None
                    or abs(frac - r["original_edges_retained"] / r["edge_count"]) > 1e-12
                ):
                    raise ValueError("Retention fraction inconsistent in " + str(p))
            elif frac is not None:
                raise ValueError("Retention fraction should be null on an empty graph")
            if r["T_main"] > r["lookup_R_main"] or r["T_restricted"] > r["lookup_R_restricted"]:
                raise ValueError("Overlap exceeds available R in " + str(p))
            ekey, eseed = expected_seed(science, rep, r["species"], contact)
            if r["seed_key"] != ekey or str(r["seed"]) != eseed:
                raise ValueError(
                    f"Seed mismatch in {p} ({r['species']}): raw seed_key/seed do not follow from base_seed/replicate/species/contact/phase in the manifest"
                )
            if not all(
                (r[k] for k in ["degree_check", "bruteforce_check", "full_lookup_check"])
            ):
                raise ValueError("Graph check failed")
        if d["totals"] != {k: sum((r[k] for r in sr)) for k in ["T_main", "T_restricted"]}:
            raise ValueError("Species total mismatch")
        seen[key] = env
    missing = [(c, i) for c in ["all", "bsj"] for i in range(1, n + 1) if (c, i) not in seen]
    return (meta, seen, missing)


def publication_status(run, science, missing):
    """Report completion separately from mixing and tail-accuracy interpretation."""
    machine = {
        "computation_complete": not missing,
        "mode_is_full": science["mode"] == "full",
        "replicate_structure_checked": True,
    }
    return {
        **machine,
        "mixing_diagnostics_reviewed": None,
        "note": "Machine-checkable components only. A true value means the replicate identities and scientific invariants were checked; it is not evidence that the chain mixed or that the tail P is accurate.",
    }


def summarize(run):
    run = resolve_path(run)
    if (
        (run / "summary.json").exists()
        or (run / "raw_species.tsv").exists()
        or (run / "null_distributions.svg").exists()
    ):
        raise FileExistsError("Summary output already exists; use a new output directory")
    meta, seen, missing = scan(run)
    s = meta["science"]
    out = {}
    rows = []
    for key, env in sorted(seen.items()):
        d = env["payload"]
        for r in d["species_results"]:
            rows.append(
                {
                    "run_id": meta["run_id"],
                    "contact_set": key[0],
                    "replicate_id": key[1],
                    **r,
                    "aggregate_T_main": d["totals"]["T_main"],
                    "aggregate_T_restricted": d["totals"]["T_restricted"],
                }
            )
    if rows:
        with open(run / "raw_species.tsv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter="\t")
            w.writeheader()
            w.writerows(rows)
    for pol in ["main", "restricted"]:
        for c in ["all", "bsj"]:
            a = [
                seen[c, i]["payload"]["totals"]["T_" + pol]
                for i in range(1, s["N"] + 1)
                if (c, i) in seen
            ]
            aid = pol + "_" + c
            out[aid] = statistics_of(a, s["observed"][aid], s["N"])
            out[aid]["role"] = ROLES[aid]
    status = publication_status(run, s, missing)
    result = {
        "run_id": meta["run_id"],
        "mode": s["mode"],
        "publication_ready": False,
        "publication_status": status,
        "complete": not missing,
        "missing": missing,
        "results": out,
        "science": s,
        "species_tsv_warning": "Aggregate totals repeat on each species row for convenience; do not sum them across rows. Statistics use one totals object per contact/replicate.",
        "failed_attempts_log_exists": (run / "failures.jsonl").exists(),
    }
    atomic(run / "summary.json", result)
    panels = []
    for idx, aid in enumerate(out):
        pol, c = aid.rsplit("_", 1)
        vals = [
            v["payload"]["totals"]["T_" + pol] for (ct, i), v in sorted(seen.items()) if ct == c
        ]
        if not vals:
            continue
        obs = s["observed"][aid]
        lo = min(vals + [obs])
        hi = max(vals + [obs])
        span = max(hi - lo, 1)
        y = 50 + idx * 110
        panels.append(f'<text x="20" y="{y}">{aid}; observed={obs}; N={len(vals)}</text>')
        for i, v in enumerate(vals):
            panels.append(
                f'<circle cx="{40 + 700 * (v - lo) / span:.3f}" cy="{y + 25 + i % 4 * 5}" r="3" fill="#276fa0"/>'
            )
        x = 40 + 700 * (obs - lo) / span
        panels.append(
            f'<path d="M {x} {y + 10} v 55" stroke="#c32"/><text x="40" y="{y + 80}">{lo} — {hi}</text>'
        )
    (run / "null_distributions.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="510"><rect width="100%" height="100%" fill="white"/><g font-family="sans-serif" font-size="14"><text x="20" y="20">'
        + s["mode"]
        + "; publication_ready="
        + str(result["publication_ready"])
        + "</text>"
        + "".join(panels)
        + "</g></svg>"
    )
    return result


def export_web_statistics(run, output):
    """Export computed overlap panels without inventing unavailable coverage metrics."""
    from datetime import datetime, timezone

    run, output = resolve_path(run), resolve_path(output)
    if output.exists():
        raise FileExistsError(output)
    metadata, raw, missing = scan(run)
    science = metadata["science"]
    if missing or science["mode"] != "full" or science["N"] != 1000:
        raise ValueError("Web statistics require a complete 1,000-replicate full analysis")
    if not science.get("catalog_id") or set(science.get("releases", {})) != {
        "main",
        "restricted",
    }:
        raise ValueError("Catalog and network identities must come from the graph manifest")
    identity = dict(
        catalog=science["catalog_id"], run=metadata["run_id"], **science["releases"]
    )
    ensembles = {
        scope: [
            dict(
                replicate_id=i,
                main=raw[scope, i]["payload"]["totals"]["T_main"],
                restricted=raw[scope, i]["payload"]["totals"]["T_restricted"],
            )
            for i in range(1, 1001)
        ]
        for scope in ["all", "bsj"]
    }
    results = {}
    for policy in ["main", "restricted"]:
        for scope in ["all", "bsj"]:
            name = policy + "_" + scope
            result = statistics_of(
                [r[policy] for r in ensembles[scope]], science["observed"][name], 1000
            )
            results[name] = {
                k: result[k]
                for k in [
                    "observed",
                    "null_mean",
                    "null_sd",
                    "fold",
                    "p_empirical_upper",
                    "exceedance_count",
                    "N_completed",
                ]
            }
    atomic(
        output,
        dict(
            schema_version="verified-statistics-v1",
            status="available",
            generated_at=datetime.now(timezone.utc).isoformat(),
            identity=identity,
            metrics={},
            display=dict(
                version="display-v1",
                run=metadata["run_id"],
                metrics={},
                analyses=results,
                ensembles=ensembles,
                unavailable={"coverage": "Not supplied by the overlap analysis"},
            ),
        ),
    )
    return output


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run", type=resolve_path)
    ap.add_argument("--web-output", type=resolve_path)
    a = ap.parse_args()
    if a.web_output:
        print(export_web_statistics(a.run, a.web_output))
        return
    result = summarize(a.run)
    print("complete:", result["complete"], "missing:", len(result["missing"]))


if __name__ == "__main__":
    main()
