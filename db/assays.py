"""Assay spelling normalization and source-label eligibility; mature miRNA identifiers are not case-folded."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import re
import unicodedata

MAPPING_VERSION = "assay_map_v1"
# token -> (standard name, readout class, mapping status, returned note).
# This vocabulary applies only to assay names, never miRNA or gene identifiers.
ASSAY_MAPPING = {
    "luciferase reporter assay": (
        "Luciferase reporter assay",
        "reporter_target_sequence",
        "exact",
        "TarBase 'Luciferase Reporter Assay' and miRTarBase 'Luciferase reporter assay' differ only in case",
    ),
    "reporter gene assay": ("Reporter gene assay", "reporter_target_sequence", "exact", ""),
    "dual-luciferase reporter assay": (
        "Luciferase reporter assay",
        "reporter_target_sequence",
        "alias_confirmed",
        "dual-luciferase is the two-reporter format of the same assay",
    ),
    "luciferase assay": (
        "Luciferase reporter assay",
        "reporter_target_sequence",
        "alias_confirmed",
        "",
    ),
    "reporter assay": (
        "Reporter gene assay",
        "reporter_target_sequence",
        "alias_confirmed",
        "",
    ),
    "gfp reporter assay": (
        "Reporter gene assay",
        "reporter_target_sequence",
        "alias_confirmed",
        "",
    ),
    "gluc reporter assay": (
        "Reporter gene assay",
        "reporter_target_sequence",
        "alias_confirmed",
        "Gaussia luciferase",
    ),
    "gus reporter assay": (
        "Reporter gene assay",
        "reporter_target_sequence",
        "alias_confirmed",
        "",
    ),
    "lacz reporter assay": (
        "Reporter gene assay",
        "reporter_target_sequence",
        "alias_confirmed",
        "",
    ),
    "b-globin reporter assay": (
        "Reporter gene assay",
        "reporter_target_sequence",
        "alias_confirmed",
        "",
    ),
    "western blot": (
        "Western blot",
        "target_molecule_readout",
        "exact",
        "TarBase 'Western Blot' / miRTarBase 'Western blot'",
    ),
    "western blotting": ("Western blot", "target_molecule_readout", "alias_confirmed", ""),
    "immunoblot": ("Western blot", "target_molecule_readout", "alias_confirmed", ""),
    "immunoblotting": ("Western blot", "target_molecule_readout", "alias_confirmed", ""),
    "western blo": (
        "Western blot",
        "target_molecule_readout",
        "alias_confirmed",
        "truncation in source",
    ),
    "western blog": (
        "Western blot",
        "target_molecule_readout",
        "alias_confirmed",
        "typo in source",
    ),
    "weastern blot": (
        "Western blot",
        "target_molecule_readout",
        "alias_confirmed",
        "typo in source",
    ),
    "westren blot": (
        "Western blot",
        "target_molecule_readout",
        "alias_confirmed",
        "typo in source",
    ),
    "wetsern blot": (
        "Western blot",
        "target_molecule_readout",
        "alias_confirmed",
        "typo in source",
    ),
    "northern blot": (
        "Northern blot",
        "target_molecule_readout",
        "exact",
        "TarBase 'Northern Blot'",
    ),
    "northern blotting": ("Northern blot", "target_molecule_readout", "alias_confirmed", ""),
    "qrt-pcr": (
        "qRT-PCR",
        "target_molecule_readout",
        "exact",
        "absent from TarBase; miRTarBase only",
    ),
    "qrt_pcr": ("qRT-PCR", "target_molecule_readout", "alias_confirmed", ""),
    "qrtpcr": ("qRT-PCR", "target_molecule_readout", "alias_confirmed", ""),
    "real time qrt-pcr": ("qRT-PCR", "target_molecule_readout", "alias_confirmed", ""),
    "qpcr": ("qPCR", "target_molecule_readout", "exact", ""),
    "quantitative pcr": ("qPCR", "target_molecule_readout", "alias_confirmed", ""),
    "microarrays": ("Microarrays", "expression_profile", "exact", "TarBase plural"),
    "microarray": (
        "Microarrays",
        "expression_profile",
        "alias_confirmed",
        "miRTarBase singular",
    ),
    "micorarray": ("Microarrays", "expression_profile", "alias_confirmed", "typo in source"),
    "rna-seq": ("RNA-Seq", "expression_profile", "exact", ""),
    "srna-seq": (
        "sRNA-Seq",
        "expression_profile",
        "exact",
        "DISTINCT from RNA-Seq. never matched by substring",
    ),
    "rpf-seq": ("RPF-Seq", "expression_profile", "exact", "ribosome protected fragments"),
    "psilac": ("pSILAC", "expression_profile", "exact", ""),
    "silac": ("SILAC", "expression_profile", "exact", ""),
    "proteomics": ("Proteomics", "expression_profile", "exact", ""),
    "hits-clip": ("HITS-CLIP", "occupancy_or_hybrid", "exact", ""),
    "par-clip": ("PAR-CLIP", "occupancy_or_hybrid", "exact", ""),
    "clip-seq": ("CLIP-seq", "occupancy_or_hybrid", "exact", ""),
    "eclip": ("eCLIP", "occupancy_or_hybrid", "exact", ""),
    "iclip": ("iCLIP", "occupancy_or_hybrid", "exact", ""),
    "clash": ("CLASH", "occupancy_or_hybrid", "exact", ""),
    "qclash": ("qCLASH", "occupancy_or_hybrid", "exact", ""),
    "chimeric fragments": ("Chimeric fragments", "occupancy_or_hybrid", "exact", ""),
    "ago-ip": ("AGO-IP", "occupancy_or_hybrid", "exact", ""),
    "rip-seq": ("RIP-Seq", "occupancy_or_hybrid", "exact", ""),
    "impact-seq": ("IMPACT-Seq", "occupancy_or_hybrid", "exact", ""),
    "biotin-microarrays": (
        "Biotin-Microarrays",
        "occupancy_or_hybrid",
        "exact",
        "biotinylated miRNA pulldown",
    ),
    "biotin-qpcr": ("Biotin-qPCR", "occupancy_or_hybrid", "exact", ""),
    "biotin-seq": ("Biotin-Seq", "occupancy_or_hybrid", "exact", ""),
    "hits-clip\u807d": (
        None,
        "unresolved",
        "review",
        "U+807D appended in miRTarBase mouse (2513 rows). resembles HITS-CLIP but is not auto-corrected",
    ),
    "other": (
        None,
        "unresolved",
        "review",
        "source's own unspecified label. present in BOTH sources",
    ),
    "sequencing": (None, "unresolved", "review", "which sequencing assay is unspecified"),
    "review": (
        None,
        "unresolved",
        "review",
        "the literal token 'review' appears in the Experiments column",
    ),
    "flow": (None, "unresolved", "review", "truncated; may or may not be Flow cytometry"),
    "3life": (
        None,
        "unresolved",
        "review",
        "TarBase spelling of a reporter-family assay; scope unverified",
    ),
    "3'life": (None, "unresolved", "review", "miRTarBase spelling"),
    "immunoprecipitaion": (
        None,
        "unresolved",
        "review",
        "misspelling present in source; IP target unspecified",
    ),
    "immunoprecipitaion (ip)": (None, "unresolved", "review", ""),
    "in vivo gain/loss-of-function experiments": (
        None,
        "unresolved",
        "review",
        "contains a single slash that must NOT be split",
    ),
    "lc-ms/ms": (None, "unresolved", "review", "single slash is part of the name"),
    "5.0": (
        None,
        "unresolved",
        "unparsed",
        "numeric value in the Experiments column (168 rows)",
    ),
    "": (None, "unresolved", "unparsed", "empty token produced by an empty '//' segment"),
}
_SPLIT_RE = re.compile("//|;")
_NUMERIC_RE = re.compile("^[\\d.]+$")


class AssayMap:
    """Assay normalization using the fixed source vocabulary above."""

    def __init__(self, *, version=MAPPING_VERSION):
        self.version = version
        self.table = {
            key: {"assay_std": std, "assay_class": cls, "status": status, "note": note}
            for key, (std, cls, status, note) in ASSAY_MAPPING.items()
        }

    @staticmethod
    def token_key(token):
        """Trim, collapse ASCII spaces/tabs, and case-fold without Unicode normalization."""
        return re.sub("[ \\t]+", " ", token.strip()).casefold()

    def lookup(self, token):
        key = self.token_key(token)
        hit = self.table.get(key)
        if hit is not None:
            return (key, hit["assay_std"], hit["assay_class"], hit["status"], hit["note"])
        if not key:
            return (key, None, "unresolved", "unparsed", "empty token")
        if _NUMERIC_RE.match(key):
            return (key, None, "unresolved", "unparsed", "numeric value, not an assay name")
        if key.count('"') % 2 == 1 or key.endswith('"""'):
            return (
                key,
                None,
                "unresolved",
                "unparsed",
                "unbalanced quote: CSV content misalignment",
            )
        return (
            key,
            None,
            "unresolved",
            "review",
            "token not present in mapping %s" % self.version,
        )

    def normalize_assay_field(self, raw, source):
        """Split and classify one raw assay field.

        Returns (tokens, flags).  `raw` is never modified; callers must store
        it verbatim alongside.  `source` selects the splitting rule.
        """
        flags = set()
        if raw is None:
            return ([], flags)
        if raw != raw.strip():
            flags.add("outer_whitespace")
        s = raw.strip()
        if source == "TarBase9":
            parts = [s] if s else []
        else:
            if "//" in s:
                flags.add("double_slash_multimethod")
            if ";" in s:
                flags.add("semicolon_multimethod")
            parts = _SPLIT_RE.split(s)
        out = []
        for i, tok in enumerate(parts):
            if tok.strip() == "" and len(parts) > 1:
                flags.add("empty_segment")
            key, std, cls, status, note = self.lookup(tok)
            if any((ord(c) > 127 for c in tok)):
                flags.add("non_ascii")
            if "/" in tok.strip():
                flags.add("unresolved_single_slash")
            if status == "review":
                flags.add("assay_review")
            if status == "unparsed":
                flags.add("assay_unparsed")
            out.append(
                {
                    "ordinal": i,
                    "token_raw": tok.strip(),
                    "token_key": key,
                    "assay_std": std,
                    "assay_class": cls,
                    "status": status,
                    "note": note,
                }
            )
        return (out, flags)


