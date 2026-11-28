-- CRITIC research schema. Apply to an empty dedicated build database.

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;

SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

CREATE SCHEMA catalog;

CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public;

SET default_tablespace = '';

SET default_table_access_method = heap;

CREATE TABLE catalog.circ_bsj_master (
    bsj_id integer NOT NULL,
    circrna_id character varying(250) NOT NULL,
    gene_symbol character varying(250),
    chr character varying(50),
    bsj_start bigint,
    bsj_end bigint,
    strand character(1),
    species character varying(100),
    genome_assembly character varying(20),
    circrna_type character varying(50),
    circrna_id_alt text,
    source_id integer,
    isoform_count integer DEFAULT 0,
    interaction_count integer DEFAULT 0,
    triplet_count bigint DEFAULT 0,
    unique_triplet_pair_count bigint DEFAULT 0,
    CONSTRAINT circ_bsj_master_strand_check CHECK ((strand = ANY (ARRAY['+'::bpchar, '-'::bpchar, '.'::bpchar])))
);

CREATE SEQUENCE catalog.circ_bsj_master_bsj_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE catalog.circ_bsj_master_bsj_id_seq OWNED BY catalog.circ_bsj_master.bsj_id;

CREATE TABLE catalog.circ_isoform_master (
    isoform_id integer NOT NULL,
    bsj_id integer NOT NULL,
    isoform_uid character varying(1000),
    exon_chain text,
    isoform_length integer,
    sequence text,
    isoform_source character varying(50),
    detection_tech character varying(100),
    expressed_in text,
    evidence_pmid character varying(20),
    source_id integer,
    is_partial boolean
);

CREATE SEQUENCE catalog.circ_isoform_master_isoform_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE catalog.circ_isoform_master_isoform_id_seq OWNED BY catalog.circ_isoform_master.isoform_id;

CREATE TABLE catalog.circbase_atlas_xref (
    circbase_bsj_id integer NOT NULL,
    atlas_bsj_id integer NOT NULL,
    start_diff integer,
    end_diff integer,
    created_at timestamp without time zone DEFAULT now()
);

CREATE TABLE catalog.controlled_vocab (
    vocab_id integer NOT NULL,
    category character varying(100) NOT NULL,
    term character varying(100) NOT NULL,
    definition text,
    pmid_ref character varying(20)
);

CREATE SEQUENCE catalog.controlled_vocab_vocab_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE catalog.controlled_vocab_vocab_id_seq OWNED BY catalog.controlled_vocab.vocab_id;

CREATE TABLE catalog.interaction_pair (
    pair_id integer NOT NULL,
    bsj_id integer NOT NULL,
    isoform_id integer,
    partner_type character varying(20) NOT NULL,
    partner_id character varying(100) NOT NULL,
    partner_symbol character varying(100),
    interaction_class character varying(50) NOT NULL,
    binding_region_circ text,
    binding_region_partner text,
    duplex_length smallint,
    mfe double precision,
    chimeric_read_count integer,
    evidence_class character varying(80) NOT NULL,
    mechanism_tag text,
    species character varying(100),
    cell_line_tissue text,
    pub_id integer,
    source_id integer,
    created_at timestamp without time zone DEFAULT now(),
    broad_match_flag boolean DEFAULT false,
    p_value double precision,
    detected_method character varying(50),
    ago_support smallint DEFAULT 0,
    CONSTRAINT interaction_pair_evidence_class_check CHECK (((evidence_class)::text = ANY (ARRAY[('predicted_only'::character varying)::text, ('ago_clip_supported'::character varying)::text, ('chimeric_read_supported'::character varying)::text]))),
    CONSTRAINT interaction_pair_partner_type_check CHECK (((partner_type)::text = ANY (ARRAY[('miRNA'::character varying)::text, ('mRNA'::character varying)::text, ('lncRNA'::character varying)::text])))
);

CREATE SEQUENCE catalog.interaction_pair_pair_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE catalog.interaction_pair_pair_id_seq OWNED BY catalog.interaction_pair.pair_id;

CREATE TABLE catalog.publication_master (
    pub_id integer NOT NULL,
    pmid character varying(20),
    doi text,
    title text,
    journal character varying(200),
    year smallint,
    species character varying(100),
    topic_tag character varying(100),
    curation_status character varying(20) DEFAULT 'pending'::character varying NOT NULL,
    source_id integer,
    CONSTRAINT publication_master_curation_status_check CHECK (((curation_status)::text = ANY (ARRAY[('pending'::character varying)::text, ('curated'::character varying)::text, ('reviewed'::character varying)::text])))
);

