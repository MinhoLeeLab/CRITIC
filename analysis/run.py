"""Run functions for CRITIC research data."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import argparse
import concurrent.futures
import json
import multiprocessing
import os
import signal
import time
from analysis.common import (
    resolve_path,
    validate_graph_inputs,
    ROOT,
    SPECIES,
    atomic,
    readj,
    read_edges,
    validate_manifest,
)
from analysis.randomization import ALGORITHM, build_context, replicate
from analysis.summary import scan, summarize

CTX = {}
STOP = False


def stop_signal(signum, frame):
    global STOP
    STOP = True


def worker(task):
    contact, i, science = task
    t = time.perf_counter()
    r = replicate(
        CTX[contact],
        science["base_seed"],
        i,
        contact,
        science["phase"],
        science["proposals_per_edge"],
        science["lazy"],
    )
    return (r, time.perf_counter() - t)


def run(config, mode, out, workers=1, stop_after=None, reverse=False, manifest=None):
    global CTX, STOP
    STOP = False
    out = resolve_path(out)
    config = resolve_path(config)
    cfg = readj(config)
    mp = resolve_path(manifest or ROOT / "input_manifest.json")
    m = validate_manifest(mp)
    observed = validate_graph_inputs(m)
    if mode not in ["smoke", "mixing-diagnostic", "full"]:
        raise ValueError("Invalid mode")
    if cfg["lazy"] != 0.5 or cfg["N"] < 1 or cfg["proposals_per_edge"] < 1:
        raise ValueError("Invalid configuration")
    if mode == "smoke" and (cfg["N"] > 5 or cfg["proposals_per_edge"] > 2):
        raise ValueError("Smoke cap: 5 replicates, 2 proposals/edge")
    if mode == "full":
        if cfg["N"] != 1000 or cfg["base_seed"] != 1 or cfg["proposals_per_edge"] != 50:
            raise ValueError("Full settings require N=1000, base_seed=1, proposals_per_edge=50")
    import uuid

    science = {
        "mode": mode,
        "phase": {"smoke": "smoke-v1", "mixing-diagnostic": "mixing-v1", "full": "full-v1"}[
            mode
        ],
        "N": cfg["N"],
        "base_seed": cfg["base_seed"],
        "proposals_per_edge": cfg["proposals_per_edge"],
        "lazy": cfg["lazy"],
        "algorithm": ALGORITHM,
        "species": list(SPECIES),
        "observed": observed,
        "catalog_id": m.get("catalog_id"),
        "releases": m.get("releases", {}),
        "input_paths": {k: v["path"] for k, v in m["inputs"].items()},
    }
    meta = {"run_id": str(uuid.uuid4()), "science": science}
    out.mkdir(parents=True, exist_ok=False)
    atomic(out / "run_manifest.json", meta)
    (out / "raw").mkdir(exist_ok=True)
    _, seen, missing = scan(out)
    if not missing:
        return summarize(out)
    inputs = {k: read_edges(v["path"]) for k, v in m["inputs"].items()}
    CTX = {
        c: build_context(inputs["D_" + c], inputs["R_main"], inputs["R_restricted"])
        for c in ["all", "bsj"]
    }
    del inputs
    if reverse:
        missing.reverse()
    if stop_after is not None:
        missing = missing[:stop_after]
    previous_handlers = {
        s: signal.signal(s, stop_signal) for s in [signal.SIGINT, signal.SIGTERM]
    }
    start = time.time()
    done = 0

    def status(state):
        atomic(
            out / "status.json",
            {
                "pid": os.getpid(),
                "state": state,
                "completed_tasks": len(seen),
                "requested_tasks": 2 * cfg["N"],
                "elapsed_this_invocation": time.time() - start,
                "run_id": meta["run_id"],
                "workers": workers,
                "publication_status": {
                    "computation_complete": state == "complete",
                    "mode_is_full": mode == "full",
                    "mixing_diagnostics_reviewed": None,
                },
                "publication_ready": False,
            },
        )

    status("running")
    try:
        with concurrent.futures.ProcessPoolExecutor(
            max_workers=workers, mp_context=multiprocessing.get_context("fork")
        ) as pool:
            for offset in range(0, len(missing), workers):
                if STOP:
                    break
                batch = missing[offset : offset + workers]
                futures = {pool.submit(worker, (c, i, science)): (c, i) for c, i in batch}
                for fut in concurrent.futures.as_completed(futures):
                    c, i = futures[fut]
                    try:
                        r, seconds = fut.result()
                    except BaseException as e:
                        with open(out / "failures.jsonl", "a") as f:
                            f.write(
                                json.dumps(
                                    {
                                        "contact": c,
                                        "replicate_id": i,
                                        "exception": repr(e),
                                        "at": time.time(),
                                    }
                                )
                                + "\n"
                            )
                        raise
                    r["run_id"] = meta["run_id"]
                    env = {"payload": r, "performance": {"seconds": seconds}}
                    p = out / "raw" / f"{c}_{i:06d}.json"
                    if p.exists():
                        raise RuntimeError("Refusing duplicate completion overwrite")
                    atomic(p, env)
                    seen[c, i] = env
                    done += 1
                    status("running")
                    print(
                        f"{c} replicate {i} complete; tasks {len(seen)}/{2 * cfg['N']}",
                        flush=True,
                    )
        result = summarize(out)
        status("complete" if result["complete"] else "interrupted_or_partial")
        return result
    except BaseException:
        status("failed")
        raise
    finally:
        for s, h in previous_handlers.items():
            signal.signal(s, h)
        CTX = {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "mode", choices=["validate", "smoke", "mixing-diagnostic", "full", "status"]
    )
    ap.add_argument("--config", type=resolve_path, default=ROOT / "settings.json")
    ap.add_argument("--out", type=resolve_path)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--stop-after", type=int)
    ap.add_argument("--reverse-task-order", action="store_true")
    ap.add_argument("--manifest", type=resolve_path, required=True)
    a = ap.parse_args()
    if a.mode == "validate":
        m = validate_manifest(a.manifest)
        actual = validate_graph_inputs(m)
        print(json.dumps(actual))
        return
    if not a.out:
        ap.error("--out required")
    if a.mode == "status":
        meta, seen, missing = scan(a.out)
        print(
            json.dumps(
                {
                    "run_id": meta["run_id"],
                    "completed_tasks": len(seen),
                    "missing": missing,
                    "status": (
                        readj(a.out / "status.json")
                        if (a.out / "status.json").exists()
                        else None
                    ),
                },
                indent=2,
            )
        )
        return
    if a.workers < 1:
        ap.error("workers must be positive")
    run(
        a.config,
        a.mode,
        a.out,
        a.workers,
        a.stop_after,
        a.reverse_task_order,
        manifest=a.manifest,
    )


if __name__ == "__main__":
    main()