def describe_codepoints(s):
    """Human-readable report of the non-ASCII characters in a token."""
    return [(c, "U+%04X" % ord(c), unicodedata.name(c, "<unnamed>")) for c in s if ord(c) > 127]


VERSION = "source_annotation_v1"
TARGETED = {"reporter", "target_RNA", "target_protein"}
MAIN = TARGETED | {"expression_profile"}
EXTRA = {
    "3life": ("3LIFE", "reporter"),
    "3'life": ("3LIFE", "reporter"),
    "elisa": ("ELISA", "target_protein"),
    "immunohistochemistry": ("Immunohistochemistry", "target_protein"),
    "immunohistochemistry (ihc)": ("Immunohistochemistry", "target_protein"),
    "immunocytochemistry": ("Immunocytochemistry", "target_protein"),
    "immunocytochemistry (icc)": ("Immunocytochemistry", "target_protein"),
    "immunofluorescence": ("Immunofluorescence", "target_protein"),
    "immunoflourescence": ("Immunofluorescence", "target_protein"),
    "immunofluorescence analysis": ("Immunofluorescence", "target_protein"),
    "immunofluorescence assays": ("Immunofluorescence", "target_protein"),
    "in situ hybridization": ("In situ hybridization", "target_RNA"),
    "chromogenic in situ hybridization": ("In situ hybridization", "target_RNA"),
    "rt-pcr": ("RT-PCR", "target_RNA"),
    "rtpcr": ("RT-PCR", "target_RNA"),
    "real time rt-pcr": ("qRT-PCR", "target_RNA"),
    "real time pcr": ("qPCR", "target_RNA"),
    "branched dna probe assay": ("Branched DNA probe assay", "target_RNA"),
    "rna pull down assay": ("RNA pull-down", "binding"),
    "rna immunoprecipitation assay (rip)": ("RIP", "binding"),
    "immunoprecipitation": ("Immunoprecipitation", "binding"),
    "immunoprecipitaion": ("Immunoprecipitation", "binding"),
    "immunoprecipitaion (ip)": ("Immunoprecipitation", "binding"),
    "emsa": ("EMSA", "binding"),
    "2d-dige": ("2D-DIGE", "expression_profile"),
    "quantitative proteomic approach": ("Proteomics", "expression_profile"),
    "proteomics analysis": ("Proteomics", "expression_profile"),
    "protein array": ("Protein array", "expression_profile"),
    "pcr array": ("PCR array", "expression_profile"),
}
BAD = {"5.0", "pc3", 'plc/prf5) cell lines"', "hits-clip聽"}