CREATE SEQUENCE catalog.publication_master_pub_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE catalog.publication_master_pub_id_seq OWNED BY catalog.publication_master.pub_id;

CREATE TABLE catalog.source_registry (
    source_id integer NOT NULL,
    source_name character varying(100) NOT NULL,
    source_type character varying(50) NOT NULL,
    version character varying(50),
    url text,
    download_date date,
    pmid character varying(20),
    doi text,
    notes text,
    CONSTRAINT source_registry_source_type_check CHECK (((source_type)::text = ANY (ARRAY[('public_db'::character varying)::text, ('literature'::character varying)::text, ('interactome_tech'::character varying)::text])))
);

CREATE SEQUENCE catalog.source_registry_source_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE catalog.source_registry_source_id_seq OWNED BY catalog.source_registry.source_id;

CREATE TABLE public.analysis_release (
    release_id text NOT NULL,
    release_label text NOT NULL,
    variant text NOT NULL CHECK (variant IN ('main','restricted'))
);

CREATE TABLE public.circ_bsj_master (
    bsj_id bigint NOT NULL,
    circrna_id text,
    gene_symbol text,
    chr text,
    bsj_start bigint,
    bsj_end bigint,
    strand text,
    species text,
    genome_assembly text,
    circrna_type text,
    circrna_id_alt text,
    isoform_count integer,
    interaction_count integer,
    triplet_count bigint,
    unique_triplet_pair_count bigint
);

CREATE TABLE public.circ_mirna_profile (
    species text NOT NULL,
    bsj_id bigint NOT NULL,
    partner_id text NOT NULL,
    evidence_records integer NOT NULL,
    distinct_isoforms integer,
    null_isoform_records integer
);

CREATE TABLE public.interaction_pair (
    pair_id bigint NOT NULL,
    bsj_id bigint NOT NULL,
    isoform_id bigint,
    partner_type text NOT NULL,
    partner_id text NOT NULL,
    partner_symbol text,
    species text NOT NULL,
    evidence_class text NOT NULL,
    source_id integer,
    synthetic boolean DEFAULT true NOT NULL
);

CREATE VIEW public.circ_mirna_profile_from_ip AS
    SELECT species,
    bsj_id,
    partner_id,
    count(*) AS evidence_records,
    count(DISTINCT isoform_id) AS distinct_isoforms
    FROM public.interaction_pair
    WHERE ((partner_type = 'miRNA'::text) AND (evidence_class <> 'predicted_only'::text))
    GROUP BY species, bsj_id, partner_id;

CREATE TABLE public.circ_mrna_chimeric_d (
    species text NOT NULL,
    bsj_id bigint NOT NULL,
    partner_symbol text NOT NULL,
    binding_region_circ text NOT NULL
);

CREATE TABLE public.evidence_source_file (
    file_id integer NOT NULL,
    source text NOT NULL,
    species_file text NOT NULL,
    path text NOT NULL,
    bytes bigint NOT NULL,
    header_json jsonb NOT NULL,
    raw_rows bigint,
    load_order integer NOT NULL,
    parser_version text NOT NULL,
    loaded_at timestamp with time zone DEFAULT now() NOT NULL
);

CREATE TABLE public.mirna_mrna_evidence_raw (
    evidence_id bigint NOT NULL,
    file_id integer NOT NULL,
    raw_record bigint NOT NULL,
    physical_line_end bigint,
    mirna_raw text,
    mirna_acc_raw text,
    gene_raw text,
    gene_acc_raw text,
    pmid_raw text,
    support_label_raw text,
    assay_raw text,
    regulation_raw text,
    confidence_raw text,
    species_mirna_raw text,
    species_gene_raw text,
    mirna_sym text DEFAULT ''::text NOT NULL,
    gene_sym text DEFAULT ''::text NOT NULL,
    gene_acc_norm text,
    pmid_norm text,
    assay_sym text DEFAULT ''::text NOT NULL,
    support_label_sym text DEFAULT ''::text NOT NULL,
    confidence_sym text DEFAULT ''::text NOT NULL,
    context_json jsonb,
    extra_json jsonb,
    ingest_status text NOT NULL,
    ingest_note text,
    raw_fields_json jsonb,
    raw_byte_start bigint,
    raw_byte_end bigint,
    raw_text text,
    CONSTRAINT mirna_mrna_evidence_raw_ingest_status_check CHECK ((ingest_status = ANY (ARRAY['retained'::text, 'missing_identifier'::text, 'parse_quarantine'::text])))
)
WITH (autovacuum_enabled='true');

CREATE SEQUENCE public.evidence_source_file_file_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.evidence_source_file_file_id_seq OWNED BY public.evidence_source_file.file_id;

