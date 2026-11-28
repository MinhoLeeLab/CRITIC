"""Load catalog functions for CRITIC research data."""

import uuid
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import csv
import os
import collections
from psycopg2.extras import execute_values
from pyfaidx import Fasta
from pyliftover import LiftOver
from db.common import run_root, TransactionView
import db.load_atlas as atlas
import db.load_isoforms as isoforms
import db.sequences as sequences
import db.load_sites as mirna_sites
import db.mapping_contacts as circtarget

SPECIES = {"human": "Homo sapiens", "mouse": "Mus musculus"}


def item(manifest, name):
    return manifest["_files"][name]


def source(c, name):
    with c.cursor() as q:
        q.execute("SELECT source_id FROM catalog.source_registry WHERE source_name=%s", (name,))
        r = q.fetchone()
        if r:
            return r[0]
        q.execute(
            "INSERT INTO catalog.source_registry(source_name,source_type) VALUES (%s,'public_db') RETURNING source_id",
            (name,),
        )
        return q.fetchone()[0]


def lookup(c, species, atlas_only=True):
    with c.cursor() as q:
        q.execute(
            """SELECT bsj_id,chr,bsj_start,bsj_end,strand
FROM catalog.circ_bsj_master b
JOIN catalog.source_registry s USING(source_id)
WHERE b.species=%s""" + (" AND s.source_name='circAtlas3.0'" if atlas_only else ""),
            (species,),
        )
        out = {}
        for bid, chrom, start, end, strand in q.fetchall():
            key = (chrom, int(start), int(end), strand.strip())
            if key in out and out[key] != bid:
                raise ValueError(
                    "Ambiguous scientific BSJ key; provide a reviewed ID mapping instead of last-row selection"
                )
            out[key] = bid
    return out


def load_atlas(c, m):
    c.cursor().execute("SET search_path TO catalog,public")
    sid = source(c, "circAtlas3.0")
    v = TransactionView(c)
    out = {}
    for sp in SPECIES:
        atlas.CIRCATLAS_DIR = str(item(m, "atlas_" + sp).parent)
        atlas.SPECIES_META[sp] = dict(
            atlas.SPECIES_META[sp],
            bed=item(m, "atlas_" + sp).name,
            seq=item(m, "atlas_sequence_" + sp).name,
        )
        if item(m, "atlas_sequence_" + sp).parent != item(m, "atlas_" + sp).parent:
            raise ValueError("Atlas BED and sequence files must share their source directory")
        out[sp] = atlas.parse_and_load(sp, sid, v)
    return out


def load_isoforms(c, m):
    c.cursor().execute("SET search_path TO catalog,public")
    sid = source(c, "FL-circAS")
    v = TransactionView(c)
    out = {}
    for sp, species in SPECIES.items():
        isoforms.FL_DIR = str(item(m, "isoforms_" + sp).parent)
        isoforms.SPECIES_META[sp]["isoform"] = item(m, "isoforms_" + sp).name
        out[sp] = isoforms.parse_and_load(sp, sid, lookup(c, species), v)
    return {
        "inserted": out,
        "inclusion": "circAtlas-only coordinate lookup before circBase-only registration",
    }


def load_sites(c, m):
    c.cursor().execute("SET search_path TO catalog,public")
    sid = source(c, "FL-circAS")
    v = TransactionView(c)
    out = {}
    with c.cursor() as q:
        q.execute("SELECT isoform_uid,isoform_id FROM catalog.circ_isoform_master")
        uid = dict(q.fetchall())
    for sp, species in SPECIES.items():
        path = item(m, "sites_" + sp)
        mirna_sites.FL_DIR = str(path.parent)
        mirna_sites.SPECIES_META[sp]["file"] = path.name
        mirna_sites.parse_and_load(sp, sid, lookup(c, species), uid, v)
        path = item(m, "sites_" + sp)
        out[sp] = {"source": path.name, "count_recovered_from_original_source": True}
    return out


def _support(c, rows):
    with c.cursor() as q:
        execute_values(
            q,
            """UPDATE catalog.interaction_pair p
SET ago_support=v.n::smallint
FROM (
      VALUES %s) v(n, iid, mirna, region)
WHERE p.isoform_id=v.iid::integer
    AND p.partner_id=v.mirna
    AND p.binding_region_circ=v.region""",
            rows,
        )


def liftover_record(lo, chrom, start, end, strand):
    """Convert BED [start,end) to destination 1-based inclusive catalog coordinates."""
    from db.mapping import lift_interval

    return lift_interval(lo, chrom, start, end, strand)