def normalize_source(source, assay, amap=None):
    amap = amap or AssayMap()
    tokens, flags = amap.normalize_assay_field(assay, source)
    out = []
    for t in tokens:
        key = t["token_key"]
        std = t.get("assay_std")
        old = t["assay_class"]
        if key in EXTRA:
            std, kind = EXTRA[key]
        elif old == "reporter_target_sequence":
            kind = "reporter"
        elif old == "target_molecule_readout":
            kind = "target_protein" if std == "Western blot" else "target_RNA"
        elif old == "expression_profile":
            kind = "unresolved" if key == "srna-seq" else "expression_profile"
        elif old == "occupancy_or_hybrid":
            kind = "binding"
        else:
            kind = "unresolved"
        out.append(
            {
                "raw": t.get("token_raw", t.get("raw_token", key)),
                "key": key,
                "standard": std,
                "kind": kind,
                "integrity_hold": key in BAD
                or bool(re.fullmatch("\\d+(\\.\\d+)?", key))
                or key.count('"') % 2 == 1,
            }
        )
    return out


def classify_source(source, assay, label, restricted=False, amap=None):
    tokens = normalize_source(source, assay, amap)
    kinds = {t["kind"] for t in tokens}
    wanted = TARGETED if restricted else MAIN
    if any((t["integrity_hold"] for t in tokens)):
        status, reason = ("review", "damaged_assay_or_field")
    elif "non-functional" in (label or "").casefold():
        status, reason = ("excluded", "source_nonfunctional")
    elif kinds & wanted:
        status, reason = ("eligible", "source_annotation_eligible")
    elif kinds - {"unresolved"} and "unresolved" not in kinds:
        status, reason = ("excluded", "binding_or_outside_selected_classes")
    else:
        status, reason = ("review", "unclassified_assay")
    return {
        "status": status,
        "reason": reason,
        "classes": sorted(kinds),
        "tokens": tokens,
        "contributing_tokens": (
            [t["key"] for t in tokens if t["kind"] in wanted] if status == "eligible" else []
        ),
        "partial": status == "eligible" and "unresolved" in kinds,
    }