CREATE SEQUENCE public.interaction_pair_pair_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.interaction_pair_pair_id_seq OWNED BY public.interaction_pair.pair_id;

CREATE SEQUENCE public.mirna_mrna_evidence_raw_evidence_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.mirna_mrna_evidence_raw_evidence_id_seq OWNED BY public.mirna_mrna_evidence_raw.evidence_id;

CREATE TABLE public.release_axis (
    release_id text NOT NULL,
    circ_bsj_id bigint NOT NULL,
    mirna_id text NOT NULL,
    mrna_id text NOT NULL,
    species text NOT NULL,
    circ_evidence_records integer NOT NULL,
    distinct_isoform_count integer,
    null_isoform_records integer,
    evidence_observation_count integer NOT NULL,
    evidence_row_count integer NOT NULL,
    distinct_pmid_count integer NOT NULL,
    source_eligible text[] NOT NULL,
    selected_combination_count bigint DEFAULT 0 NOT NULL,
    selected_group_count integer DEFAULT 0 NOT NULL,
    evidence_classes text[] DEFAULT '{}'::text[] NOT NULL
);

CREATE TABLE public.release_bsj_cache (
    release_id text NOT NULL,
    bsj_id bigint NOT NULL,
    species text NOT NULL,
    axis_count bigint NOT NULL,
    distinct_mirna_count integer NOT NULL,
    distinct_mrna_count integer NOT NULL,
    circ_evidence_total bigint NOT NULL
);

CREATE TABLE public.release_pair_selected (
    release_id text NOT NULL,
    species text NOT NULL,
    mirna_symbol text NOT NULL,
    mrna_symbol text NOT NULL,
    eligible_evidence_rows integer NOT NULL,
    eligible_observation_count integer NOT NULL,
    review_evidence_rows integer NOT NULL,
    excluded_evidence_rows integer NOT NULL,
    distinct_pmid_count integer NOT NULL,
    source_all text[] NOT NULL,
    source_eligible text[] NOT NULL,
    selected_group_count integer DEFAULT 0 NOT NULL,
    evidence_classes text[] DEFAULT '{}'::text[] NOT NULL
);

CREATE TABLE public.release_relation (
    release_id text NOT NULL,
    species text NOT NULL,
    bsj_id bigint NOT NULL,
    gene text NOT NULL
);

CREATE TABLE public.resolved_record_decision (
    release_id text NOT NULL,
    evidence_id bigint NOT NULL,
    status text NOT NULL,
    reason_codes text[] NOT NULL,
    observation_ids text[] DEFAULT '{}'::text[] NOT NULL,
    partial_row boolean DEFAULT false NOT NULL,
    integrity_hold boolean DEFAULT false NOT NULL,
    CONSTRAINT resolved_record_decision_status_check CHECK ((status = ANY (ARRAY['eligible'::text, 'excluded'::text, 'review'::text])))
);

CREATE TABLE public.source_annotation_rule (
    rule_id integer NOT NULL,
    source text NOT NULL,
    assay_sym text NOT NULL,
    support_label_sym text NOT NULL,
    classes text[] NOT NULL,
    main_status text NOT NULL,
    restricted_status text NOT NULL,
    reason text NOT NULL,
    tokens jsonb NOT NULL,
    partial_row boolean NOT NULL
);

CREATE TABLE public.source_exception_member (
    rule_code text NOT NULL,
    evidence_id bigint NOT NULL,
    priority integer NOT NULL,
    status text NOT NULL,
    CONSTRAINT source_exception_member_status_check CHECK ((status = ANY (ARRAY['excluded'::text, 'review'::text])))
);

CREATE VIEW public.source_exception_resolved AS
    SELECT DISTINCT ON (evidence_id) evidence_id,
    rule_code,
    status
    FROM public.source_exception_member
    ORDER BY evidence_id, priority DESC, rule_code;

CREATE TABLE public.source_release_summary (
    release_id text NOT NULL,
    payload jsonb NOT NULL
);

ALTER TABLE ONLY catalog.circ_bsj_master ALTER COLUMN bsj_id SET DEFAULT nextval('catalog.circ_bsj_master_bsj_id_seq'::regclass);

ALTER TABLE ONLY catalog.circ_isoform_master ALTER COLUMN isoform_id SET DEFAULT nextval('catalog.circ_isoform_master_isoform_id_seq'::regclass);

ALTER TABLE ONLY catalog.controlled_vocab ALTER COLUMN vocab_id SET DEFAULT nextval('catalog.controlled_vocab_vocab_id_seq'::regclass);