def map_circbase(c, m):
    c.cursor().execute("SET search_path TO catalog,public")
    sid = source(c, "circBase")
    mapped = []
    rejected = []
    from db.mapping import restore_historical as restore_historical

    historical = restore_historical(c, m)
    mapped.extend(historical)
    from db.mapping import restore_unresolved as restore

    carried = restore(c, m)
    for sp, species in SPECIES.items():
        if sp == "mouse":
            import db.mouse_accessions as mouse_accessions

            mouse_accessions.ID_MAP = str(item(m, "mouse_accession_map"))
            mouse_accessions.BED = str(item(m, "circbase_mouse"))
            mouse_accessions.CHAIN = str(item(m, "chain_mouse"))
            accessions = mouse_accessions.build_accession_to_coord()
            idx = lookup(c, species, True)
            tolerant = {}
            for (ch, start, end, strand), bid in idx.items():
                for key in [(ch, start, end, strand), (ch, start + 1, end, strand)]:
                    if key in tolerant and tolerant[key] != bid:
                        raise ValueError(
                            "Ambiguous mouse one-base coordinate match requires a reviewed mapping"
                        )
                    tolerant[key] = bid
            for ordinal, (cid, coords) in enumerate(sorted(accessions.items())):
                bid = tolerant.get(coords)
                if bid is None:
                    rejected.append(
                        [sp, ordinal, cid, "no_atlas_match_no_mouse_stub_registration"]
                    )
                else:
                    mapped.append([species, cid, bid, *coords])
            continue
        lo = LiftOver(str(item(m, "chain_" + sp)))
        idx = lookup(c, species, False)
        with item(m, "circbase_" + sp).open() as f:
            for n, line in enumerate(f):
                if line.startswith("#") or not line.strip():
                    continue
                cols = line.rstrip("\n").split("\t")
                chrom, start, end, cid, score, strand = cols[:6]
                coords, reason = liftover_record(lo, chrom, int(start), int(end), strand)
                if coords is None:
                    rejected.append([sp, n, cid, reason])
                    continue
                bid = idx.get(coords)
                with c.cursor() as q:
                    if bid is None:
                        q.execute(
                            """INSERT INTO catalog.circ_bsj_master(circrna_id,
                        chr, bsj_start, bsj_end, strand, species, genome_assembly, source_id)
VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING bsj_id""",
                            (cid, *coords, species, "hg38" if sp == "human" else "mm10", sid),
                        )
                        bid = q.fetchone()[0]
                        idx[coords] = bid
                    else:
                        q.execute(
                            "UPDATE catalog.circ_bsj_master SET circrna_id_alt=%s WHERE bsj_id=%s",
                            (cid, bid),
                        )
                mapped.append([species, cid, bid, *coords])
    if "annotation_human" in m["_files"]:
        from db.mapping import parse_gtf_genes, find_overlapping_gene

        genes = parse_gtf_genes(str(item(m, "annotation_human")))
        with c.cursor() as q:
            q.execute("""SELECT bsj_id,chr,bsj_start,bsj_end,strand
FROM catalog.circ_bsj_master
WHERE species='Homo sapiens'
    AND circrna_id LIKE 'hsa_circ_%'
    AND (gene_symbol IS NULL
         OR gene_symbol='')""")
            targets = q.fetchall()
            for bid, ch, start, end, strand in targets:
                gene = find_overlapping_gene(ch, start, end, strand, genes)
                if gene:
                    q.execute(
                        "UPDATE catalog.circ_bsj_master SET gene_symbol=%s WHERE bsj_id=%s",
                        (gene, bid),
                    )
    with (run_root() / "results/circbase_mapping.tsv").open("w") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["species", "circbase_id", "bsj_id", "chr", "start", "end", "strand"])
        w.writerows(mapped)
    with (run_root() / "results/mapping_rejections.tsv").open("w") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["species_file", "ordinal0", "source_id", "reason"])
        w.writerows(rejected)
    from db.mapping import populate_aliases as populate

    alias_result = populate(c, m, mapped)
    return dict(
        alias_result,
        **{
            "mapped": len(mapped),
            "unresolved_carried": carried,
            "historical_identity_links": len(historical),
            "rejected": len(rejected),
            "ambiguity_behavior": "Explicit rejection; historical first-match behavior is not silently substituted",
        },
    )


