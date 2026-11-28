import { ReactNode, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useStatistics } from "../hooks/useStatistics";
import { VerifiedMetricName } from "../api/client";
import {
  analyses,
  Analysis,
  names,
  ChartRow,
  histogram,
  barPercent,
  chartTsv,
  evidenceLogAxis,
} from "../features/statistics/model";
import s from "../features/statistics/Statistics.module.css";
const n = (v: number | null | undefined) =>
  v == null ? "—" : v.toLocaleString("en-US");
const pct = (v: number, d: number) =>
  d > 0 ? ((100 * v) / d).toFixed(1) + "%" : "—";
const both = "Both species · per-species values not available";
function Panel({
  title,
  children,
  scope,
  right,
}: {
  title: string;
  children: ReactNode;
  scope?: string;
  right?: ReactNode;
}) {
  return (
    <article
      className={`${s.panel} ${["How the candidate ceRNA network is built", "Do contacts and candidates share targets more than expected?"].includes(title) ? s.wide : ""}`}
    >
      <div className={s.panelHead}>
        <h2>{title}</h2>
        {right}
      </div>
      {scope && <span className={s.scope}>{scope}</span>}
      {children}
    </article>
  );
}
const decimal = (value: number | null, digits: number) =>
  value == null
    ? "—"
    : value.toLocaleString("en-US", {
        minimumFractionDigits: digits,
        maximumFractionDigits: digits,
      });
const superscript = (value: number) =>
  String(value)
    .split("")
    .map((c) => "⁰¹²³⁴⁵⁶⁷⁸⁹"[Number(c)] || c)
    .join("");