ALTER TABLE ONLY catalog.interaction_pair ALTER COLUMN pair_id SET DEFAULT nextval('catalog.interaction_pair_pair_id_seq'::regclass);

ALTER TABLE ONLY catalog.publication_master ALTER COLUMN pub_id SET DEFAULT nextval('catalog.publication_master_pub_id_seq'::regclass);

ALTER TABLE ONLY catalog.source_registry ALTER COLUMN source_id SET DEFAULT nextval('catalog.source_registry_source_id_seq'::regclass);

ALTER TABLE ONLY public.evidence_source_file ALTER COLUMN file_id SET DEFAULT nextval('public.evidence_source_file_file_id_seq'::regclass);

ALTER TABLE ONLY public.interaction_pair ALTER COLUMN pair_id SET DEFAULT nextval('public.interaction_pair_pair_id_seq'::regclass);

ALTER TABLE ONLY public.mirna_mrna_evidence_raw ALTER COLUMN evidence_id SET DEFAULT nextval('public.mirna_mrna_evidence_raw_evidence_id_seq'::regclass);

ALTER TABLE ONLY catalog.circ_bsj_master
    ADD CONSTRAINT circ_bsj_master_circrna_id_key UNIQUE (circrna_id);

ALTER TABLE ONLY catalog.circ_bsj_master
    ADD CONSTRAINT circ_bsj_master_pkey PRIMARY KEY (bsj_id);

ALTER TABLE ONLY catalog.circ_isoform_master
    ADD CONSTRAINT circ_isoform_master_isoform_uid_key UNIQUE (isoform_uid);

ALTER TABLE ONLY catalog.circ_isoform_master
    ADD CONSTRAINT circ_isoform_master_pkey PRIMARY KEY (isoform_id);

ALTER TABLE ONLY catalog.circbase_atlas_xref
    ADD CONSTRAINT circbase_atlas_xref_pkey PRIMARY KEY (circbase_bsj_id, atlas_bsj_id);

ALTER TABLE ONLY catalog.controlled_vocab
    ADD CONSTRAINT controlled_vocab_category_term_key UNIQUE (category, term);

ALTER TABLE ONLY catalog.controlled_vocab
    ADD CONSTRAINT controlled_vocab_pkey PRIMARY KEY (vocab_id);

ALTER TABLE ONLY catalog.interaction_pair
    ADD CONSTRAINT interaction_pair_pkey PRIMARY KEY (pair_id);

ALTER TABLE ONLY catalog.publication_master
    ADD CONSTRAINT publication_master_pkey PRIMARY KEY (pub_id);

ALTER TABLE ONLY catalog.publication_master
    ADD CONSTRAINT publication_master_pmid_key UNIQUE (pmid);

ALTER TABLE ONLY catalog.source_registry
    ADD CONSTRAINT source_registry_pkey PRIMARY KEY (source_id);

ALTER TABLE ONLY public.analysis_release
    ADD CONSTRAINT analysis_release_pkey PRIMARY KEY (release_id);

ALTER TABLE ONLY public.circ_bsj_master
    ADD CONSTRAINT circ_bsj_master_circrna_id_key UNIQUE (circrna_id);

ALTER TABLE ONLY public.circ_bsj_master
    ADD CONSTRAINT circ_bsj_master_pkey PRIMARY KEY (bsj_id);

ALTER TABLE ONLY public.circ_mirna_profile
    ADD CONSTRAINT circ_mirna_profile_pkey PRIMARY KEY (species, bsj_id, partner_id);

ALTER TABLE ONLY public.evidence_source_file
    ADD CONSTRAINT evidence_source_file_pkey PRIMARY KEY (file_id);

ALTER TABLE ONLY public.evidence_source_file
    ADD CONSTRAINT evidence_source_file_source_species_order_key UNIQUE (source, species_file, load_order);

ALTER TABLE ONLY public.interaction_pair
    ADD CONSTRAINT interaction_pair_pkey PRIMARY KEY (pair_id);

ALTER TABLE ONLY public.mirna_mrna_evidence_raw
    ADD CONSTRAINT mirna_mrna_evidence_raw_file_id_raw_record_key UNIQUE (file_id, raw_record);

ALTER TABLE ONLY public.mirna_mrna_evidence_raw
    ADD CONSTRAINT mirna_mrna_evidence_raw_pkey PRIMARY KEY (evidence_id);

ALTER TABLE ONLY public.release_axis
    ADD CONSTRAINT release_axis_pkey PRIMARY KEY (release_id, circ_bsj_id, mirna_id, mrna_id);