def load_contacts(c, m):
    from db.mapping import validate_contact_mode, classify_biotype

    validate_contact_mode(m.get("contact_category_mode", "source_annotation"))
    c.cursor().execute("SET search_path TO catalog,public")
    sid = source(c, "CircTarget")
    with c.cursor() as q:
        q.execute(
            "SELECT species,bsj_id,circrna_id,circrna_id_alt FROM catalog.circ_bsj_master"
        )
        records = q.fetchall()
    ids = {(s, cid): bid for s, bid, cid, alt in records}
    ids.update({(s, alt): bid for s, bid, cid, alt in records if alt})
    mapping = list(
        csv.DictReader((run_root() / "results/circbase_mapping.tsv").open(), delimiter="\t")
    )
    coords = {
        (r["species"], r["circbase_id"]): (
            r["chr"],
            int(r["start"]),
            int(r["end"]),
            r["strand"],
        )
        for r in mapping
    }
    mapped_ids = {(r["species"], r["circbase_id"]): int(r["bsj_id"]) for r in mapping}
    idx = {s: lookup(c, s, False) for s in SPECIES.values()}
    rows = []
    reasons = collections.Counter()
    annotations = []
    pair_ids = []
    source_key = "CircTarget"

    def numeric(value, cast=float):
        try:
            return cast(float(value)) if cast == int else float(value)
        except (ValueError, TypeError):
            return None

    with item(m, "circtarget").open() as f:
        for n, row in enumerate(csv.DictReader(f)):
            species = circtarget.parse_species(row["Species"])
            cid = row["circRNA ID"].strip()
            bid = ids.get((species, cid), mapped_ids.get((species, cid)))
            broad = False
            if species not in idx:
                reasons["unsupported_species"] += 1
                continue
            if species != "Mus musculus" and bid is None and ((species, cid) in coords):
                result = circtarget.match_circbase_id(
                    cid, {cid: coords[species, cid]}, idx[species]
                )
                if result:
                    bid, broad = result
            if bid is None:
                reasons["unmapped_or_species_conflict"] += 1
                continue
            annotation = classify_biotype(row["Gene type"])
            annotations.append(
                (
                    source_key,
                    n,
                    bid,
                    species,
                    cid,
                    row["Gene name"].strip(),
                    row["Gene type"],
                    annotation["normalized"],
                    annotation["category"],
                    annotation["include_A"],
                    annotation["include_B"],
                    row["Interaction type"].strip(),
                )
            )
            ptype, iclass = circtarget.gene_type_to_partner(row["Gene type"])
            rows.append(
                (
                    bid,
                    ptype,
                    row["Ensembl ID"].strip(),
                    row["Gene name"].strip(),
                    iclass,
                    row["Interaction type"].strip(),
                    numeric(row["Chimeric read count"], int),
                    numeric(row["P-value"]),
                    row["Detected method"].strip(),
                    "chimeric_read_supported",
                    species,
                    row["Cell line/Tissue"].strip(),
                    sid,
                    broad,
                    None,
                )
            )
            reasons["broad" if broad else "matched"] += 1
            if len(rows) >= 5000:
                pair_ids.extend(_contacts(c, rows))
                rows = []
    if rows:
        pair_ids.extend(_contacts(c, rows))
    with c.cursor() as q:
        execute_values(
            q,
            """INSERT INTO catalog.contact_source_annotation(source_key,
                        ordinal0, bsj_id, species, source_accession, gene_symbol, raw_biotype,
                        normalized_biotype, biotype_category, include_A, include_B, binding_region, pair_id)
VALUES %s""",
            [a + (pid,) for a, pid in zip(annotations, pair_ids)],
        )
    return dict(reasons)


def _contacts(c, rows):
    with c.cursor() as q:
        return [
            r[0]
            for r in execute_values(
                q,
                """INSERT INTO catalog.interaction_pair(bsj_id,
                        partner_type, partner_id, partner_symbol, interaction_class,
                        binding_region_circ, chimeric_read_count, p_value, detected_method, evidence_class, species,
                        cell_line_tissue, source_id, broad_match_flag, ago_support)
VALUES %s RETURNING pair_id""",
                rows,
                fetch=True,
            )
        ]


def reconstruct(c, m):
    c.cursor().execute("SET search_path TO catalog,public")
    report = {}
    v = TransactionView(c)
    for sp, species in SPECIES.items():
        path = item(m, "genome_" + sp)
        fasta = Fasta(
            str(path),
            indexname=str(run_root() / "results" / f"{sp}.fai"),
            sequence_always_upper=True,
        )
        sequences.process_species(v, fasta, species)
        fasta.close()
    with c.cursor() as q:
        q.execute("UPDATE catalog.circ_isoform_master SET is_partial=(isoform_length<200)")
        q.execute("""SELECT b.species,i.isoform_uid,i.isoform_length,i.sequence
FROM catalog.circ_isoform_master i
JOIN catalog.circ_bsj_master b USING(bsj_id)
ORDER BY b.species,i.isoform_uid""")
        rows = q.fetchall()
    ref = (
        {
            r["isoform_uid"]: r["sequence"]
            for r in csv.DictReader(item(m, "sequence_validation").open(), delimiter="\t")
        }
        if "sequence_validation" in m["_files"]
        else {}
    )
    if "circbase_sequence_human" in m["_files"]:
        from db.sequences import compare
        from db.common import atomic

        report = compare(c, m)
        atomic(run_root() / "results/circbase_sequence_validation.json", report)
    output = []
    with (run_root() / "results/mature_sequences.fa").open("w") as f:
        for species, uid, length, seq in rows:
            if seq:
                f.write(">" + species + "|" + uid + "\n" + seq + "\n")
            expected = ref.get(uid)
            output.append(
                [
                    species,
                    uid,
                    len(seq) if seq else 0,
                    length,
                    expected is not None,
                    seq == expected if expected is not None else None,
                ]
            )
    with (run_root() / "results/sequence_validation.tsv").open("w") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(
            [
                "species",
                "isoform_uid",
                "observed_length",
                "source_length",
                "reference_available",
                "exact_match",
            ]
        )
        w.writerows(output)
    return {
        "isoforms": len(rows),
        "with_sequence": sum((bool(x[3]) for x in rows)),
        "comparable": sum((x[4] for x in output)),
        "exact_matches": sum((x[5] is True for x in output)),
        "circbase_reference_validation": report,
        "comparison": "Exact orientation, no rotation or reverse-complement rescue; missing references remain unassessed",
    }