export default function Statistics() {
  const [url, setUrl] = useSearchParams();
  const [distributionOpen, setDistributionOpen] = useState(false);
  const species = ["human", "mouse"].includes(url.get("species") || "")
      ? url.get("species")!
      : "both",
    scale = url.get("scale") === "linear" ? "linear" : "log";
  const selected = analyses.includes(url.get("analysis") as Analysis)
    ? (url.get("analysis") as Analysis)
    : "main_all";
  const change = (key: string, value: string) => {
    const next = new URLSearchParams(url);
    next.set(key, value);
    setUrl(next);
  };
  const { base, verified } = useStatistics();
  const b = base.data,
    v = verified.data,
    d = v?.display;
  const sp =
    species === "human"
      ? "Homo sapiens"
      : species === "mouse"
        ? "Mus musculus"
        : "Both";
  const metric = (key: VerifiedMetricName) => v?.metrics[key]?.value;
  const dm = (key: string) => d?.metrics[key]?.value;
  const unavailable =
    verified.status === "loading"
      ? "Loading verified statistics…"
      : "Verified statistics unavailable";
  const rows: ChartRow[] = [],
    omissions: string[] = [];
  function add(
    panel: string,
    key: string,
    value: number | null | undefined,
    unit: string,
    scope = "Both",
    source = "summary",
    denominator: number | null = null,
  ) {
    if (value == null) {
      omissions.push(`${panel}/${key}: unavailable`);
      return;
    }
    rows.push({
      panel,
      metric: key,
      value,
      unit,
      species_scope: scope,
      source_id: source,
      denominator,
    });
  }
  const catalog =
    species === "both"
      ? b?.bsj_total
      : b?.species_breakdown.find((r) => r.species === sp)?.n;
  const isoforms =
    species === "both"
      ? b?.isoform_total
      : dm(`fl.${species}.retained_isoform_records`);
  add("catalog", "BSJ entries", catalog, "BSJ entries", sp);
  b?.species_breakdown
    .filter((r) => species === "both" || r.species === sp)
    .forEach((r) =>
      add(
        "catalog",
        r.species,
        r.n,
        "BSJ entries",
        r.species,
        "summary",
        catalog ?? null,
      ),
    );
  const coverage = [
    [
      "With ≥1 isoform annotation",
      species === "both"
        ? metric("coverage.with_isoforms")
        : dm(`fl.${species}.retained_distinct_BSJs`),
      "coverage.with_isoforms",
    ],
    [
      "With ≥1 interaction record",
      species === "both" ? metric("coverage.with_interactions") : undefined,
      "coverage.with_interactions",
    ],
    [
      "With ≥1 candidate ceRNA axis",
      species === "both"
        ? metric("coverage.with_default_axes")
        : dm("axes_bsjs." + sp),
      "coverage.with_default_axes",
    ],
    [
      "With chimeric-contact records",
      species === "both"
        ? metric("coverage.with_chimeric_contacts")
        : dm("contact." + sp + ".junctions"),
      "coverage.with_chimeric_contacts",
    ],
  ] as [string, number | undefined, string][];
  coverage.forEach(([label, value, key]) =>
    add(
      "coverage",
      label,
      value,
      "BSJ entries",
      sp,
      species === "both"
        ? v?.metrics[key as VerifiedMetricName]?.source_id || "verified"
        : key === "coverage.with_isoforms"
          ? "fl_coverage"
          : key === "coverage.with_default_axes"
            ? "nodes"
            : "contact",
      catalog ?? null,
    ),
  );
  const colors = ["var(--ev-predicted)", "var(--ev-ago)", "var(--ev-chimeric)"];
  const evidenceKeys = [
    "predicted_only",
    "ago_clip_supported",
    "chimeric_read_supported",
  ];
  const evidenceLabels = [
    "Predicted-only",
    "AGO-CLIP-supported",
    "Chimeric-read-supported",
  ];
  const evidence = evidenceKeys.map((key) =>
    b?.evidence_breakdown
      ? b.evidence_breakdown
          .filter((r) => r.evidence_class === key)
          .reduce((a, r) => a + r.n, 0)
      : undefined,
  );
  evidence.forEach((value, i) =>
    add(
      "evidence",
      evidenceLabels[i],
      value,
      "interaction records",
      "Both",
      "summary",
      b?.interaction_total ?? null,
    ),
  );
  const logAxis = evidenceLogAxis(evidence);
  const mixedScope = species === "both" ? undefined : both;
  const contact = (key: string, fallback: VerifiedMetricName) =>
    dm(`contact.${sp}.${key}`) ??
    (species === "both" ? metric(fallback) : undefined);
  const cr = contact("source_rows", "contact.annotation_records"),
    cs = contact("bsj_supported_rows", "contact.bsj_supported_records"),
    co = contact("other_rows", "contact.non_bsj_records"),
    cb = contact("junctions", "contact.bsjs"),
    cbs = contact("supported_junctions", "contact.bsj_supported_bsjs");
  [
    ["Retained contact records", cr, "contact records", null],
    ["BSJ-supported records", cs, "contact records", cr],
    ["Non-BSJ records", co, "contact records", cr],
    ["Contact BSJs", cb, "BSJ entries", null],
    ["BSJ-supported BSJs", cbs, "BSJ entries", cb],
  ].forEach(([key, value, unit, denom]) =>
    add(
      "contact",
      key as string,
      value as number | undefined,
      unit as string,
      sp,
      "contact",
      (denom as number) ?? null,
    ),
  );
  add(
    "contact",
    "Protein-coding contact pairs",
    metric("contact.protein_coding_pairs"),
    "unique BSJ-target pairs",
    "Both",
    "nodes",
  );
  add(
    "contact",
    "Protein-coding BSJ-supported pairs",
    metric("contact.protein_coding_bsj_pairs"),
    "unique BSJ-target pairs",
    "Both",
    "nodes",
  );
  const construction = [
    ["Selected miRNA–target records", "eligible"],
    ["Selected miRNA–target pairs", "pairs"],
    ["Candidate axes", "axes"],
    ["Whole-network BSJ–target pairs", "R"],
    ["Statistical-scope BSJ–target pairs", "statistical_R"],
  ];
  add(
    "construction",
    "miRNA-target input rows",
    b?.mirna_mrna_evidence_row_total,
    "source rows",
  );
  add(
    "construction",
    "AGO-CLIP-supported circRNA-miRNA records",
    evidence[1],
    "interaction records",
  );
  for (const selection of ["main", "restricted"])
    construction
      .filter(
        ([, key]) =>
          selection === "main" || ["axes", "R", "statistical_R"].includes(key),
      )
      .forEach(([label, key]) => {
        const m = d?.metrics[`network.${selection}.${key}`];
        add(
          "construction",
          `${selection}: ${label}`,
          m?.value,
          m?.unit || label,
          "Both",
          m?.source_id || "display",
        );
      });
  const a = d?.analyses[selected],
    ensemble = selected.endsWith("_bsj") ? "bsj" : "all",
    selection = selected.startsWith("restricted") ? "restricted" : "main";
  const hist =
    d && a
      ? histogram(
          d.ensembles[ensemble].map((r) => r[selection]),
          a.observed,
        )
      : null;
  analyses.forEach((key) => {
    const row = d?.analyses[key];
    if (row)
      Object.entries(row)
        .filter(
          ([field, value]) =>
            value != null &&
            !["exceedance_count", "N_completed"].includes(field),
        )
        .forEach(([field, value]) => {
          if (value == null) return;
          add(
            "convergence",
            key + "." + field,
            ["p_empirical_upper", "fold"].includes(field)
              ? Number(value.toFixed(3))
              : field === "null_mean"
                ? Number(value.toFixed(1))
                : field === "null_sd"
                  ? Number(value.toFixed(2))
                  : value,
            field === "p_empirical_upper"
              ? "upper-tail Monte Carlo P"
              : field === "fold"
                ? "observed / expected"
                : field.includes("count") || field === "N_completed"
                  ? "randomized graphs"
                  : "unique BSJ-target pairs",
            "Both",
            "final_summary",
          );
        });
    else omissions.push(`convergence/${key}: final summary unavailable`);
  });
  hist?.bins.forEach((bin) =>
    add(
      "histogram",
      `${selected}: [${bin.start}, ${bin.end}]`,
      bin.count,
      "randomized graphs",
      "Both",
      "raw_manifest",
      1000,
    ),
  );
  if (hist && a) {
    add(
      "histogram reference",
      selected + ".observed",
      a.observed,
      "unique BSJ-target pairs",
      "Both",
      "final_summary",
    );
    add(
      "histogram reference",
      selected + ".null_mean",
      Number(decimal(a.null_mean, 2)),
      "unique BSJ-target pairs",
      "Both",
      "final_summary",
    );
  }
  if (!hist)
    omissions.push("histogram: verified complete ensemble unavailable");
  for (const key of ["B", "C"])
    for (const field of ["numerator", "denominator"])
      add(
        "convergence BSJs",
        key + "." + field,
        dm(`convergence_bsjs.${key}.${field}`),
        "BSJ entries",
        "Both",
        "nodes",
      );
  const sequence = [
    ["Exact sequence agreement", "sequence.exact_matches"],
    ["Length agreement", "sequence.length_matches"],
    ["Comparable", "sequence.comparable"],
    ["Candidate comparisons", "sequence.candidate_comparisons"],
    ["Missing reference", "sequence.missing_reference"],
    ["Structural mismatch", "sequence.structural_mismatch"],
    ["Same-length mismatch", "sequence.same_length_mismatches"],
    ["Different-length mismatch", "sequence.different_length_mismatches"],
  ] as [string, VerifiedMetricName][];
  if (species !== "mouse")
    sequence.forEach(([label, key]) => {
      const m = v?.metrics[key];
      add(
        "sequence",
        label,
        m?.value,
        "accession-isoform comparisons",
        "Homo sapiens",
        "sequence",
        m?.denominator ?? null,
      );
    });
  else omissions.push("sequence: Not assessed for mouse");
  add(
    "source contribution",
    "FL-circAS isoform records",
    isoforms,
    "isoform records",
    sp,
    species === "both" ? "summary" : "fl_coverage",
  );
  add(
    "source contribution",
    "FL-circAS predicted-only records",
    evidence[0],
    "interaction records",
  );
  add(
    "source contribution",
    "FL-circAS AGO-supported records",
    evidence[1],
    "interaction records",
  );
  add(
    "source contribution",
    "CircTarget retained records",
    cr,
    "contact records",
    sp,
    "contact",
  );
  add(
    "source contribution",
    "miRNA-target input rows",
    b?.mirna_mrna_evidence_row_total,
    "source rows",
  );
  add(
    "source contribution",
    "miRNA-target selected records",
    dm("network.main.eligible"),
    "selected evidence records",
    "Both",
    "network_main",
  );
  omissions.push(
    ...Object.entries(d?.unavailable || {}).map(
      ([k, reason]) => `${k}: ${reason}`,
    ),
  );
  const download = () => {
    const text = chartTsv(
      rows,
      {
        software_version: "1.0.0",
        data_release: b?.data_release || "unavailable",
        species: sp,
        scale,
        scale_scope: "Interaction records only; coverage bars remain linear",
        analysis: selected,
        rounding:
          "Table mean 1 decimal; SD 2; fold/P 3; histogram mean 2; counts exact",
        restricted_note:
          "Supplementary sensitivity; P values unadjusted; P differences are not a test of effect differences",
        verified_status: verified.status,
      },
      omissions,
    );
    const href = URL.createObjectURL(
      new Blob([text], { type: "text/tab-separated-values;charset=utf-8" }),
    );
    const link = document.createElement("a");
    link.href = href;
    link.download = "CRITIC_statistics_charts.tsv";
    link.click();
    setTimeout(() => URL.revokeObjectURL(href), 0);
  };
  return (
    <div className={s.page}>
      <div className={s.inner}>
        <header className={s.top}>
          <div>
            <h1>Statistics</h1>
          </div>
          <div className={s.controls}>
            <div className={s.segment} aria-label="Statistics species">
              {[
                ["both", "Both"],
                ["human", "Human"],
                ["mouse", "Mouse"],
              ].map(([key, label]) => (
                <button
                  key={key}
                  aria-pressed={species === key}
                  onClick={() => change("species", key)}
                >
                  {label}
                </button>
              ))}
            </div>
            <button
              disabled={
                base.status === "loading" || verified.status === "loading"
              }
              onClick={download}
            >
              Download all chart data · TSV
            </button>
          </div>
        </header>
        {base.error && (
          <p role="alert" className={s.error}>
            Catalog summary unavailable. {base.error}
          </p>
        )}
        {verified.error && (
          <p role="alert" className={s.error}>
            Verified statistics unavailable. Catalog summary remains available.
          </p>
        )}
        <Panel
          title="Catalog BSJ entries"
          right={
            <Link
              to={`/search${species === "both" ? "" : "?species=" + encodeURIComponent(sp)}`}
            >
              Browse all →
            </Link>
          }
        >
          <span className={s.bigValue}>{n(catalog)}</span>
          <div className={s.stack}>
            {b?.species_breakdown
              .filter((r) => species === "both" || r.species === sp)
              .map((r) => (
                <span
                  key={r.species}
                  style={{
                    width: `${catalog ? (100 * r.n) / catalog : 0}%`,
                    background:
                      r.species === "Homo sapiens" ? "var(--ink)" : "#9AA1AC",
                  }}
                />
              ))}
          </div>
          <div className={s.legend}>
            {b?.species_breakdown
              .filter((r) => species === "both" || r.species === sp)
              .map((r) => (
                <span key={r.species}>
                  <i
                    style={{
                      background:
                        r.species === "Homo sapiens" ? "var(--ink)" : "#9AA1AC",
                    }}
                  />
                  {r.species === "Homo sapiens"
                    ? "Human (GRCh38)"
                    : "Mouse (GRCm38)"}{" "}
                  <strong>{n(r.n)}</strong> ·{" "}
                  {catalog ? pct(r.n, catalog) : "—"}
                </span>
              ))}
          </div>
          <p>
            One entry = species + assembly + chromosome + BSJ endpoints +
            strand. Identifier counts are larger: several aliases can point to
            one entry.
          </p>
        </Panel>
        <Panel
          title="Annotation coverage of the catalog"
          right={
            <span className={s.note}>
              of {n(catalog)} BSJs · categories overlap
            </span>
          }
        >
          <div className={s.bars}>
            {coverage.map(([label, value], i) => (
              <div className={s.barRow} key={label}>
                <span>{label}</span>
                <span className={s.barValue}>
                  {n(value)} ·{" "}
                  {value != null && catalog
                    ? pct(value, catalog)
                    : "Not available"}
                </span>
                <div className={s.track}>
                  {value != null && (
                    <div
                      className={s.fill}
                      style={{
                        width: `${barPercent(value, catalog || 0, "linear")}%`,
                        background:
                          i === 3 ? "var(--ev-chimeric)" : "var(--brand)",
                      }}
                    />
                  )}
                </div>
              </div>
            ))}
          </div>
        </Panel>
        <Panel
          title="Interaction records by evidence class"
          scope={mixedScope}
          right={
            <div className={s.segment} aria-label="Scale">
              {["linear", "log"].map((key) => (
                <button
                  key={key}
                  aria-pressed={scale === key}
                  onClick={() => change("scale", key)}
                >
                  {key === "linear" ? "Linear" : "Log"}
                </button>
              ))}
            </div>
          }
        >
          <span className={s.bigValue}>{n(b?.interaction_total)}</span>
          <div className={s.bars}>
            {evidence.map((value, i) => (
              <div className={s.barRow} key={i}>
                <span>
                  <i className={s.swatch} style={{ background: colors[i] }} />
                  {evidenceLabels[i]}
                </span>
                <span className={s.barValue}>
                  {n(value)} ·{" "}
                  {value != null && b?.interaction_total
                    ? pct(value, b.interaction_total)
                    : value === 0 && b?.interaction_total === 0
                      ? "—"
                      : "Not available"}
                </span>
                <div className={s.track}>
                  {value != null && value > 0 && (
                    <div
                      className={s.fill}
                      style={{
                        width: `${scale === "log" ? logAxis?.width(value) || 0 : barPercent(value, b?.interaction_total || 0, "linear")}%`,
                        background: colors[i],
                      }}
                    />
                  )}
                </div>
              </div>
            ))}
          </div>
          {scale === "log" && logAxis && (
            <div className={s.logTicks}>
              {logAxis.ticks.map((t) => (
                <span key={t}>10{superscript(t)}</span>
              ))}
            </div>
          )}
          <p>Records are imported annotations, not independent experiments.</p>
        </Panel>
        <Panel
          title="Chimeric-read contacts"
          right={
            <Link
              to={`/search?has_chimeric=true${species === "both" ? "" : "&species=" + encodeURIComponent(sp)}`}
            >
              BSJs with contacts →
            </Link>
          }
        >
          <div className={s.stack}>
            {cr != null && cr > 0 && cs != null && co != null && (
              <>
                <div
                  style={{
                    width: `${(100 * cs) / cr}%`,
                    background: "var(--ev-chimeric)",
                  }}
                />
                <div
                  style={{
                    width: `${(100 * co) / cr}%`,
                    background:
                      "repeating-linear-gradient(135deg, #F8C9A6 0 6px, #FCE6D5 6px 12px)",
                  }}
                />
              </>
            )}
          </div>
          <div className={s.contactTiles}>
            <div>
              <strong>{n(cs)}</strong>
              <span>
                BSJ-supported records ({cr && cs != null ? pct(cs, cr) : "—"})
              </span>
            </div>
            <div>
              <strong>{n(co)}</strong>
              <span>non-BSJ records</span>
            </div>
            <div>
              <strong>
                {n(cbs)} / {n(cb)}
              </strong>
              <span>
                contact BSJs with BSJ support (
                {cb && cbs != null ? pct(cbs, cb) : "—"})
              </span>
            </div>
            <div>
              <strong>{n(metric("contact.protein_coding_pairs"))}</strong>
              <span>
                circRNA–target pairs with protein-coding targets (
                {n(metric("contact.protein_coding_bsj_pairs"))} BSJ-supported)
              </span>
              {mixedScope && <span className={s.scope}>{mixedScope}</span>}
            </div>
          </div>
          <p>
            Sources: RIC-seq, KARR-seq, PARIS, SPLASH, LIGR-seq via CircTarget.
            Non-BSJ reads do not uniquely identify the circular transcript.
          </p>
        </Panel>
        <Panel
          title="How the candidate ceRNA network is built"
          scope={mixedScope}
        >
          <div className={s.stages}>
            {[
              [
                "miRNA–target input",
                b?.mirna_mrna_evidence_row_total,
                "rows from miRTarBase 2025 + TarBase v9",
              ],
              [
                "Meeting criteria",
                dm("network.main.eligible"),
                "records · " +
                  n(dm("network.main.pairs")) +
                  " miRNA–target pairs",
              ],
              ["circRNA–miRNA", evidence[1], "AGO-CLIP-supported records"],
              [
                "Candidate axes",
                dm("network.main.axes"),
                "BSJ–miRNA–target combinations",
              ],
              [
                "circRNA–target pairs",
                dm("network.main.R"),
                "after collapsing miRNAs",
              ],
            ].map(([label, value, note]) => (
              <div key={String(label)}>
                <span>{label}</span>
                <strong>{n(value as number)}</strong>
                <span>{note}</span>
              </div>
            ))}
          </div>
          <div className={s.sensitivity}>
            <span className={s.sensitivityLabel}>
              Evidence beyond profiling
            </span>
            <strong>{n(dm("network.restricted.axes"))}</strong>
            <span>axes · {n(dm("network.restricted.R"))} pairs</span>
          </div>
          <p>
            Joins use species and exact, case-sensitive mature miRNA symbols;
            predicted-only and binding-only records never qualify on their own.
          </p>
        </Panel>
        <Panel
          title="Do contacts and candidates share targets more than expected?"
          scope={mixedScope}
        >
          <p>
            Shared species-specific circRNA–target pairs versus{" "}
            {n(a?.N_completed)} degree-preserving randomizations of the
            protein-coding contact graph (within species). P = (k + 1)/(N + 1).
          </p>
          {!d ? (
            <p role="status">{unavailable}</p>
          ) : (
            <>
              <div className={s.convergence}>
                <div className={s.tableWrap}>
                  <table className={s.table}>
                    <thead>
                      <tr>
                        {[
                          "Candidate network",
                          "Contacts",
                          "Observed",
                          "Expected",
                          "SD",
                          "Obs/Exp",
                          "P",
                        ].map((x) => (
                          <th key={x}>{x}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {analyses.map((key) => {
                        const x = d.analyses[key];
                        return (
                          <tr
                            className={selected === key ? s.selected : ""}
                            key={key}
                          >
                            <td>
                              <button
                                aria-label={names[key]}
                                aria-pressed={selected === key}
                                onClick={() => change("analysis", key)}
                              >
                                {key.startsWith("restricted")
                                  ? "Evidence beyond profiling"
                                  : "Default"}
                              </button>
                            </td>
                            <td>
                              {key.endsWith("_bsj")
                                ? "BSJ-supported"
                                : "All protein-coding"}
                            </td>
                            <td>{n(x.observed)}</td>
                            <td>{decimal(x.null_mean, 1)}</td>
                            <td>{decimal(x.null_sd, 2)}</td>
                            <td>{decimal(x.fold, 3)}</td>
                            <td>
                              {decimal(x.p_empirical_upper, 3)}
                              {key.startsWith("restricted") ? " (unadj.)" : ""}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
                <button type="button" className={s.distributionToggle}
                  aria-expanded={distributionOpen} aria-controls="randomization-distribution"
                  onClick={() => setDistributionOpen(!distributionOpen)}>
                  View randomization distribution
                </button>
                {distributionOpen && <div id="randomization-distribution" className={s.hist}>
                  <h3>Observed and randomized overlap</h3>
                  <p>{names[selected]}</p>
                  <p className={s.scope}>Both species · per-species values not available</p>
                  {hist && a ? (
                    <>
                      <svg
                        viewBox="0 0 720 300"
                        role="img"
                        aria-label={`Histogram of ${a.N_completed} randomized overlaps; observed ${a.observed}; expected ${a.null_mean}`}
                      >
                        <text x="50" y="18">
                          Randomized graphs
                        </text>
                        {(() => {
                          const max = Math.max(
                              ...hist.bins.map((b) => b.count),
                            ),
                            x = (v: number) =>
                              55 +
                              (610 * (v - hist.low)) / (hist.high - hist.low);
                          return (
                            <>
                              <line
                                x1="55"
                                y1="210"
                                x2="665"
                                y2="210"
                                stroke="var(--line-strong)"
                              />
                              {[0, 0.5, 1].map((f) => (
                                <g key={f}>
                                  <line
                                    x1="55"
                                    x2="665"
                                    y1={210 - f * 165}
                                    y2={210 - f * 165}
                                    stroke="var(--line)"
                                  />
                                  <text
                                    x="45"
                                    y={214 - f * 165}
                                    textAnchor="end"
                                  >
                                    {Math.round(max * f)}
                                  </text>
                                </g>
                              ))}
                              {hist.bins.map((bin) => (
                                <rect
                                  key={bin.start}
                                  x={x(bin.start) + 1}
                                  y={210 - (bin.count / max) * 165}
                                  width={Math.max(
                                    1,
                                    x(bin.end + 1) - x(bin.start) - 2,
                                  )}
                                  height={(bin.count / max) * 165}
                                  fill="var(--ev-predicted)"
                                >
                                  <title>
                                    {bin.start}–{bin.end}: {bin.count} graphs
                                  </title>
                                </rect>
                              ))}
                              <line
                                x1={x(a.null_mean)}
                                x2={x(a.null_mean)}
                                y1="40"
                                y2="210"
                                stroke="var(--brand)"
                                strokeDasharray="4 3"
                              />
                              <line
                                x1={x(a.observed)}
                                x2={x(a.observed)}
                                y1="40"
                                y2="210"
                                stroke="var(--ev-chimeric)"
                                strokeWidth="2"
                              />
                              {[
                                hist.low,
                                (hist.low + hist.high) / 2,
                                hist.high,
                              ].map((t) => (
                                <text
                                  key={t}
                                  x={x(t)}
                                  y="244"
                                  textAnchor="middle"
                                >
                                  {n(Math.round(t))}
                                </text>
                              ))}
                            </>
                          );
                        })()}
                        <text x="360" y="284" textAnchor="middle">
                          Overlap: unique BSJ–target pairs
                        </text>
                      </svg>
                      <div className={s.legend}>
                        <span>Observed overlap: {n(a.observed)}</span>
                        <span>
                          Mean randomized overlap: {decimal(a.null_mean, 2)}
                        </span>
                        <span>{n(a.N_completed)} randomized graphs</span>
                      </div>
                    </>
                  ) : (
                    <p>Null distribution unavailable.</p>
                  )}
                </div>}
              </div>
              <p>
                <strong>
                  {n(dm("convergence_bsjs.B.numerator"))} of{" "}
                  {n(dm("convergence_bsjs.B.denominator"))}
                </strong>{" "}
                BSJs in both networks share ≥1 target (
                {dm("convergence_bsjs.B.denominator") &&
                dm("convergence_bsjs.B.numerator") != null
                  ? pct(
                      dm("convergence_bsjs.B.numerator")!,
                      dm("convergence_bsjs.B.denominator")!,
                    )
                  : "—"}
                );{" "}
                <strong>
                  {n(dm("convergence_bsjs.C.numerator"))} of{" "}
                  {n(dm("convergence_bsjs.C.denominator"))}
                </strong>{" "}
                with BSJ-supported contacts only (
                {dm("convergence_bsjs.C.denominator") &&
                dm("convergence_bsjs.C.numerator") != null
                  ? pct(
                      dm("convergence_bsjs.C.numerator")!,
                      dm("convergence_bsjs.C.denominator")!,
                    )
                  : "—"}
                ).
              </p>
            </>
          )}
          <p>
            Evidence-beyond-profiling rows are a sensitivity analysis; their P
            values are unadjusted, and differences between P values are not a
            test of different effects.
          </p>
        </Panel>
        <Panel
          title="Mature-sequence agreement with circBase"
          scope="Human exon-matched subset"
        >
          {species === "mouse" ? (
            <p>Not assessed for mouse.</p>
          ) : !v ? (
            <p>{unavailable}</p>
          ) : (
            <>
              <div className={s.sequenceTiles}>
                {sequence.slice(0, 3).map(([, key], i) => {
                  const m = v.metrics[key];
                  return (
                    <div key={key}>
                      <strong>
                        {m.denominator
                          ? ((100 * m.value) / m.denominator).toFixed(2) + "%"
                          : n(m.value)}
                      </strong>
                      <span>
                        {i === 0
                          ? `identical over full length (${n(m.value)})`
                          : i === 1
                            ? `length agrees (${n(m.value)})`
                            : "exon-matched human comparisons"}
                      </span>
                    </div>
                  );
                })}
              </div>
              <p>
                Compared in reported orientation, without circular rotation.
                Assesses consistency in a matched human subset only.
              </p>
            </>
          )}
        </Panel>
        <Panel title="Contribution of each source">
          <div className={s.line}>
            <strong>circAtlas 3.0</strong>
            <span>Human and mouse BSJ catalog</span>
          </div>
          <div className={s.line}>
            <strong>circBase</strong>
            <span>Identifier mapping · sequence comparison</span>
          </div>
          <div className={s.line}>
            <strong>FL-circAS</strong>
            <span>
              {n(isoforms)} isoforms · {n(evidence[1])} AGO-CLIP-supported +{" "}
              {n(evidence[0])} predicted-only
              {mixedScope && (
                <small>Isoforms: {sp}; interaction records: Both species</small>
              )}
            </span>
          </div>
          <div className={s.line}>
            <strong>CircTarget</strong>
            <span>{n(cr)} retained records</span>
          </div>
          <div className={s.line}>
            <strong>miRTarBase 2025 + TarBase v9</strong>
            <span>
              {n(b?.mirna_mrna_evidence_row_total)} rows →{" "}
              {n(dm("network.main.eligible"))} records
              {mixedScope && <small>{mixedScope}</small>}
            </span>
          </div>
          <p>Source-specific counts are not additive across resources.</p>
        </Panel>
      </div>
    </div>
  );
}