ALTER TABLE ONLY public.release_bsj_cache
    ADD CONSTRAINT release_bsj_cache_pkey PRIMARY KEY (release_id, bsj_id);

ALTER TABLE ONLY public.release_pair_selected
    ADD CONSTRAINT release_pair_selected_pkey PRIMARY KEY (release_id, species, mirna_symbol, mrna_symbol);

ALTER TABLE ONLY public.release_relation
    ADD CONSTRAINT release_relation_pkey PRIMARY KEY (release_id, species, bsj_id, gene);

ALTER TABLE ONLY public.resolved_record_decision
    ADD CONSTRAINT resolved_record_decision_pkey PRIMARY KEY (release_id, evidence_id);

ALTER TABLE ONLY public.source_annotation_rule
    ADD CONSTRAINT source_annotation_rule_pkey PRIMARY KEY (rule_id);

ALTER TABLE ONLY public.source_annotation_rule
    ADD CONSTRAINT source_annotation_rule_source_assay_sym_support_label_sym_key UNIQUE (source, assay_sym, support_label_sym);

ALTER TABLE ONLY public.source_exception_member
    ADD CONSTRAINT source_exception_member_pkey PRIMARY KEY (rule_code, evidence_id);

ALTER TABLE ONLY public.source_release_summary
    ADD CONSTRAINT source_release_summary_pkey PRIMARY KEY (release_id);

CREATE INDEX idx_bsj_circrna_id_alt_trgm ON catalog.circ_bsj_master USING gin (circrna_id_alt public.gin_trgm_ops);

CREATE INDEX idx_bsj_circrna_id_trgm ON catalog.circ_bsj_master USING gin (circrna_id public.gin_trgm_ops);

CREATE INDEX idx_bsj_coords ON catalog.circ_bsj_master USING btree (chr, bsj_start, bsj_end, strand);

CREATE INDEX idx_bsj_gene ON catalog.circ_bsj_master USING btree (gene_symbol);

CREATE INDEX idx_bsj_gene_symbol_trgm ON catalog.circ_bsj_master USING gin (gene_symbol public.gin_trgm_ops);

CREATE INDEX idx_bsj_species ON catalog.circ_bsj_master USING btree (species);

CREATE INDEX idx_isoform_bsj ON catalog.circ_isoform_master USING btree (bsj_id);

CREATE INDEX idx_isoform_is_partial ON catalog.circ_isoform_master USING btree (is_partial);

CREATE INDEX idx_isoform_master_bsj_id ON catalog.circ_isoform_master USING btree (bsj_id);

CREATE INDEX idx_pair_bsj ON catalog.interaction_pair USING btree (bsj_id);

CREATE INDEX idx_pair_class ON catalog.interaction_pair USING btree (interaction_class);

CREATE INDEX idx_pair_evidence_bsj ON catalog.interaction_pair USING btree (evidence_class, bsj_id);

CREATE INDEX idx_pair_evidence_class ON catalog.interaction_pair USING btree (evidence_class);

CREATE INDEX idx_pair_isoform ON catalog.interaction_pair USING btree (isoform_id);

CREATE INDEX idx_pair_partner ON catalog.interaction_pair USING btree (partner_id);

CREATE INDEX idx_dset ON public.circ_mrna_chimeric_d USING btree (bsj_id, partner_symbol);

CREATE INDEX idx_evraw_file ON public.mirna_mrna_evidence_raw USING btree (file_id, ingest_status);

CREATE INDEX idx_evraw_grp ON public.mirna_mrna_evidence_raw USING btree (file_id, mirna_sym, gene_sym, pmid_norm);

CREATE INDEX idx_evraw_pairkey ON public.mirna_mrna_evidence_raw USING btree (mirna_raw, gene_raw, file_id);

CREATE INDEX idx_evraw_pmid ON public.mirna_mrna_evidence_raw USING btree (pmid_raw);

CREATE INDEX idx_evraw_sel ON public.mirna_mrna_evidence_raw USING btree (assay_sym, support_label_sym, confidence_sym);

CREATE INDEX idx_ip_fixture ON public.interaction_pair USING btree (partner_type, evidence_class, bsj_id);

CREATE INDEX idx_raxis_bsj ON public.release_axis USING btree (release_id, circ_bsj_id);

CREATE INDEX idx_rps_join ON public.release_pair_selected USING btree (release_id, mirna_symbol, species);

CREATE INDEX idx_rrd_status ON public.resolved_record_decision USING btree (release_id, status);

CREATE INDEX source_exception_eid ON public.source_exception_member USING btree (evidence_id, priority DESC);

