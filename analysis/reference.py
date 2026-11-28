"""Paired overlap evaluation and independent reduction of completed statistics."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis.common import *
from analysis.randomization import switch, seed_for, build_context

OLDCTX = {}
OLD = None


def configure(reference_root, contexts):
    global OLD, OLDCTX
    OLD = resolve_path(reference_root)
    OLDCTX = contexts


def paired_replicate(context, base, rep, contact, phase, ppe, lazy=0.5):
    path = (
        OLD
        / "statistics"
        / ("full" if phase == "full-v1" else f"mixing/L{ppe}_seed{base}")
        / "raw"
        / f"{contact}_{rep:06d}.json"
    )
    old = readj(path)
    old_rows = {
        r["species"]: {k: v for k, v in r.items() if k != "graph_sha256"}
        for r in old["payload"]["species_results"]
    }
    results = []
    for s in SPECIES:
        x = OLDCTX[contact][s]
        key, seed = seed_for(base, rep, s, contact, phase)
        S, r = switch(x["D"], x["main"], x["restricted"], ppe * len(x["D"]), seed, lazy)
        r.update(
            species=s,
            seed_key=key,
            seed=str(seed),
            lookup_R_main=len(x["main"]),
            lookup_R_restricted=len(x["restricted"]),
            full_lookup_check=True,
        )
        if r != old_rows[s]:
            different = {
                k: [r.get(k), old_rows[s].get(k)]
                for k in set(r) | set(old_rows[s])
                if r.get(k) != old_rows[s].get(k)
            }
            raise ValueError("Old replicate regression failure: " + json.dumps(different))
        y = context[s]
        assert y["D"] == x["D"]
        r["old_T_main"] = r["T_main"]
        r["old_T_restricted"] = r["T_restricted"]
        r["T_main"] = len(S & y["full_main"])
        r["T_restricted"] = len(S & y["full_restricted"])
        assert r["T_main"] == len(S & y["main"]) and r["T_restricted"] == len(
            S & y["restricted"]
        )
        r["lookup_R_main"] = len(y["main"])
        r["lookup_R_restricted"] = len(y["restricted"])
        r["old_metrics_equal"] = True
        results.append(r)
    return {
        "contact_set": contact,
        "replicate_id": rep,
        "species_results": results,
        "totals": {k: sum((r[k] for r in results)) for k in ["T_main", "T_restricted"]},
        "evaluation_path": "same-seed graph regeneration; old metrics regression; direct new-R intersection",
    }


import csv, gzip, statistics, math, collections, hashlib, json
from db.annotation_completion import save, tsv


def reduce_reference(RUN, output):
    RUN, output = map(resolve_path, (RUN, output))
    folder = RUN / "statistics/full"
    meta = json.loads((folder / "run_manifest.json").read_text())
    science = meta["science"]

    N = science["N"]
    assert N == 1000 and science["proposals_per_edge"] == 50 and (science["lazy"] == 0.5)
    from analysis.summary import scan

    _, _, missing = scan(folder)
    if missing:
        raise ValueError("Cannot reduce an incomplete run")
    seen = {}
    for p in sorted((folder / "raw").glob("*.json")):
        env = json.loads(p.read_text())
        r = env["payload"]
        assert r["run_id"] == meta["run_id"]
        key = (r["contact_set"], r["replicate_id"])
        assert key not in seen
        for row in r["species_results"]:
            seedkey = json.dumps(
                [
                    science["algorithm"],
                    1,
                    r["replicate_id"],
                    row["species"],
                    r["contact_set"],
                    "full-v1",
                ],
                ensure_ascii=False,
                separators=(",", ":"),
            )
            assert row["seed_key"] == seedkey and row["seed"] == str(
                int.from_bytes(hashlib.sha256(seedkey.encode()).digest(), "big")
            )
            assert all(
                (row[k] for k in ["degree_check", "bruteforce_check", "full_lookup_check"])
            )
            assert (
                row["attempts"]
                == 50 * row["edge_count"]
                == row["lazy_holds"] + row["invalid_holds"] + row["accepted_swaps"]
            )
        assert r["totals"] == {
            k: sum((x[k] for x in r["species_results"])) for k in ["T_main", "T_restricted"]
        }
        seen[key] = r
    assert set(seen) == {(c, i) for c in ["all", "bsj"] for i in range(1, 1001)}

    m = validate_manifest(RUN / "statistics/input_manifest.json")
    validate_graph_inputs(m)
    E = {k: read_edges(v["path"]) for k, v in m["inputs"].items()}
    result = {}
    for policy in ["main", "restricted"]:
        for contact in ["all", "bsj"]:
            name = policy + "_" + contact
            obs = len(E["R_" + policy] & E["D_" + contact])
            assert obs == science["observed"][name]
            values = [seen[contact, i]["totals"]["T_" + policy] for i in range(1, 1001)]
            mu = sum(values) / 1000
            sd = math.sqrt(sum(((x - mu) ** 2 for x in values)) / 999)
            k = sum((x >= obs for x in values))
            p = (k + 1) / 1001
            q = k / 1000
            z = 1.959963984540054
            den = 1 + z * z / 1000
            center = (q + z * z / 2000) / den
            half = z * math.sqrt(q * (1 - q) / 1000 + z * z / (4 * 1000**2)) / den
            result[name] = {
                "observed": obs,
                "N": 1000,
                "null_mean": mu,
                "null_sample_sd": sd,
                "fold": obs / mu if mu else None,
                "excess": obs - mu,
                "k": k,
                "exact_P": f"{k + 1}/1001",
                "P": p,
                "rounded_P": f"{p:.3f}",
                "MC_SE_approx": math.sqrt(p * (1 - p) / 1001),
                "exceedance_probability_Wilson95": [
                    max(0, center - half),
                    min(1, center + half),
                ],
                "role": (
                    "default main analysis"
                    if policy == "main" and contact == "all"
                    else "unadjusted sensitivity analysis"
                ),
            }
        summary = json.loads((folder / "summary.json").read_text())
        for name, r in result.items():
            s = summary["results"][name]
            for a, b in [
                ("observed", "observed"),
                ("null_mean", "null_mean"),
                ("null_sample_sd", "null_sd"),
                ("fold", "fold"),
                ("k", "exceedance_count"),
                ("P", "p_empirical_upper"),
            ]:
                assert (r[a] is None and s[b] is None) or (
                    r[a] is not None and s[b] is not None and abs(r[a] - s[b]) < 1e-09
                )
    save(
        output / "independent_statistics.json",
        {
            "passed": True,
            "run_id": meta["run_id"],
            "raw_results": 2000,
            "results": result,
            "uncertainty_note": "Monte Carlo uncertainty is conditional on approximate iid draws and excludes mixing bias; null SD uses ddof=1.",
        },
    )
    return result


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=resolve_path, required=True)
    parser.add_argument("--output", type=resolve_path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    print(json.dumps(reduce_reference(args.run_dir, args.output), indent=2))


if __name__ == "__main__":
    main()