def profiles(c, m):
    from psycopg2.extras import Json

    with c.cursor() as q:
        q.execute(
            "INSERT INTO catalog.candidate_metadata(payload) VALUES (%s)",
            (
                Json(
                    {
                        "catalog_id": str(uuid.uuid4()),
                        "software_version": "1.0.0",
                        "target_scope": m.get("target_scope"),
                        "input_files": sorted(m["files"]),
                        "coordinate_status_rule": "Only explicit status rows assert unresolved; absence does not certify validation",
                    }
                ),
            ),
        )
        q.execute("""UPDATE catalog.circ_bsj_master b
SET isoform_count=
    (SELECT count(*)
     FROM catalog.circ_isoform_master i
     WHERE i.bsj_id=b.bsj_id),
    interaction_count=
    (SELECT count(*)
     FROM catalog.interaction_pair i
     WHERE i.bsj_id=b.bsj_id)""")
        q.execute("""INSERT INTO public.circ_bsj_master
SELECT bsj_id,circrna_id,gene_symbol,chr,bsj_start,bsj_end,strand,species,genome_assembly,
       circrna_type,circrna_id_alt,isoform_count,interaction_count,triplet_count,
       unique_triplet_pair_count
FROM catalog.circ_bsj_master""")
        q.execute("""INSERT INTO public.circ_mirna_profile
SELECT species,bsj_id,partner_id,count(*),count(DISTINCT isoform_id),count(*) FILTER(
                                                                                     WHERE isoform_id IS NULL)
FROM catalog.interaction_pair
WHERE evidence_class='ago_clip_supported'
    AND partner_type='miRNA'
GROUP BY 1,2,3""")
        scope = m.get("target_scope", "source_rule_mRNA")
        if scope in ("A_broad", "B_protein_coding"):
            column = "include_A" if scope == "A_broad" else "include_B"
            q.execute("""INSERT INTO public.circ_mrna_chimeric_d
SELECT species,bsj_id,gene_symbol,binding_region
FROM catalog.contact_source_annotation
WHERE """ + column)
        elif scope == "source_rule_mRNA":
            q.execute("""INSERT INTO public.circ_mrna_chimeric_d
SELECT species,bsj_id,partner_symbol,COALESCE(binding_region_circ,
                                         '')
FROM catalog.interaction_pair
WHERE evidence_class='chimeric_read_supported'
    AND partner_type='mRNA'""")
        else:
            raise ValueError(
                "Target scope is not selected; author decision is required before graph construction"
            )
        p = run_root() / "results/circ_profile.tsv"
        with p.open("w") as f:
            q.copy_expert(
                'COPY (SELECT * FROM public.circ_mirna_profile ORDER BY species COLLATE "C",bsj_id,partner_id COLLATE "C") TO STDOUT WITH (FORMAT CSV,HEADER,DELIMITER E\'\\t\')',
                f,
            )
        q.execute("SELECT count(*) FROM public.circ_mirna_profile")
        n = q.fetchone()[0]
        with (run_root() / "results/bsj_key_map.tsv").open("w") as f:
            q.copy_expert(
                "COPY (SELECT bsj_id,species,circrna_id,chr,bsj_start,bsj_end,strand FROM catalog.circ_bsj_master ORDER BY bsj_id) TO STDOUT WITH (FORMAT CSV,HEADER,DELIMITER E'\\t')",
                f,
            )
    return {
        "profile_rows": n,
        "profile_file": str(p),
        "surrogate_ID_contract": "Scientific BSJ key mapping emitted; rebuilt IDs are not assumed equal to historical IDs",
    }
