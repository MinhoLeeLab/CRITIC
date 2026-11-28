"""Common functions for CRITIC research data."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import csv
import gzip
import json
import os
import platform

ROOT = Path(__file__).resolve().parent
SPECIES = ("Homo sapiens", "Mus musculus")
ROLES = {
    "main_all": "primary",
    "main_bsj": "contact-evidence sensitivity",
    "restricted_all": "supplementary evidence-type sensitivity",
    "restricted_bsj": "supplementary combined restriction",
}


def resolve_path(value, base=None):
    """Expand user paths; relative paths use the explicit base or caller cwd."""
    path = Path(value).expanduser()
    if path.is_absolute():
        return path
    directory = Path.cwd() if base is None else Path(base).expanduser().absolute()
    return directory / path


def config_path(config, key, config_file):
    """Resolve a declared path without modifying configuration content."""
    return resolve_path(config[key], resolve_path(config_file).parent)


def read_graph_manifest(path):
    """Resolve the four graph inputs relative to their manifest location."""
    path = resolve_path(path)
    manifest = readj(path)
    entries = list(manifest["inputs"].values())
    entries += manifest.get("mapping_sources", [])
    if manifest.get("species_map"):
        entries.append(manifest["species_map"])
    for entry in entries:
        entry["path"] = str(resolve_path(entry["path"], path.parent))
    return manifest


def readj(p):
    return json.loads(resolve_path(p).read_text())


def atomic(p, obj):
    p = resolve_path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    t = p.with_name(p.name + f".tmp.{os.getpid()}")
    with open(t, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(t, p)
    fd = os.open(p.parent, os.O_RDONLY)
    os.fsync(fd)
    os.close(fd)


def environment():
    return {
        "python": sys.version,
        "implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "rng": "stdlib random.Random MT19937; getrandbits/randrange, random()",
        "executable": sys.executable,
    }


def rows(p):
    p = resolve_path(p)
    op = gzip.open if str(p).endswith(".gz") else open
    with op(p, "rt", encoding="utf-8", newline="") as f:
        yield from csv.DictReader(f, delimiter="\t")


def read_edges(p):
    out = set()
    for r in rows(p):
        s = r["species"]
        c = int(r["bsj_id"])
        g = r["gene"]
        if s not in SPECIES or c <= 0 or (not g) or (g.strip() != g):
            raise ValueError("Invalid species/identifier")
        e = (s, c, g)
        if e in out:
            raise ValueError("Duplicate input key")
        out.add(e)
    return out


def validate_manifest(p):
    m = read_graph_manifest(p)
    if set(m["inputs"]) != {"D_all", "D_bsj", "R_main", "R_restricted"}:
        raise ValueError("Four contact/candidate inputs are required")
    entries = list(m["inputs"].values())
    for entry in entries:
        if not Path(entry["path"]).is_file():
            raise FileNotFoundError(entry["path"])
    return m


def validate_graph_inputs(manifest):
    from analysis.randomization import build_context

    edges = {key: read_edges(value["path"]) for key, value in manifest["inputs"].items()}
    for key, values in edges.items():
        declared = manifest["inputs"][key].get("rows")
        if declared is not None and (type(declared) is not int or declared != len(values)):
            raise ValueError("Declared graph rows disagree with actual keys: " + key)
    species_by_bsj = {}
    for values in edges.values():
        for species, bsj, gene in values:
            if species_by_bsj.setdefault(bsj, species) != species:
                raise ValueError("A BSJ ID belongs to multiple species")
    if manifest.get("species_map"):
        mapping = {}
        for row in rows(manifest["species_map"]["path"]):
            bsj, species = int(row["bsj_id"]), row["species"]
            if species not in SPECIES or bsj <= 0 or bsj in mapping:
                raise ValueError("Invalid or duplicate species mapping")
            mapping[bsj] = species
        if any(mapping.get(bsj) != sp for bsj, sp in species_by_bsj.items()):
            raise ValueError("Species map does not cover the graph keys")
    if not edges["D_bsj"] <= edges["D_all"] or not edges["R_restricted"] <= edges["R_main"]:
        raise ValueError("Contact or candidate subset violation")
    for contact in ["all", "bsj"]:
        build_context(edges["D_" + contact], edges["R_main"], edges["R_restricted"])
    observed = {
        policy + "_" + contact: len(edges["D_" + contact] & edges["R_" + policy])
        for policy in ["main", "restricted"]
        for contact in ["all", "bsj"]
    }
    if "observed" in manifest and observed != manifest["observed"]:
        raise ValueError("Observed intersections disagree with input keys")
    return observed