ALTER TABLE ONLY catalog.circ_bsj_master
    ADD CONSTRAINT circ_bsj_master_source_id_fkey FOREIGN KEY (source_id) REFERENCES catalog.source_registry(source_id);

ALTER TABLE ONLY catalog.circ_isoform_master
    ADD CONSTRAINT circ_isoform_master_bsj_id_fkey FOREIGN KEY (bsj_id) REFERENCES catalog.circ_bsj_master(bsj_id);

ALTER TABLE ONLY catalog.circ_isoform_master
    ADD CONSTRAINT circ_isoform_master_source_id_fkey FOREIGN KEY (source_id) REFERENCES catalog.source_registry(source_id);

ALTER TABLE ONLY catalog.circbase_atlas_xref
    ADD CONSTRAINT circbase_atlas_xref_atlas_bsj_id_fkey FOREIGN KEY (atlas_bsj_id) REFERENCES catalog.circ_bsj_master(bsj_id);

ALTER TABLE ONLY catalog.circbase_atlas_xref
    ADD CONSTRAINT circbase_atlas_xref_circbase_bsj_id_fkey FOREIGN KEY (circbase_bsj_id) REFERENCES catalog.circ_bsj_master(bsj_id);

ALTER TABLE ONLY catalog.interaction_pair
    ADD CONSTRAINT interaction_pair_bsj_id_fkey FOREIGN KEY (bsj_id) REFERENCES catalog.circ_bsj_master(bsj_id);

ALTER TABLE ONLY catalog.interaction_pair
    ADD CONSTRAINT interaction_pair_isoform_id_fkey FOREIGN KEY (isoform_id) REFERENCES catalog.circ_isoform_master(isoform_id);

ALTER TABLE ONLY catalog.interaction_pair
    ADD CONSTRAINT interaction_pair_pub_id_fkey FOREIGN KEY (pub_id) REFERENCES catalog.publication_master(pub_id);

ALTER TABLE ONLY catalog.interaction_pair
    ADD CONSTRAINT interaction_pair_source_id_fkey FOREIGN KEY (source_id) REFERENCES catalog.source_registry(source_id);

ALTER TABLE ONLY catalog.publication_master
    ADD CONSTRAINT publication_master_source_id_fkey FOREIGN KEY (source_id) REFERENCES catalog.source_registry(source_id);

ALTER TABLE ONLY public.mirna_mrna_evidence_raw
    ADD CONSTRAINT mirna_mrna_evidence_raw_file_id_fkey FOREIGN KEY (file_id) REFERENCES public.evidence_source_file(file_id);

ALTER TABLE ONLY public.release_axis
    ADD CONSTRAINT release_axis_release_id_fkey FOREIGN KEY (release_id) REFERENCES public.analysis_release(release_id);

ALTER TABLE ONLY public.release_bsj_cache
    ADD CONSTRAINT release_bsj_cache_release_id_fkey FOREIGN KEY (release_id) REFERENCES public.analysis_release(release_id);

ALTER TABLE ONLY public.release_pair_selected
    ADD CONSTRAINT release_pair_selected_release_id_fkey FOREIGN KEY (release_id) REFERENCES public.analysis_release(release_id);

ALTER TABLE ONLY public.release_relation
    ADD CONSTRAINT release_relation_release_id_fkey FOREIGN KEY (release_id) REFERENCES public.analysis_release(release_id);

ALTER TABLE ONLY public.resolved_record_decision
    ADD CONSTRAINT resolved_record_decision_evidence_id_fkey FOREIGN KEY (evidence_id) REFERENCES public.mirna_mrna_evidence_raw(evidence_id);

ALTER TABLE ONLY public.resolved_record_decision
    ADD CONSTRAINT resolved_record_decision_release_id_fkey FOREIGN KEY (release_id) REFERENCES public.analysis_release(release_id);

ALTER TABLE ONLY public.source_exception_member
    ADD CONSTRAINT source_exception_member_evidence_id_fkey FOREIGN KEY (evidence_id) REFERENCES public.mirna_mrna_evidence_raw(evidence_id);

ALTER TABLE ONLY public.source_release_summary
    ADD CONSTRAINT source_release_summary_release_id_fkey FOREIGN KEY (release_id) REFERENCES public.analysis_release(release_id);

