"""Shared public column definitions and projections for all TSV routes."""

import json
import re
from app.public_output import public_cell

INTERACTION_HEADERS = [
    'circrna_id',
    'species',
    'partner_type',
    'partner_id',
    'partner_symbol',
    'interaction_class',
    'evidence_class',
    'binding_region_circ',
    'chimeric_read_count',
    'source',
    'isoform_id',
    'isoform_uid',
    'isoform_link_status',
    'mfe',
    'ago_support',
    'raw_biotype',
    'normalized_biotype',
    'biotype_category',
    'pair_id',
]
INTERACTION_FROM = ''' FROM catalog.interaction_pair ip
 JOIN catalog.circ_bsj_master b ON b.bsj_id=ip.bsj_id
 LEFT JOIN catalog.contact_source_annotation ca ON ca.pair_id=ip.pair_id
 LEFT JOIN catalog.circ_isoform_master iso ON iso.isoform_id=ip.isoform_id
 LEFT JOIN catalog.source_registry sr ON sr.source_id=ip.source_id'''
INTERACTION_SELECT = '''b.circrna_id,ip.species,ip.partner_type,ip.partner_id,ip.partner_symbol,
 ip.interaction_class,ip.evidence_class,ip.binding_region_circ,ip.chimeric_read_count,
 sr.source_name AS source,
 CASE WHEN iso.bsj_id=ip.bsj_id AND iso.isoform_uid IS NOT NULL THEN iso.isoform_id END AS isoform_id,
 CASE WHEN iso.bsj_id=ip.bsj_id THEN iso.isoform_uid END AS isoform_uid,
 CASE WHEN ip.isoform_id IS NULL THEN 'no_link' WHEN iso.isoform_id IS NULL THEN 'dangling_key'
      WHEN iso.bsj_id IS DISTINCT FROM ip.bsj_id THEN 'bsj_mismatch'
      WHEN iso.isoform_uid IS NULL THEN 'uid_missing' ELSE 'linked' END AS isoform_link_status,
 ip.mfe,ip.ago_support,ca.raw_biotype,ca.normalized_biotype,ca.biotype_category,ip.pair_id'''
AXIS_HEADERS = [
    'circrna_id',
    'circ_bsj_id',
    'species',
    'mirna_id',
    'mrna_id',
    'circ_evidence_records',
    'distinct_isoform_count',
    'evidence_row_count',
    'selected_group_count',
    'distinct_pmid_count',
    'source_eligible',
    'evidence_classes',
    'contributing_evidence_classes',
]
AXIS_SELECT = (
    'a.*,(SELECT b.circrna_id FROM catalog.circ_bsj_master b WHERE '
    'b.bsj_id=a.circ_bsj_id) AS circrna_id,'
)
EVIDENCE_HEADERS = [
    'species',
    'mirna',
    'target',
    'source',
    'assay',
    'PMID',
    'selection_status',
    'contributes_to_network',
    'evidence_id',
    'pmid_raw',
    'support_label_raw',
    'regulation_raw',
    'confidence_raw',
    'reason_codes',
    'classes',
]
MEMBER = (
    'EXISTS (SELECT 1 FROM public.web_eligible_evidence e WHERE e.release_id=d.release_id '
    'AND e.evidence_id=r.evidence_id AND e.species=f.species_file AND '
    'e.mirna_id=r.mirna_sym AND e.mrna_id=r.gene_sym)'
)
EVIDENCE_SELECT = (
    '''f.species_file AS species,r.mirna_sym AS mirna,r.gene_sym AS target,
 f.source,r.assay_raw AS assay,r.pmid_norm AS "PMID",d.status AS selection_status,
 ''' + MEMBER + ''' AS contributes_to_network,r.evidence_id,r.pmid_raw,
 r.support_label_raw,r.regulation_raw,r.confidence_raw,d.reason_codes,s.classes'''
)
RULE_MATCH = (
    's.source=f.source AND s.assay_sym=r.assay_sym AND '
    's.support_label_sym=r.support_label_sym'
)


def interaction_condition(
    bsj=None, species=None, evidence_class=None, partner_symbol=None, partner_type=None
):
    clauses, args = [], []
    for column, value in [
        ('bsj_id', bsj),
        ('species', species),
        ('evidence_class', evidence_class),
        ('partner_type', partner_type),
    ]:
        if value is not None:
            clauses.append('ip.' + column + '=%s')
            args.append(value)
    if partner_symbol is not None:
        clauses.append('ip.partner_symbol COLLATE "C"=%s COLLATE "C"')
        args.append(partner_symbol)
    return ' AND '.join(clauses) or 'true', args


def normalized_pmid(value):
    return re.sub(r'^(\d+)\.0$', r'\1', str(value)) if value is not None else None


def cell(value, column=None):
    if column in ('PMID', 'pmid_norm', 'pub_pmid'):
        value = normalized_pmid(value)
    value = public_cell(value, column)
    if value is None:
        return ''
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def serialize(row, headers):
    return [cell(row[key], key) for key in headers]
