"""Evidence ingest functions for CRITIC research data."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import csv
import io
import json
import os

PARSER_VERSION = "source-ev2.1"
csv.field_size_limit(1 << 24)
COPY_COLUMNS = [
    "file_id",
    "raw_record",
    "physical_line_end",
    "mirna_raw",
    "mirna_acc_raw",
    "gene_raw",
    "gene_acc_raw",
    "pmid_raw",
    "support_label_raw",
    "assay_raw",
    "regulation_raw",
    "confidence_raw",
    "species_mirna_raw",
    "species_gene_raw",
    "mirna_sym",
    "gene_sym",
    "gene_acc_norm",
    "pmid_norm",
    "assay_sym",
    "support_label_sym",
    "confidence_sym",
    "context_json",
    "extra_json",
    "ingest_status",
    "ingest_note",
    "raw_fields_json",
]
_ESC = str.maketrans({"\\": "\\\\", "\t": "\\t", "\n": "\\n", "\r": "\\r"})


def _copy_field(v):
    if v is None:
        return "\\N"
    return str(v).translate(_ESC)


def _json_or_null(d):
    d = {k: v for k, v in d.items() if v not in (None, "")}
    if not d:
        return None
    return json.dumps(d, ensure_ascii=False, separators=(",", ":"))


class _RowsIO(io.RawIOBase):
    """Adapt a line generator to the file object copy_expert() wants.

    Writing the 10.5 M rows to a temporary file first would need several GB of
    scratch space and would double the I/O for no benefit; COPY is happy to
    read from a stream.
    """

    def __init__(self, lines):
        self._lines = lines
        self._buf = b""

    def readable(self):
        return True

    def readinto(self, b):
        want = len(b)
        while len(self._buf) < want:
            try:
                self._buf += next(self._lines)
            except StopIteration:
                break
        take = self._buf[:want]
        self._buf = self._buf[want:]
        b[: len(take)] = take
        return len(take)


class SourceFile:
    """One input file plus the field mapping that turns its rows into evidence.

    `mapper` takes the header list and one parsed field list and returns the
    dict of evidence columns, or raises to quarantine the row.
    """

    def __init__(self, source, species_file, path, delimiter, encoding, load_order, mapper):
        self.source = source
        self.species_file = species_file
        self.path = path
        self.delimiter = delimiter
        self.encoding = encoding
        self.load_order = load_order
        self.mapper = mapper


def register_file(conn, spec):
    """Register the source and its parsing contract in a fresh build."""
    with open(spec.path, newline="", encoding=spec.encoding) as fh:
        header = next(csv.reader(fh, delimiter=spec.delimiter))
    cur = conn.cursor()
    cur.execute(
        "SELECT file_id FROM evidence_source_file WHERE source=%s AND species_file=%s AND load_order=%s",
        (spec.source, spec.species_file, spec.load_order),
    )
    row = cur.fetchone()
    if row:
        cur.close()
        raise ValueError("Source already loaded; use a fresh build database")
    cur.execute(
        """INSERT INTO evidence_source_file (source,
                 species_file, path, bytes, header_json, load_order, parser_version)
VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING file_id""",
        (
            spec.source,
            spec.species_file,
            spec.path,
            os.path.getsize(spec.path),
            json.dumps(header, ensure_ascii=False),
            spec.load_order,
            PARSER_VERSION,
        ),
    )
    file_id = cur.fetchone()[0]
    conn.commit()
    cur.close()
    return (file_id, header)


def _emit(spec, file_id, header, counters, progress_every=1000000):
    with open(spec.path, newline="", encoding=spec.encoding) as fh:
        reader = csv.reader(fh, delimiter=spec.delimiter)
        next(reader)
        ordinal = -1
        for fields in reader:
            ordinal += 1
            rec = {
                "file_id": file_id,
                "raw_record": ordinal,
                "physical_line_end": reader.line_num,
            }
            if len(fields) != len(header):
                rec.update({c: None for c in COPY_COLUMNS if c not in rec})
                rec["mirna_sym"] = rec["gene_sym"] = ""
                rec["assay_sym"] = rec["support_label_sym"] = rec["confidence_sym"] = ""
                rec["ingest_status"] = "parse_quarantine"
                rec["ingest_note"] = "field count %d != header %d" % (len(fields), len(header))
                counters["parse_quarantine"] += 1
            else:
                rec.update(spec.mapper(header, fields))
                counters[rec["ingest_status"]] += 1
            rec["raw_fields_json"] = json.dumps(
                fields, ensure_ascii=False, separators=(",", ":")
            )
            counters["rows"] += 1
            if progress_every and counters["rows"] % progress_every == 0:
                print(
                    "    %s %s: %d rows" % (spec.source, spec.species_file, counters["rows"]),
                    flush=True,
                )
            yield ("\t".join((_copy_field(rec.get(c)) for c in COPY_COLUMNS)) + "\n").encode(
                "utf-8"
            )


def ingest(conn, spec):
    """Stream a source file into the fresh build; preserve source row ordinals."""
    file_id, header = register_file(conn, spec)
    cur = conn.cursor()
    counters = {"rows": 0, "retained": 0, "missing_identifier": 0, "parse_quarantine": 0}
    stream = io.BufferedReader(_RowsIO(_emit(spec, file_id, header, counters)), 1 << 20)
    cur.copy_expert(
        "COPY mirna_mrna_evidence_raw (%s) FROM STDIN" % ", ".join(COPY_COLUMNS), stream
    )
    cur.execute(
        "UPDATE evidence_source_file SET raw_rows=%s WHERE file_id=%s",
        (counters["rows"], file_id),
    )
    conn.commit()
    cur.close()
    print(
        "  %s/%s file_id=%d rows=%d retained=%d missing_identifier=%d quarantine=%d"
        % (
            spec.source,
            spec.species_file,
            file_id,
            counters["rows"],
            counters["retained"],
            counters["missing_identifier"],
            counters["parse_quarantine"],
        )
    )
    return (file_id, counters["rows"])


def tarbase_mapper(header, fields):
    """TarBase v9 row -> evidence columns.

    Legacy string handling reproduced exactly, and marked as derived:
      mirna_sym / gene_sym   .strip()
      pmid_norm              NULL for 'NA', '' and 'nan'   (parse_tarbase.py)
      confidence_sym         .strip(), defaulting to '0' when the column is absent
    TarBase carries no Support Type column at all, so support_label_* stay empty;
    the loader's strong/weak label came only from experimental_method.
    """
    r = dict(zip(header, fields))
    mirna_raw = r.get("mirna_name")
    gene_raw = r.get("gene_name")
    pmid_raw = r.get("article_pubmed_id")
    pmid_s = str(pmid_raw or "").strip()
    mirna_sym = (mirna_raw or "").strip()
    gene_sym = (gene_raw or "").strip()
    return {
        "mirna_raw": mirna_raw,
        "mirna_acc_raw": r.get("mirna_id"),
        "gene_raw": gene_raw,
        "gene_acc_raw": r.get("gene_id"),
        "pmid_raw": pmid_raw,
        "support_label_raw": None,
        "assay_raw": r.get("experimental_method"),
        "regulation_raw": r.get("regulation"),
        "confidence_raw": r.get("confidence"),
        "species_mirna_raw": r.get("species"),
        "species_gene_raw": r.get("species"),
        "mirna_sym": mirna_sym,
        "gene_sym": gene_sym,
        "gene_acc_norm": None,
        "pmid_norm": None if pmid_s in ("NA", "", "nan") else pmid_s,
        "assay_sym": (r.get("experimental_method") or "").strip(),
        "support_label_sym": "",
        "confidence_sym": (r.get("confidence") or "0").strip() if "confidence" in r else "0",
        "context_json": _json_or_null(
            {
                "gene_location": r.get("gene_location"),
                "transcript_name": r.get("transcript_name"),
                "transcript_id": r.get("transcript_id"),
                "chromosome": r.get("chromosome"),
                "start": r.get("start"),
                "end": r.get("end"),
                "strand": r.get("strand"),
                "tissue": r.get("tissue"),
                "cell_line": r.get("cell_line"),
                "cell_type": r.get("cell_type"),
            }
        ),
        "extra_json": _json_or_null(
            {
                "interaction_group": r.get("interaction_group"),
                "microt_score": r.get("microt_score"),
                "comment": r.get("comment"),
            }
        ),
        "ingest_status": "retained" if mirna_sym and gene_sym else "missing_identifier",
        "ingest_note": None if mirna_sym and gene_sym else "empty mirna_name or gene_name",
    }


def mirtarbase_mapper(header, fields):
    """miRTarBase 2025 row -> evidence columns.

    Legacy string handling reproduced exactly:
      gene_acc_norm  Entrez .strip().split('.')[0], NULL when empty
      pmid_norm      .strip().split('.')[0], NULL when empty  — note there is no
                     'NA' handling here, unlike TarBase; '33184234.0' becomes
                     '33184234' because the source ships PMIDs as floats.
    Support Type is preserved verbatim.  Non-Functional rows are RETAINED at
    ingest and excluded by policy, so the 5,336 of them stay auditable.
    """
    r = dict(zip(header, fields))
    mirna_raw = r.get("miRNA")
    gene_raw = r.get("Target Gene")
    entrez = str(r.get("Target Gene (Entrez ID)") or "").strip()
    pmid_s = str(r.get("References (PMID)") or "").strip()
    mirna_sym = (mirna_raw or "").strip()
    gene_sym = (gene_raw or "").strip()
    return {
        "mirna_raw": mirna_raw,
        "mirna_acc_raw": None,
        "gene_raw": gene_raw,
        "gene_acc_raw": r.get("Target Gene (Entrez ID)"),
        "pmid_raw": r.get("References (PMID)"),
        "support_label_raw": r.get("Support Type"),
        "assay_raw": r.get("Experiments"),
        "regulation_raw": None,
        "confidence_raw": None,
        "species_mirna_raw": r.get("Species (miRNA)"),
        "species_gene_raw": r.get("Species (Target Gene)"),
        "mirna_sym": mirna_sym,
        "gene_sym": gene_sym,
        "gene_acc_norm": entrez.split(".")[0] if entrez else None,
        "pmid_norm": pmid_s.split(".")[0] if pmid_s else None,
        "assay_sym": (r.get("Experiments") or "").strip(),
        "support_label_sym": (r.get("Support Type") or "").strip(),
        "confidence_sym": "",
        "context_json": None,
        "extra_json": _json_or_null({"mirtarbase_id": r.get("miRTarBase ID")}),
        "ingest_status": "retained" if mirna_sym and gene_sym else "missing_identifier",
        "ingest_note": None if mirna_sym and gene_sym else "empty miRNA or Target Gene",
    }