INSERT INTO catalog.controlled_vocab(vocab_id,category,term,definition,pmid_ref) VALUES ('1','evidence_class','chimeric_read_supported','Chimeric-read contact evidence; this does not establish a functional ceRNA mechanism.','38224550');
INSERT INTO catalog.controlled_vocab(vocab_id,category,term,definition,pmid_ref) VALUES ('2','evidence_class','ago_clip_supported','AGO occupancy supports the circRNA site; the particular miRNA identity is predicted, not necessarily directly observed.','19631497');
INSERT INTO catalog.controlled_vocab(vocab_id,category,term,definition,pmid_ref) VALUES ('3','evidence_class','rbp_clip_supported','Reserved vocabulary; not an allowed interaction_pair evidence class: rbp_clip_supported.','34850113');
INSERT INTO catalog.controlled_vocab(vocab_id,category,term,definition,pmid_ref) VALUES ('4','evidence_class','reporter_mutation_supported','Reserved vocabulary; not an allowed interaction_pair evidence class: reporter_mutation_supported.','39657038');
INSERT INTO catalog.controlled_vocab(vocab_id,category,term,definition,pmid_ref) VALUES ('5','evidence_class','perturbation_supported','Reserved vocabulary; not an allowed interaction_pair evidence class: perturbation_supported.','38224550');
INSERT INTO catalog.controlled_vocab(vocab_id,category,term,definition,pmid_ref) VALUES ('6','evidence_class','predicted_only','Computational sequence-based prediction without experimental support in this record.',NULL);
INSERT INTO catalog.controlled_vocab(vocab_id,category,term,definition,pmid_ref) VALUES ('7','mechanism_tag','stabilizes_target_mRNA','Vocabulary term; not an assertion of independently verified biological direction: stabilizes_target_mRNA.','34929128');
INSERT INTO catalog.controlled_vocab(vocab_id,category,term,definition,pmid_ref) VALUES ('8','mechanism_tag','destabilizes_target_mRNA','Vocabulary term; not an assertion of independently verified biological direction: destabilizes_target_mRNA.',NULL);
INSERT INTO catalog.controlled_vocab(vocab_id,category,term,definition,pmid_ref) VALUES ('9','mechanism_tag','enhances_translation','Vocabulary term; not an assertion of independently verified biological direction: enhances_translation.','39419032');
INSERT INTO catalog.controlled_vocab(vocab_id,category,term,definition,pmid_ref) VALUES ('10','mechanism_tag','represses_translation','Vocabulary term; not an assertion of independently verified biological direction: represses_translation.',NULL);
INSERT INTO catalog.controlled_vocab(vocab_id,category,term,definition,pmid_ref) VALUES ('11','mechanism_tag','induces_circNMD','Vocabulary term; not an assertion of independently verified biological direction: induces_circNMD.','39626647');
INSERT INTO catalog.controlled_vocab(vocab_id,category,term,definition,pmid_ref) VALUES ('12','mechanism_tag','rbp_assisted','Vocabulary term; not an assertion of independently verified biological direction: rbp_assisted.','40101325');
INSERT INTO catalog.controlled_vocab(vocab_id,category,term,definition,pmid_ref) VALUES ('13','mechanism_tag','mirna_independent','Vocabulary term; not an assertion of independently verified biological direction: mirna_independent.','34929128');
INSERT INTO catalog.controlled_vocab(vocab_id,category,term,definition,pmid_ref) VALUES ('14','mechanism_tag','mirna_sponge','Vocabulary term; not an assertion of independently verified biological direction: mirna_sponge.','36041471');
INSERT INTO catalog.controlled_vocab(vocab_id,category,term,definition,pmid_ref) VALUES ('15','mechanism_tag','target_directed_mirna_degradation','Vocabulary term; not an assertion of independently verified biological direction: target_directed_mirna_degradation.',NULL);
INSERT INTO catalog.controlled_vocab(vocab_id,category,term,definition,pmid_ref) VALUES ('16','interaction_class','circRNA_miRNA','Vocabulary term; not an assertion of independently verified biological direction: circRNA_miRNA.',NULL);
INSERT INTO catalog.controlled_vocab(vocab_id,category,term,definition,pmid_ref) VALUES ('17','interaction_class','circRNA_mRNA','Vocabulary term; not an assertion of independently verified biological direction: circRNA_mRNA.',NULL);
INSERT INTO catalog.controlled_vocab(vocab_id,category,term,definition,pmid_ref) VALUES ('18','interaction_class','circRNA_lncRNA','Vocabulary term; not an assertion of independently verified biological direction: circRNA_lncRNA.',NULL);
INSERT INTO catalog.controlled_vocab(vocab_id,category,term,definition,pmid_ref) VALUES ('19','triplet_class','positive_ceRNA_regulation','Vocabulary term; not an assertion of independently verified biological direction: positive_ceRNA_regulation.','36041471');
INSERT INTO catalog.controlled_vocab(vocab_id,category,term,definition,pmid_ref) VALUES ('20','triplet_class','negative_ceRNA_regulation','Vocabulary term; not an assertion of independently verified biological direction: negative_ceRNA_regulation.',NULL);
SELECT pg_catalog.setval('catalog.controlled_vocab_vocab_id_seq',20,true);

