import { useEffect } from "react";
import { useLocation } from "react-router-dom";
import s from "../features/about/About.module.css";
export default function About() {
  const { hash } = useLocation();
  useEffect(() => {
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView();
  }, [hash]);
  return (
    <div className={`${s.page} ${s.layout0}`}>
      <section className={s.layout1}>
        <div className={s.layout2}>
          <span className={s.layout3}>About CRITIC</span>
          <h1 className={s.layout4}>
            Circular RNA Interaction and Transcript Isoform Catalog
          </h1>
          <p className={s.layout5}>
            An integrative resource that links circRNA isoform structures,
            reconstructed mature sequences, chimeric contacts and
            assay-filterable candidate ceRNA relationships through one
            back-splice junction identity, for human and mouse.
          </p>
        </div>
      </section>
      <div className={s.layout6}>
        <nav className={s.layout7} aria-label="On this page">
          <span className={s.layout8}>On this page</span>
          <a className={s.layout9} href="#overview">
            Overview
          </a>
          <a className={s.layout10} href="#evidence-types">
            Evidence types
          </a>
          <a className={s.layout10} href="#data-sources">
            Data sources
          </a>
          <a className={s.layout10} href="#faq">
            FAQ
          </a>
          <a className={s.layout10} href="#contact">
            Team &amp; contact
          </a>
          <a className={s.layout10} href="#cite">
            How to cite
          </a>
        </nav>
        <div className={s.layout11}>
          <section className={s.layout12} id="overview">
            <h2 className={s.layout13}>Overview</h2>
            <p className={s.layout14}>
              A single BSJ can correspond to several full-length circRNA
              isoforms, and interaction evidence ranges from sequence prediction
              to physical proximity. CRITIC keeps these evidence types explicit
              and joins them on one BSJ identity, so structure, interaction
              records and candidate ceRNA axes for the same circRNA can be
              examined in one workflow.
            </p>
          </section>
          <section className={s.layout12} id="evidence-types">
            <h2 className={s.layout13}>Evidence types</h2>
            <p className={s.layout14}>
              CRITIC holds three kinds of relationship, each with its own
              evidence types. Evidence types are shown separately and are not
              combined into a score.
            </p>
            <div className={s.layout18}>
              <div className={s.layout19}>
                <span className={s.layout20}>circRNA – miRNA</span>
                <span className={s.layout21}>Source: FL-circAS</span>
                <div className={s.layout22}>
                  <span className={s.layout23}></span>
                  <div className={s.layout24}>
                    <span className={s.layout25}>Predicted-only</span>
                    <span className={s.layout26}>
                      Sequence-based prediction of a miRNA site on a circRNA
                      isoform.
                    </span>
                  </div>
                </div>
                <div className={s.layout22}>
                  <span className={s.layout27}></span>
                  <div className={s.layout24}>
                    <span className={s.layout25}>AGO-CLIP-supported</span>
                    <span className={s.layout26}>
                      A predicted site overlapping AGO-CLIP signal. AGO
                      occupancy is observed; the miRNA identity is predicted.
                    </span>
                  </div>
                </div>
              </div>
              <div className={s.layout19}>
                <span className={s.layout20}>miRNA – target</span>
                <span className={s.layout21}>
                  Source: miRTarBase 2025 · TarBase v9
                </span>
                <div className={s.layout22}>
                  <span className={s.layout28}></span>
                  <div className={s.layout24}>
                    <span className={s.layout25}>miRNA–target record</span>
                    <span className={s.layout26}>
                      Source record with its reported assay type, such as
                      reporter, target RNA, target protein or expression
                      profiling.
                    </span>
                  </div>
                </div>
              </div>
              <div className={s.layout19}>
                <span className={s.layout20}>
                  circRNA – RNA (chimeric reads)
                </span>
                <span className={s.layout21}>Source: CircTarget</span>
                <div className={s.layout22}>
                  <span className={s.layout29}></span>
                  <div className={s.layout24}>
                    <span className={s.layout25}>BSJ-supported</span>
                    <span className={s.layout26}>
                      Proximity-ligation reads spanning the back-splice
                      junction, supporting attribution to the circular
                      transcript.
                    </span>
                  </div>
                </div>
                <div className={s.layout22}>
                  <span className={s.layout30}></span>
                  <div className={s.layout24}>
                    <span className={s.layout25}>Non-BSJ</span>
                    <span className={s.layout26}>
                      Proximity-ligation reads outside the junction. They cannot
                      distinguish the circRNA from overlapping linear
                      transcripts.
                    </span>
                  </div>
                </div>
              </div>
            </div>
            <p className={s.layout31}>
              Evidence types describe the source data, not a common level of
              validation.
            </p>
          </section>
          <section className={s.layout32} id="data-sources">
<h2 className={s.layout13}>Data sources</h2>
<div className={s.layout33}>
<table className={s.layout34}>
<thead><tr className={s.layout35}><th className={s.layout36} scope="col">Resource</th><th className={s.layout36} scope="col">Used for</th><th className={s.layout36} scope="col">Reference</th></tr></thead>
<tbody>
<tr><td className={s.layout37}><a href="https://ngdc.cncb.ac.cn/circatlas/" target="_blank" rel="noreferrer">circAtlas 3.0</a></td><td className={s.layout38}>Human and mouse BSJ catalog</td><td className={s.layout39}><a href="https://doi.org/10.1093/nar/gkad770" target="_blank" rel="noreferrer">Wu et al. (2024) Nucleic Acids Res</a></td></tr>
<tr><td className={s.layout37}><a href="https://www.circbase.org/" target="_blank" rel="noreferrer">circBase</a></td><td className={s.layout38}>Identifier mapping and reference sequences for sequence comparison</td><td className={s.layout39}><a href="https://doi.org/10.1261/rna.043687.113" target="_blank" rel="noreferrer">Glažar et al. (2014) RNA</a></td></tr>
<tr><td className={s.layout37}><a href="https://cosbi.ee.ncku.edu.tw/FL-circAS/" target="_blank" rel="noreferrer">FL-circAS</a></td><td className={s.layout38}>Full-length isoforms; circRNA–miRNA predictions with AGO-CLIP overlap</td><td className={s.layout39}><a href="https://doi.org/10.1093/nar/gkad829" target="_blank" rel="noreferrer">Chiang et al. (2024) Nucleic Acids Res</a></td></tr>
<tr><td className={s.layout37}><a href="https://circtarget.cn/" target="_blank" rel="noreferrer">CircTarget</a></td><td className={s.layout38}>Chimeric-read contacts (RIC-seq, KARR-seq, PARIS, SPLASH, LIGR-seq)</td><td className={s.layout39}><a href="https://doi.org/10.1093/nar/gkaf1280" target="_blank" rel="noreferrer">Zhang et al. (2026) Nucleic Acids Res</a></td></tr>
<tr><td className={s.layout37}><a href="https://mirtarbase.cuhk.edu.cn/~miRTarBase/miRTarBase_2025/" target="_blank" rel="noreferrer">miRTarBase 2025</a></td><td className={s.layout38}>Source-annotated miRNA–target evidence</td><td className={s.layout39}><a href="https://doi.org/10.1093/nar/gkae1072" target="_blank" rel="noreferrer">Cui et al. (2025) Nucleic Acids Res</a></td></tr>
<tr><td className={s.layout37}><a href="https://dianalab.e-ce.uth.gr/tarbasev9" target="_blank" rel="noreferrer">TarBase v9</a></td><td className={s.layout38}>Source-annotated miRNA–target evidence</td><td className={s.layout39}><a href="https://doi.org/10.1093/nar/gkad1071" target="_blank" rel="noreferrer">Skoufos et al. (2024) Nucleic Acids Res</a></td></tr>
</tbody>
</table>
</div>
</section>
          <section className={s.layout40} id="faq">
<h2 className={s.layout41}>FAQ</h2>
<details className={s.layout42}>
<summary className={s.layout43}>Why do two circBase IDs open the same entry?</summary>
<p className={s.layout44}>Identifiers are aliases of a BSJ identity. When preserved cross-references or coordinate mapping place two IDs on the same species, assembly, chromosome, endpoints and strand, both resolve to one entry. Unresolved mappings keep their status instead.</p>
</details>
<details className={s.layout42}>
<summary className={s.layout43}>Why is a predicted-only site missing from the ceRNA axes?</summary>
<p className={s.layout44}>Only AGO-CLIP-supported circRNA–miRNA records enter the candidate network. Predicted-only records stay visible in the Interactions tab.</p>
</details>
<details className={s.layout42}>
<summary className={s.layout43}>Is a candidate axis a validated ceRNA?</summary>
<p className={s.layout44}>A candidate axis links a predicted circRNA–miRNA site overlapping AGO-CLIP signal with source-annotated miRNA–target assay records. Establishing a ceRNA mechanism requires evidence for compatible expression, localization and quantitative competition in the biological context of interest.</p>
</details>
<details className={s.layout42}>
<summary className={s.layout43}>Why does a chimeric contact not count toward the overlap?</summary>
<p className={s.layout44}>Contact overlap requires the same circRNA–target pair in both the selected candidate network and the contact network, with the target annotated as protein-coding in CircTarget. The BSJ-supported option additionally requires BSJ-spanning contact evidence. Other contacts remain available in the Interactions tab.</p>
</details>
<details className={s.layout42}>
<summary className={s.layout43}>What does “Evidence beyond profiling” mean?</summary>
<p className={s.layout44}>This option retains miRNA–target pairs with at least one qualifying reporter, target-RNA or target-protein record.</p>
</details>
<details className={s.layout42}>
<summary className={s.layout43}>Where is the BSJ in a mature sequence?</summary>
<p className={s.layout44}>Sequences start at the back-splice acceptor and end at the donor, so the junction lies between the last and the first base. To search across the BSJ, join the end of the exported sequence to its beginning.</p>
</details>
</section>
          <section className={s.layout45} id="contact">
            <h2 className={s.layout13}>Team &amp; contact</h2>
            <div className={s.layout46}>
              <div className={s.layout47}>
                <span className={s.layout48}>Yeoryeong Jang</span>
                <span className={s.layout49}>
                  Department of Life Science, Dongguk University
                </span>
              </div>
              <div className={s.layout47}>
                <span className={s.layout48}>Minho Lee · corresponding</span>
                <span className={s.layout49}>MinhoLee@dgu.edu</span>
              </div>
            </div>
          </section>
          <section className={s.layout32} id="cite">
<h2 className={s.layout13}>How to cite</h2>
<div className={s.layout50}><p>Publication details will be added when available.</p><p>CRITIC: <a href="https://critic.minholee.net/">https://critic.minholee.net/</a></p></div>
</section>
        </div>
      </div>
    </div>
  );
}
