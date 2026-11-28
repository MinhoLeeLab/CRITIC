"""Species-local lazy degree-preserving switches with fixed proposal budgets and deterministic seeds."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import collections
import hashlib
import json
import random
from analysis.common import SPECIES

ALGORITHM = "bipartite-lazy-fixed-proposals-v1"


def seed_for(base, rep, species, contact, phase):
    key = json.dumps(
        [ALGORITHM, int(base), int(rep), species, contact, phase],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return (key, int.from_bytes(hashlib.sha256(key.encode("utf-8")).digest(), "big"))


def degrees(E):
    return (collections.Counter((c for c, g in E)), collections.Counter((g for c, g in E)))


def fixed_proof(E):
    adj = collections.defaultdict(set)
    for c, g in E:
        adj[c].add(g)
    ordered = sorted(adj.values(), key=len)
    return all((a <= b for a, b in zip(ordered, ordered[1:])))


def switch(E0, Rm, Rr, steps, seed, lazy=0.5):
    if lazy != 0.5 or not isinstance(steps, int) or steps < 0:
        raise ValueError("v1 requires lazy=.5, nonnegative integer steps")
    E = list(sorted(E0))
    S = set(E)
    if len(E) != len(S):
        raise ValueError("Duplicate edges")
    if not Rr <= Rm:
        raise ValueError("Restricted is not subset")
    original = set(S)
    rng = random.Random(seed)
    n = len(E)
    tm = len(S & Rm)
    tr = len(S & Rr)
    lazyholds = invalid = accepted = 0
    fixed = fixed_proof(S)
    qsize = steps / 4 if steps else 0
    qa = [0, 0, 0, 0]
    qn = [0, 0, 0, 0]
    for step in range(steps):
        q = min(3, int(step // qsize)) if qsize else 0
        if rng.random() < lazy:
            lazyholds += 1
            continue
        qn[q] += 1
        if n < 2:
            invalid += 1
            continue
        i = rng.randrange(n)
        j = rng.randrange(n - 1)
        if j >= i:
            j += 1
        a, b = (E[i], E[j])
        c1, g1 = a
        c2, g2 = b
        x = (c1, g2)
        y = (c2, g1)
        if c1 == c2 or g1 == g2 or x in S or (y in S):
            invalid += 1
            continue
        tm += (x in Rm) + (y in Rm) - (a in Rm) - (b in Rm)
        tr += (x in Rr) + (y in Rr) - (a in Rr) - (b in Rr)
        S.remove(a)
        S.remove(b)
        S.add(x)
        S.add(y)
        E[i] = x
        E[j] = y
        accepted += 1
        qa[q] += 1
    if degrees(S) != degrees(original) or len(S) != n:
        raise AssertionError("Degree/simple graph invariant")
    if tm != len(S & Rm) or tr != len(S & Rr) or tr > tm:
        raise AssertionError("Incremental/brute-force mismatch")
    if fixed and accepted:
        raise AssertionError("False fixed proof")
    return (
        S,
        {
            "T_main": tm,
            "T_restricted": tr,
            "attempts": steps,
            "lazy_holds": lazyholds,
            "invalid_holds": invalid,
            "accepted_swaps": accepted,
            "original_edges_retained": len(S & original),
            "original_retention_fraction": len(S & original) / n if n else None,
            "fixed_graph": fixed,
            "fixed_proof": (
                "nested left neighborhoods (absence of induced 2K2)"
                if fixed
                else "witness: non-nested neighborhoods"
            ),
            "edge_count": n,
            "degree_check": True,
            "bruteforce_check": True,
            "acceptance_by_quarter": [qa[k] / qn[k] if qn[k] else None for k in range(4)],
            "acceptance_first_quarter": qa[0] / qn[0] if qn[0] else None,
            "acceptance_last_quarter": qa[3] / qn[3] if qn[3] else None,
            "nonlazy_proposals_by_quarter": qn,
            "accepted_by_quarter": qa,
        },
    )


def build_context(D, Rm, Rr):
    if not Rr <= Rm:
        raise ValueError("Restricted subset violation")
    if any((s not in SPECIES for s, c, g in D | Rm | Rr)):
        raise ValueError("Unknown species")
    bs = {}
    for s, c, g in D | Rm | Rr:
        if c in bs and bs[c] != s:
            raise ValueError("BSJ species collision")
        bs[c] = s
    out = {}
    for s in SPECIES:
        e = {(c, g) for sp, c, g in D if sp == s}
        cs = {c for c, g in e}
        gs = {g for c, g in e}
        fullm = {(c, g) for sp, c, g in Rm if sp == s}
        fullr = {(c, g) for sp, c, g in Rr if sp == s}
        m = {(c, g) for c, g in fullm if c in cs and g in gs}
        r = {(c, g) for c, g in fullr if c in cs and g in gs}
        if e & m != e & fullm or e & r != e & fullr:
            raise AssertionError("Lookup optimization altered observation")
        out[s] = {
            "D": e,
            "main": m,
            "restricted": r,
            "full_main": fullm,
            "full_restricted": fullr,
        }
    return out


def replicate(context, base, rep, contact, phase, ppe, lazy=0.5):
    results = []
    for s in SPECIES:
        x = context[s]
        key, seed = seed_for(base, rep, s, contact, phase)
        S, r = switch(x["D"], x["main"], x["restricted"], ppe * len(x["D"]), seed, lazy)
        if (
            len(S & x["full_main"]) != r["T_main"]
            or len(S & x["full_restricted"]) != r["T_restricted"]
        ):
            raise AssertionError("Full vs lookup R")
        r.update(
            species=s,
            seed_key=key,
            seed=str(seed),
            lookup_R_main=len(x["main"]),
            lookup_R_restricted=len(x["restricted"]),
            full_lookup_check=True,
        )
        results.append(r)
    return {
        "contact_set": contact,
        "replicate_id": rep,
        "species_results": results,
        "totals": {k: sum((r[k] for r in results)) for k in ["T_main", "T_restricted"]},
    }
