"""Diagnostics functions for CRITIC research data."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import argparse
import math
import statistics
from analysis.common import (
    resolve_path,
    ROOT,
    SPECIES,
    readj,
    atomic,
    validate_manifest,
    validate_graph_inputs,
)
from analysis.summary import scan


def ks(a, b):
    return max(
        (
            abs(sum((x <= v for x in a)) / len(a) - sum((x <= v for x in b)) / len(b))
            for v in set(a + b)
        )
    )


def compare(a, b, paired, z, ksfactor):
    ma = statistics.mean(a)
    mb = statistics.mean(b)
    va = statistics.variance(a)
    vb = statistics.variance(b)
    se = (
        statistics.stdev([x - y for x, y in zip(a, b)]) / math.sqrt(len(a))
        if paired
        else math.sqrt(va / len(a) + vb / len(b))
    )
    delta = ma - mb
    distance = ks(a, b)
    limit = ksfactor * math.sqrt(1 / len(a) + 1 / len(b))
    return {
        "mean_candidate": ma,
        "mean_reference": mb,
        "sd_candidate": math.sqrt(va),
        "sd_reference": math.sqrt(vb),
        "mean_difference": delta,
        "MC_SE_difference": se,
        "mean_screen": abs(delta) <= z * se + 1e-12,
        "CDF_distance": distance,
        "CDF_limit": limit,
        "pass": abs(delta) <= z * se + 1e-12 and distance <= limit,
        "paired": paired,
    }


METRICS = [
    "T_main",
    "T_restricted",
    "original_retention_fraction",
    "acceptance_nonlazy",
    "acceptance_first_quarter",
    "acceptance_last_quarter",
]
PLANS = {"mixing-diagnostics-v3": METRICS}
CROSS_LENGTH = {
    "mixing-diagnostics-v3": [
        "T_main",
        "T_restricted",
        "original_retention_fraction",
        "acceptance_last_quarter",
    ]
}


def validate_plan(p):
    """Validate the final predeclared diagnostic grid and screens."""
    version = p.get("version")
    if version not in PLANS:
        raise ValueError("Unknown diagnostic plan version; new version and review required")
    if (
        p["grid"] != [10, 50, 100]
        or p["seeds"] != [101, 202]
        or p["replicates_per_seed"] != 20
        or (p["candidate_proposals_per_edge"] != 50)
        or (p["reference_proposals_per_edge"] != 100)
        or (p["lazy"] != 0.5)
        or (p["paired_mean_z_threshold"] != 3)
        or (p["ks_threshold_factor"] != 1.63)
    ):
        raise ValueError(
            "Predeclared diagnostic settings differ; new version and review required"
        )
    if p["metrics"] != PLANS[version]:
        raise ValueError("Diagnostic metrics changed")
    if (
        version in CROSS_LENGTH
        and p.get("cross_length_comparison_metrics") != CROSS_LENGTH[version]
    ):
        raise ValueError(
            "Cross-length screen membership changed; new version and review required"
        )


def diagnose(folder, planpath, manifest=None):
    folder = resolve_path(folder)
    if (folder / "diagnostic_report.json").exists():
        raise FileExistsError(folder / "diagnostic_report.json")
    plan = readj(planpath)
    validate_plan(plan)
    mp = resolve_path(manifest) if manifest else ROOT / "input_manifest.json"
    if readj(folder / "declared_plan.json") != plan:
        raise ValueError("Predeclared plan mismatch")
    m = validate_manifest(mp)
    series = {}
    runs = {}
    for ppe in plan["grid"]:
        for seed in plan["seeds"]:
            run = folder / f"L{ppe}_seed{seed}"
            meta, seen, missing = scan(run)
            s = meta["science"]
            if missing:
                raise ValueError("Incomplete mixing run " + str(run))
            if (
                s["mode"] != "mixing-diagnostic"
                or s["N"] != plan["replicates_per_seed"]
                or s["base_seed"] != seed
                or (s["proposals_per_edge"] != ppe)
                or (s["lazy"] != plan["lazy"])
                or s["observed"] != validate_graph_inputs(m)
                or s.get("input_paths") != {k: v["path"] for k, v in m["inputs"].items()}
            ):
                raise ValueError("Mixing run identity mismatch")
            runs[run.name] = meta["run_id"]
            for (contact, i), env in seen.items():
                for row in env["payload"]["species_results"]:
                    for metric in plan["metrics"]:
                        value = (
                            row[metric]
                            if metric != "acceptance_nonlazy"
                            else row["accepted_swaps"]
                            / max(1, row["attempts"] - row["lazy_holds"])
                        )
                        series[ppe, seed, contact, row["species"], metric, i] = (
                            0.0 if value is None else value
                        )
    cand = plan["candidate_proposals_per_edge"]
    ref = plan["reference_proposals_per_edge"]
    z = plan["paired_mean_z_threshold"]
    kf = plan["ks_threshold_factor"]
    comparisons = {}
    descriptive = {}
    for c in ["all", "bsj"]:
        for sp in SPECIES:
            for metric in plan["metrics"]:
                arr = lambda ppe, seed: [
                    series[ppe, seed, c, sp, metric, i]
                    for i in range(1, plan["replicates_per_seed"] + 1)
                ]
                label = c + "|" + sp + "|" + metric
                for ppe in plan["grid"]:
                    a = sum([arr(ppe, seed) for seed in plan["seeds"]], [])
                    q = sorted(a)
                    descriptive[label + "|" + str(ppe)] = {
                        "N": len(a),
                        "mean": statistics.mean(a),
                        "sd": statistics.stdev(a),
                        "min": min(a),
                        "max": max(a),
                        "median": statistics.median(a),
                        "q25": q[len(q) // 4],
                        "q75": q[3 * len(q) // 4],
                        "constant": min(a) == max(a),
                        "MC_SE_mean": statistics.stdev(a) / math.sqrt(len(a)),
                    }
                if metric in plan.get("cross_length_comparison_metrics", plan["metrics"]):
                    a = sum([arr(cand, s) for s in plan["seeds"]], [])
                    b = sum([arr(ref, s) for s in plan["seeds"]], [])
                    comparisons[label + f"|{cand}_vs_{ref}"] = compare(a, b, True, z, kf)
                for ppe in [cand, ref]:
                    comparisons[label + f"|seed_blocks_L{ppe}"] = compare(
                        arr(ppe, plan["seeds"][0]), arr(ppe, plan["seeds"][1]), False, z, kf
                    )
    report = {
        "complete": True,
        "screen_passed": all((x["pass"] for x in comparisons.values())),
        "mixing_proven": False,
        "plan_version": plan["version"],
        "cross_length_metrics": plan.get("cross_length_comparison_metrics", plan["metrics"]),
        "cross_length_rule": plan.get("cross_length_rule"),
        "comparisons": comparisons,
        "descriptive": descriptive,
        "run_ids": runs,
        "limitations": "Endpoint moments/CDF/retention/acceptance screens at 40 restarts do not certify global mixing or tail accuracy; no observed biological P used.",
        "dependence_disclosure": plan.get("dependence_disclosure"),
        "cdf_screen_interpretation": plan.get("cdf_screen_interpretation"),
    }
    atomic(folder / "diagnostic_report.json", report)
    return report


def plan_path(cfg, config_file=None):
    source = resolve_path(config_file) if config_file is not None else ROOT / "settings.json"
    return resolve_path(cfg.get("mixing_plan", "diagnostic_plan.json"), source.parent)


def run_grid(folder, plan, workers=1, manifest=None):
    """Execute the predeclared grid. Returns True only when every run completed."""
    from analysis.run import run

    folder = resolve_path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    declaration = folder / "declared_plan.json"
    if declaration.exists() and readj(declaration) != plan:
        raise ValueError("Diagnostic plan changed")
    atomic(declaration, plan)
    for ppe in plan["grid"]:
        for seed in plan["seeds"]:
            cfg = {
                "N": plan["replicates_per_seed"],
                "base_seed": seed,
                "proposals_per_edge": ppe,
                "lazy": plan["lazy"],
            }
            path = folder / f"config_L{ppe}_seed{seed}.json"
            atomic(path, cfg)
            out = folder / f"L{ppe}_seed{seed}"
            result = run(path, "mixing-diagnostic", out, workers, manifest=manifest)
            if not result["complete"]:
                return False
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["run-grid", "assess"])
    ap.add_argument("--folder", type=resolve_path, default=ROOT / "mixing")
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--config", type=resolve_path, default=ROOT / "settings.json")
    ap.add_argument("--plan", type=resolve_path)
    ap.add_argument("--manifest", type=resolve_path, required=True)
    a = ap.parse_args()
    planpath = a.plan if a.plan else plan_path(readj(a.config), a.config)
    p = readj(planpath)
    validate_plan(p)
    if a.action == "run-grid":
        if run_grid(a.folder, p, a.workers, a.manifest):
            print("Grid complete. Run assess explicitly. Full NOT started.")
    elif a.action == "assess":
        print("screens passed:", diagnose(a.folder, planpath, a.manifest)["screen_passed"])


if __name__ == "__main__":
    main()
