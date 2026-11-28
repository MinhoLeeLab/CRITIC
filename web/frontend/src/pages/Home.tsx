import { Link } from "react-router-dom";
import { useHomeData, n, contactLabel } from "../features/home/useHomeData";
import SearchBox from "../features/home/SearchBox";
import s from "../features/home/Home.module.css";
export default function Home() {
  const h = useHomeData(),
    b = h.stats.base.data,
    v = h.stats.verified.data;
  const evidence = (key: string) =>
    b
      ? b.evidence_breakdown
          .filter((x) => x.evidence_class === key)
          .reduce((sum, x) => sum + x.n, 0)
      : undefined;
  const percent = (value: number | undefined) =>
    value != null && b?.interaction_total
      ? ((100 * value) / b.interaction_total).toFixed(1) + "%"
      : "—";
  return (
    <div className={`${s.page} ${s.layout0}`}>
      {h.stats.base.error && <p role="alert">Catalog summary unavailable.</p>}

      <section className={s.layout1}>
        <div className={s.layout2}>
          <h1 className={s.layout3}>
            <span className={s.layout4}>CRITIC</span>
            <span className={s.layout5}>
              <span className={s.layout6}>C</span>ircular{" "}
              <span className={s.layout6}>R</span>NA{" "}
              <span className={s.layout6}>I</span>nteraction and{" "}
              <span className={s.layout6}>T</span>ranscript{" "}
              <span className={s.layout6}>I</span>soform{" "}
              <span className={s.layout6}>C</span>atalog
            </span>
          </h1>
          <p className={s.layout7}>
            Integrates circRNA isoform structures, reconstructed mature
            sequences and interaction evidence for human and mouse, linked
            through a common back-splice junction (BSJ) identity.
          </p>
          <SearchBox />
        </div>
      </section>
      <section
        className={s.layout8}
        aria-label="Entry preview"
        ref={h.preview.ref}
      >
        <div className={s.layout9}>
          <div className={s.layout10}>
            <span className={s.layout11}>Search</span>
            <span className={s.layout12} aria-hidden="true">
              /
            </span>
            <span className={s.layout11}>BARD1</span>
            <span className={s.layout12} aria-hidden="true">
              /
            </span>
            <span className={s.layout13}>hsa-BARD1_0004</span>
          </div>
          <div className={s.layout14}>
            <svg
              className={s.layout15}
              width="60"
              height="60"
              viewBox="0 0 76 76"
              aria-hidden="true"
            >
              <circle
                cx="38"
                cy="38"
                r="28"
                fill="none"
                stroke="#E6E8EC"
                strokeWidth="10"
              />
              <circle
                cx="38"
                cy="38"
                r="28"
                fill="none"
                stroke="#2457F5"
                strokeWidth="10"
                strokeDasharray="44 6 30 6 52 6 26 6"
                transform="rotate(-84 38 38)"
              />
              <path d="M38 4 L38 18" stroke="#14171F" strokeWidth="2.5" />
            </svg>
            <div className={s.layout16}>
              <span className={s.layout17}>hsa-BARD1_0004</span>
              <span className={s.layout18}>
                Human · GRCh38 · − strand · host gene{" "}
                <strong className={s.layout19}>BARD1</strong> ·{" "}
                <span className={s.layout20}>
                  {h.bard
                    ? `${h.bard.chr}:${n(h.bard.bsj_start)}–${n(h.bard.bsj_end)}`
                    : "—"}
                </span>{" "}
                · circBase <span className={s.layout20}>hsa_circ_0058051</span>
              </span>
            </div>
          </div>
          <div className={s.layout21}>
            <div className={s.layout22}>
              <span className={s.layout23}>{n(h.bard?.isoform_count)}</span>
              <span className={s.layout18}>isoform records</span>
            </div>
            <div className={s.layout22}>
              <span className={s.layout23}>{n(h.bard?.interaction_count)}</span>
              <span className={s.layout18}>interaction records</span>
            </div>
            <div className={s.layout22}>
              <span className={s.layout23}>{n(h.bard?.cerna_axis_count)}</span>
              <span className={s.layout18}>candidate ceRNA axes</span>
            </div>
            <div className={s.layout22}>
              <span className={s.layout23}>{n(h.overlap?.total)}</span>
              <span className={s.layout18}>
                axes overlapping the contact graph
              </span>
            </div>
          </div>
          <div className={s.layout24}>
            <Link
              className={s.layout25}
              to="/circrna/hsa-BARD1_0004?tab=isoforms"
            >
              Full-length isoforms
            </Link>
            <Link
              className={s.layout25}
              to="/circrna/hsa-BARD1_0004?tab=interactions"
            >
              Interactions
            </Link>
            <Link className={s.layout25} to="/circrna/hsa-BARD1_0004?tab=axes">
              Candidate ceRNA axes
            </Link>
            <Link
              className={s.layout25}
              to="/circrna/hsa-BARD1_0004?tab=axes&overlap=protein-coding"
            >
              Contact overlap
            </Link>
          </div>
        </div>
      </section>
      <section className={s.layout26} aria-labelledby="content">
        <div className={s.layout27}>
          <div className={s.layout28}>
            <h2 className={s.layout29} id="content">
              Database content
            </h2>
            <Link className={s.layout30} to="/statistics">
              All statistics →
            </Link>
          </div>
          <div className={s.layout31}>
            <div className={s.layout32}>
              <span className={s.layout33}>{n(b?.bsj_total)}</span>
              <span className={s.layout34}>BSJ entries</span>
              <span className={s.layout35}>
                {n(
                  b?.species_breakdown.find((x) => x.species === "Homo sapiens")
                    ?.n,
                )}{" "}
                human ·{" "}
                {n(
                  b?.species_breakdown.find((x) => x.species === "Mus musculus")
                    ?.n,
                )}{" "}
                mouse
              </span>
            </div>
            <div className={s.layout32}>
              <span className={s.layout33}>{n(b?.isoform_total)}</span>
              <span className={s.layout34}>Full-length isoform records</span>
              <span className={s.layout35}>
                linked to {n(v?.metrics["coverage.with_isoforms"]?.value)} BSJs
              </span>
            </div>
            <div className={s.layout32}>
              <span className={s.layout33}>{n(b?.interaction_total)}</span>
              <span className={s.layout34}>Interaction records</span>
              <span className={s.layout35}>in three evidence classes</span>
            </div>
            <div className={s.layout32}>
              <span className={s.layout33}>{n(b?.axis_total)}</span>
              <span className={s.layout34}>Candidate ceRNA axes</span>
              <span className={s.layout35}>BSJ–miRNA–target combinations</span>
            </div>
          </div>
        </div>
      </section>
      <section className={s.layout36} aria-labelledby="features">
        <div className={s.layout37}>
          <h2 className={s.layout29} id="features">
            Main features
          </h2>
          <p className={s.layout38}>
            Each feature is available from the circRNA entry page.
          </p>
        </div>
      </section>
      <section className={s.layout39} aria-labelledby="f1">
        <div className={s.layout40}>
          <div className={s.layout41}>
            <span className={s.layout42}>01</span>
            <h3 className={s.layout43} id="f1">
              Isoform structures and mature sequences
            </h3>
            <p className={s.layout44}>
              A BSJ is defined by species, assembly, chromosome, endpoints and
              strand. circAtlas and circBase identifiers resolve to it, and
              FL-circAS isoform models are linked to it with length, detection
              technology, source tissue or cell line, and the reconstructed
              mature sequence.
            </p>
            <ul className={s.layout45}>
              <li>Aliases and unresolved mappings keep their provenance</li>
              <li>
                Mature sequences 5′→3′, from back-splice acceptor to donor
              </li>
              <li>
                Multi-record FASTA per circRNA; sequences under 200 nt flagged
              </li>
            </ul>
          </div>
          <div className={s.layout46}>
            <div className={s.layout47}>
              <span className={s.layout48}>Full-length isoforms</span>
              <span className={s.layout11}>illustrative exon layout</span>
            </div>
            <div className={s.layout49}>
              <div className={s.layout50}>
                <span className={s.layout51}></span>
                <div className={s.layout52}>
                  <span className={s.layout53}>E1</span>
                  <span className={s.layout54}>E2</span>
                  <span className={s.layout55}>E3</span>
                  <span className={s.layout56}>E4</span>
                </div>
              </div>
              <div className={s.layout50}>
                <span className={s.layout57}>Isoform A</span>
                <div className={s.layout58}>
                  <div className={s.layout59}></div>
                  <div className={s.layout60}></div>
                  <div className={s.layout61}></div>
                  <div className={s.layout62}></div>
                  <div className={s.layout63}></div>
                </div>
              </div>
              <div className={s.layout50}>
                <span className={s.layout57}>Isoform B</span>
                <div className={s.layout58}>
                  <div className={s.layout59}></div>
                  <div className={s.layout60}></div>
                  <div className={s.layout62}></div>
                  <div className={s.layout63}></div>
                </div>
              </div>
              <div className={s.layout50}>
                <span className={s.layout57}>Isoform C</span>
                <div className={s.layout58}>
                  <div className={s.layout59}></div>
                  <div className={s.layout60}></div>
                  <div className={s.layout61}></div>
                  <div className={s.layout63}></div>
                </div>
              </div>
            </div>
            <div className={s.layout64}>
              <table className={s.layout65}>
                <thead>
                  <tr className={s.layout66}>
                    <th className={s.layout67} scope="col">
                      Isoform
                    </th>
                    <th className={s.layout67} scope="col">
                      Exon composition
                    </th>
                    <th className={s.layout67} scope="col">
                      Back-splice
                    </th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td className={s.layout68}>A</td>
                    <td className={s.layout68}>E1 · E2 · E3 · E4</td>
                    <td className={s.layout68}>E4 → E1</td>
                  </tr>
                  <tr>
                    <td className={s.layout68}>B</td>
                    <td className={s.layout68}>
                      E1 · E3 · E4{" "}
                      <span className={s.layout69}>(E2 skipped)</span>
                    </td>
                    <td className={s.layout68}>E4 → E1</td>
                  </tr>
                  <tr>
                    <td className={s.layout68}>C</td>
                    <td className={s.layout68}>
                      E1 · E2 · E4{" "}
                      <span className={s.layout69}>(E3 skipped)</span>
                    </td>
                    <td className={s.layout68}>E4 → E1</td>
                  </tr>
                </tbody>
              </table>
              <p className={s.layout70}>
                All three isoforms share one BSJ (E4 donor joined to E1
                acceptor) and differ in internal exon composition. Each has its
                own mature sequence.
              </p>
            </div>
          </div>
        </div>
      </section>
      <section className={s.layout71} aria-labelledby="f2">
        <div className={s.layout72}>
          <div className={s.layout73}>
            <div className={s.layout41}>
              <span className={s.layout42}>02</span>
              <h3 className={s.layout43} id="f2">
                Interaction evidence classes
              </h3>
            </div>
            <p className={s.layout74}>
              Each interaction record is assigned one of three evidence classes.
              The classes are stored separately and are not combined into a
              score. miRNA–target assay type and target biotype are stored as
              separate fields.
            </p>
          </div>
          <div className={s.layout75}>
            <div className={s.layout76}>
              <span className={s.layout77}>Predicted-only</span>
              <span className={s.layout78}>
                {n(evidence("predicted_only"))}
              </span>
              <span className={s.layout79}>
                {percent(evidence("predicted_only"))} of records
              </span>
              <p className={s.layout80}>
                Sequence complementarity between a miRNA and a circRNA isoform.
                Not used for candidate-network construction.
              </p>
              <span className={s.layout81}>
                Used in candidate ceRNA axes: <strong>No</strong>
              </span>
            </div>
            <div className={s.layout82}>
              <span className={s.layout77}>AGO-CLIP-supported</span>
              <span className={s.layout78}>
                {n(evidence("ago_clip_supported"))}
              </span>
              <span className={s.layout79}>
                {percent(evidence("ago_clip_supported"))} of records
              </span>
              <p className={s.layout80}>
                A predicted site overlapping AGO-CLIP signal. Supports AGO
                occupancy; the miRNA identity is assigned by sequence
                prediction.
              </p>
              <span className={s.layout81}>
                Used in candidate ceRNA axes: <strong>Yes</strong>
              </span>
            </div>
            <div className={s.layout83}>
              <span className={s.layout77}>Chimeric-read-supported</span>
              <span className={s.layout78}>
                {n(evidence("chimeric_read_supported"))}
              </span>
              <span className={s.layout79}>
                {n(v?.metrics["contact.bsj_supported_records"]?.value)}{" "}
                BSJ-supported ·{" "}
                {n(v?.metrics["contact.non_bsj_records"]?.value)} non-BSJ
              </span>
              <p className={s.layout80}>
                Proximity-ligation reads joining circRNA and partner RNA.
                BSJ-spanning reads support circular-transcript attribution;
                non-BSJ reads cannot distinguish circular from overlapping
                linear transcripts.
              </p>
              <span className={s.layout81}>
                Used in candidate ceRNA axes:{" "}
                <strong>No (overlap analysis)</strong>
              </span>
            </div>
          </div>
        </div>
      </section>
      <section className={s.layout71} aria-labelledby="f3" ref={h.feature3.ref}>
        <div className={s.layout40}>
          <div className={s.layout41}>
            <span className={s.layout42}>03</span>
            <h3 className={s.layout43} id="f3">
              Candidate ceRNA axes filtered by assay type
            </h3>
            <p className={s.layout44}>
              Candidate BSJ–miRNA–target axes join AGO-CLIP-supported
              circRNA–miRNA records to miRNA–target records from miRTarBase 2025
              and TarBase v9. Axes can be filtered by assay type and source;
              support is reported separately for the circRNA–miRNA and
              miRNA–target components.
            </p>
            <p className={s.layout84}>
              Candidate axes do not establish a ceRNA mechanism.
            </p>
            <Link
              className={s.layout85}
              to="/circrna/hsa_circ_0001946?tab=axes"
            >
              Example entry →
            </Link>
          </div>
          <div className={s.layout86}>
            <div className={s.layout87}>
              <span className={s.layout88}>ASSAY TYPE</span>
              <span className={s.layout89}>
                <span className={s.layout90}></span>Reporter
              </span>
              <span className={s.layout89}>
                <span className={s.layout90}></span>Target RNA
              </span>
              <span className={s.layout89}>
                <span className={s.layout90}></span>Target protein
              </span>
              <span className={s.layout89}>
                <span className={s.layout91}></span>Expression profiling
              </span>
              <span className={s.layout92}>OPTION</span>
              <span className={s.layout89}>
                <span className={s.layout93}></span>Evidence beyond profiling
              </span>
              <span className={s.layout92}>SOURCE</span>
              <span>miRTarBase 2025 · TarBase v9</span>
            </div>
            <div className={s.layout94}>
              <div className={s.layout95}>
                <span>ciRS-7</span>
                <span className={s.layout12} aria-hidden="true">
                  →
                </span>
                <span>hsa-miR-7-5p</span>
                <span className={s.layout12} aria-hidden="true">
                  →
                </span>
                <span>EGFR</span>
              </div>
              <div className={s.layout96}>
                <div className={s.layout97}>
                  <span className={s.layout98}>circRNA–miRNA</span>
                  <span className={s.layout99}>
                    {n(h.egfr?.unique_isoform_count)}
                  </span>
                  <span className={s.layout100}>distinct isoform models</span>
                </div>
                <div className={s.layout101}>
                  <span className={s.layout98}>miRNA–target</span>
                  <span className={s.layout99}>
                    {n(h.egfr?.distinct_pmid_count)}
                  </span>
                  <span className={s.layout100}>distinct PubMed IDs</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>
      <section className={s.layout71} aria-labelledby="f4" ref={h.feature4.ref}>
        <div className={s.layout40}>
          <div className={s.layout41}>
            <span className={s.layout42}>04</span>
            <h3 className={s.layout43} id="f4">
              Overlap with chimeric-contact records
            </h3>
            <p className={s.layout44}>
              Candidate axes can be restricted to targets that also have
              chimeric-contact records with source-annotated protein-coding
              targets, or to BSJ-supported contacts only. Contact records are
              from CircTarget (RIC-seq, KARR-seq, PARIS, SPLASH and LIGR-seq).
            </p>
            <p className={s.layout102}>
              Shared targets indicate overlap within the database; the
              underlying records may come from different samples and studies.
            </p>
          </div>
          <div className={s.layout103}>
            <div className={s.layout104}>
              <span className={s.layout105}>hsa-BARD1_0004</span>
              <span className={s.layout100}>
                {n(h.overlap?.total)} axes overlap the protein-coding contact
                graph · {n(h.overlap?.relation_total)} targets
              </span>
            </div>
            <div className={s.layout106}>
              <table className={s.layout107}>
                <thead>
                  <tr className={s.layout66}>
                    <th className={s.layout108} scope="col">
                      Target
                    </th>
                    <th className={s.layout108} scope="col">
                      Chimeric contact
                    </th>
                    <th className={s.layout108} scope="col">
                      Candidate axes
                    </th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td className={s.layout109}>BCL2</td>
                    <td className={s.layout110}>{contactLabel(h.bcl2)}</td>
                    <td className={s.layout111}>
                      {n(h.bcl2?.total)}
                      {h.bcl2 && h.bcl2.results.length === h.bcl2.total && (
                        <>
                          {" "}
                          ·{" "}
                          {h.bcl2.results.map((x, i) => (
                            <span className={s.mirnaName} key={x.mirna_id}>
                              {i > 0 ? ", " : ""}
                              {x.mirna_id}
                            </span>
                          ))}
                        </>
                      )}
                    </td>
                  </tr>
                  {h.myh9Absent && (
                    <tr>
                      <td className={s.layout109}>MYH9</td>
                      <td className={s.layout110}>contact records</td>
                      <td className={s.layout112}>none in this release</td>
                    </tr>
                  )}
                  {h.xrcc5Absent && (
                    <tr>
                      <td className={s.layout109}>XRCC5</td>
                      <td className={s.layout110}>contact records</td>
                      <td className={s.layout112}>none in this release</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </section>
      <section className={s.layout8} aria-labelledby="f5">
        <div className={s.layout113}>
          <div className={s.layout41}>
            <span className={s.layout42}>05</span>
            <h3 className={s.layout43} id="f5">
              TSV and FASTA export
            </h3>
            <p className={s.layout44}>
              Catalog annotations, interaction records, candidate axes and
              miRNA–target evidence are available as TSV. Candidate-axis exports
              record the applied filters, the release and the counting unit.
              Stored isoform sequences are available as multi-record FASTA for
              each circRNA.
            </p>
            <Link className={s.layout85} to="/download">
              Download page →
            </Link>
          </div>
          <div className={s.layout103}>
            <div className={s.layout114}>
              <div className={s.layout115}>
                <span className={s.layout116}>TSV</span>
                <span className={s.layout117}>Catalog annotations</span>
                <span className={s.layout118}></span>
              </div>
              <div className={s.layout115}>
                <span className={s.layout116}>TSV</span>
                <span className={s.layout117}>circRNA interactions</span>
                <span className={s.layout118}></span>
              </div>
              <div className={s.layout115}>
                <span className={s.layout116}>TSV</span>
                <span className={s.layout117}>Candidate ceRNA axes</span>
                <span className={s.layout118}>filters recorded in header</span>
              </div>
              <div className={s.layout115}>
                <span className={s.layout116}>TSV</span>
                <span className={s.layout117}>miRNA–target evidence</span>
                <span className={s.layout118}></span>
              </div>
              <div className={s.layout115}>
                <span className={s.layout116}>FASTA</span>
                <span className={s.layout117}>Isoform sequences</span>
                <span className={s.layout118}>per circRNA</span>
              </div>
            </div>
          </div>
        </div>
      </section>
      <section className={s.layout119} aria-labelledby="how">
        <div className={s.layout120}>
          <h2 className={s.layout121} id="how">
            How to use CRITIC
          </h2>
          <div className={s.layout75}>
            <div className={s.layout122}>
              <span className={s.layout42}>1</span>
              <span className={s.layout123}>Search</span>
              <p className={s.layout124}>
                Type a circAtlas or circBase ID, a gene symbol or a
                genomic-location prefix. Aliases resolve to one BSJ; unresolved
                mappings are shown with their status.
              </p>
            </div>
            <div className={s.layout122}>
              <span className={s.layout42}>2</span>
              <span className={s.layout123}>Inspect</span>
              <p className={s.layout124}>
                The entry page lists isoforms and sequences, interaction records
                by evidence class, candidate ceRNA axes with per-component
                support, and contact overlap.
              </p>
            </div>
            <div className={s.layout122}>
              <span className={s.layout42}>3</span>
              <span className={s.layout123}>Export</span>
              <p className={s.layout124}>
                Download filtered TSV exports from the Download page, or isoform
                sequences as FASTA from an entry page.
              </p>
            </div>
          </div>
        </div>
      </section>
      <section className={s.layout125} aria-labelledby="sections">
        <div className={s.layout126}>
          <h2 className={s.layout121} id="sections">
            Sections
          </h2>
          <div className={s.layout127}>
            <Link className={s.layout128} to="/search">
              <span className={s.layout129}>Search</span>
              <span className={s.layout130}>
                Search by circRNA identifier, alias, gene symbol or
                genomic-location prefix. Filter results by species, evidence
                class and annotation coverage.
              </span>
              <span className={s.layout131}>→</span>
            </Link>
            <Link className={s.layout128} to="/statistics">
              <span className={s.layout129}>Statistics</span>
              <span className={s.layout130}>
                Catalog size, annotation coverage, evidence-class counts and the
                convergence analysis.
              </span>
              <span className={s.layout131}>→</span>
            </Link>
            <Link className={s.layout128} to="/download">
              <span className={s.layout129}>Download</span>
              <span className={s.layout130}>
                Filtered TSV exports and per-circRNA FASTA.
              </span>
              <span className={s.layout131}>→</span>
            </Link>
            <Link className={s.layout128} to="/about">
              <span className={s.layout129}>About</span>
              <span className={s.layout130}>
                Overview, evidence types, data sources and citation.
              </span>
              <span className={s.layout131}>→</span>
            </Link>
          </div>
        </div>
      </section>
      <section
        className={s.layout132}
        aria-labelledby="cases"
        ref={h.cases.ref}
      >
        <div className={s.layout126}>
          <div className={s.layout133}>
            <h2 className={s.layout121} id="cases">
              Case studies
            </h2>
            <span className={s.layout134}>
              Examples of linked retrieval
            </span>
          </div>
          <div className={s.layout135}>
            <div className={s.layout136}>
              <div className={s.layout137}>
                <span className={s.layout138}>ciRS-7</span>
                <span className={s.layout79}>
                  hsa-CDR1_0001 · hsa_circ_0001946
                </span>
              </div>
              <p className={s.layout139}>
                A circRNA with an experimentally characterized interaction with
                miR-7. For the ciRS-7–hsa-miR-7-5p–EGFR candidate axis, support
                is reported separately as {n(h.egfr?.unique_isoform_count)}{" "}
                isoform models and {n(h.egfr?.distinct_pmid_count)} PubMed IDs.
              </p>
              <div className={s.layout140}>
                <div className={s.layout114}>
                  <span className={s.layout141}>{n(h.cdr?.isoform_count)}</span>
                  <span className={s.layout142}>isoform records</span>
                </div>
                <div className={s.layout114}>
                  <span className={s.layout141}>
                    {n(h.cdr?.interaction_count)}
                  </span>
                  <span className={s.layout142}>interaction records</span>
                </div>
                <div className={s.layout114}>
                  <span className={s.layout141}>
                    {n(h.cdr?.cerna_axis_count)}
                  </span>
                  <span className={s.layout142}>candidate axes</span>
                </div>
              </div>
              <Link
                className={s.layout143}
                to="/circrna/hsa_circ_0001946?tab=axes"
              >
                Open entry →
              </Link>
            </div>
            <div className={s.layout136}>
              <div className={s.layout137}>
                <span className={s.layout138}>hsa-BARD1_0004</span>
                <span className={s.layout79}>
                  hsa_circ_0058051 · chr2, minus strand
                </span>
              </div>
              <p className={s.layout139}>
                Structural annotations and candidate axes shown with
                chimeric-contact records.{" "}
                {h.bcl2
                  ? `BCL2 has ${contactLabel(h.bcl2)} and ${n(h.bcl2.total)} candidate axes.`
                  : ""}{" "}
                {h.myh9Absent && h.xrcc5Absent
                  ? "MYH9 and XRCC5 have contact records but no candidate axes in this release."
                  : ""}
              </p>
              <div className={s.layout140}>
                <div className={s.layout114}>
                  <span className={s.layout141}>
                    {n(h.bard?.isoform_count)}
                  </span>
                  <span className={s.layout142}>isoform records</span>
                </div>
                <div className={s.layout114}>
                  <span className={s.layout141}>
                    {n(h.bard?.interaction_count)}
                  </span>
                  <span className={s.layout142}>interaction records</span>
                </div>
                <div className={s.layout114}>
                  <span className={s.layout141}>
                    {n(h.bard?.cerna_axis_count)}
                  </span>
                  <span className={s.layout142}>candidate axes</span>
                </div>
              </div>
              <Link
                className={s.layout143}
                to="/circrna/hsa-BARD1_0004?tab=axes"
              >
                Open entry →
              </Link>
            </div>
          </div>
        </div>
      </section>
      <section className={s.layout132} aria-labelledby="sources">
        <div className={s.layout126}>
          <div className={s.layout144}>
            <h2 className={s.layout121} id="sources">
              Data sources
            </h2>
            <Link className={s.layout145} to="/about#data-sources">
              Integration details →
            </Link>
          </div>
          <div className={s.layout146}>
            <div className={s.layout147}>
              <span className={s.layout148}>circAtlas 3.0</span>
              <span className={s.layout100}>Human and mouse BSJ catalog</span>
            </div>
            <div className={s.layout147}>
              <span className={s.layout148}>circBase</span>
              <span className={s.layout100}>
                Identifiers and spliced references
              </span>
            </div>
            <div className={s.layout147}>
              <span className={s.layout148}>FL-circAS</span>
              <span className={s.layout100}>
                Isoforms and circRNA–miRNA sites
              </span>
            </div>
            <div className={s.layout147}>
              <span className={s.layout148}>CircTarget</span>
              <span className={s.layout100}>Chimeric-read contacts</span>
            </div>
            <div className={s.layout147}>
              <span className={s.layout148}>miRTarBase 2025</span>
              <span className={s.layout100}>miRNA–target evidence</span>
            </div>
            <div className={s.layout147}>
              <span className={s.layout148}>TarBase v9</span>
              <span className={s.layout100}>miRNA–target evidence</span>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