-- Source biotype is a separate dimension from circRNA evidence_class.

CREATE TABLE catalog.contact_source_annotation (
    source_key text NOT NULL,
    ordinal0 bigint NOT NULL CHECK (ordinal0 >= 0),
    bsj_id integer NOT NULL REFERENCES catalog.circ_bsj_master(bsj_id),
    species text NOT NULL,
    source_accession text NOT NULL,
    gene_symbol text NOT NULL,
    raw_biotype text NOT NULL,
    normalized_biotype text NOT NULL,
    biotype_category text NOT NULL CHECK (biotype_category IN ('protein_coding','lncRNA','miRNA','other_non_coding','unresolved')),
    include_A boolean NOT NULL,
    include_B boolean NOT NULL,
    binding_region text NOT NULL,
    PRIMARY KEY (source_key,ordinal0)
);

-- Unresolved original coordinates are retained explicitly, not certified by a reload.

CREATE TABLE catalog.mapping_status (
    bsj_id integer NOT NULL REFERENCES catalog.circ_bsj_master(bsj_id),
    source_accession text NOT NULL,
    status text NOT NULL CHECK (status IN ('unresolved')),
    reason text NOT NULL,
    source_snapshot_key text NOT NULL,
    PRIMARY KEY (bsj_id,source_accession)
);

-- Explicit historical source identities absent from the source BED; not new liftover calls.

CREATE TABLE catalog.historical_accession_mapping (
    species text NOT NULL,
    source_accession text NOT NULL,
    bsj_id integer NOT NULL REFERENCES catalog.circ_bsj_master(bsj_id),
    source_snapshot_key text NOT NULL,
    PRIMARY KEY (species,source_accession)
);

-- A source annotation belongs to exactly one retained contact record.
ALTER TABLE catalog.contact_source_annotation ADD COLUMN pair_id bigint UNIQUE REFERENCES catalog.interaction_pair(pair_id);
CREATE INDEX contact_annotation_bsj ON catalog.contact_source_annotation(bsj_id);
-- Multiple destinations remain representable so the resolver can reject ambiguity.

CREATE TABLE catalog.bsj_alias (
    species text NOT NULL, assembly text NOT NULL, alias text NOT NULL,
    bsj_id integer NOT NULL REFERENCES catalog.circ_bsj_master(bsj_id),
    alias_kind text NOT NULL CHECK(alias_kind IN ('primary','display_alt','source_accession','historical','unresolved','exact_reassignment','legacy_numeric')),
    source_key text NOT NULL, basis text NOT NULL,
    PRIMARY KEY(species,assembly,alias,bsj_id,alias_kind)
);
CREATE INDEX bsj_alias_exact ON catalog.bsj_alias(alias);
CREATE INDEX bsj_alias_parent ON catalog.bsj_alias(bsj_id);
CREATE INDEX bsj_alias_search ON catalog.bsj_alias USING gin(alias public.gin_trgm_ops);

CREATE TABLE catalog.candidate_metadata (
    singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton), payload jsonb NOT NULL
);

-- Source row keys identify annotations by source and ordinal.

CREATE TABLE catalog.fl_completion_isoform (
    source_key text NOT NULL, ordinal0 bigint NOT NULL,
    isoform_id integer NOT NULL REFERENCES catalog.circ_isoform_master,
    raw_fields jsonb NOT NULL, PRIMARY KEY(source_key,ordinal0));

CREATE TABLE catalog.fl_completion_site (
    source_key text NOT NULL, ordinal0 bigint NOT NULL,
    pair_id integer NOT NULL REFERENCES catalog.interaction_pair,
    raw_fields jsonb NOT NULL, PRIMARY KEY(source_key,ordinal0));

-- The web interface uses the same selected records as candidate-axis construction.
CREATE VIEW public.web_eligible_evidence AS
SELECT d.release_id, r.evidence_id, f.species_file AS species,
       r.mirna_sym AS mirna_id, r.gene_sym AS mrna_id, f.source, s.classes
FROM public.resolved_record_decision d
JOIN public.mirna_mrna_evidence_raw r USING(evidence_id)
JOIN public.evidence_source_file f USING(file_id)
JOIN public.source_annotation_rule s ON s.source=f.source
    AND s.assay_sym=r.assay_sym AND s.support_label_sym=r.support_label_sym
WHERE d.status='eligible';
