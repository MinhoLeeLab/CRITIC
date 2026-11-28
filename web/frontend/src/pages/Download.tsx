import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { API_BASE } from "../api/client";
import { useJson } from "../features/entryAxes/useJson";
import {
  tables,
  ExportTable,
  Preview,
  Count,
  selectedTable,
  filterParams,
  restriction,
  switchTable,
} from "../features/download/model";
import s from "../features/download/Download.module.css";
import { nowrapColumn } from "../features/download/model";
const evidence = [
  ["predicted_only", "Predicted-only"],
  ["ago_clip_supported", "AGO-CLIP-supported"],
  ["chimeric_read_supported", "Chimeric-read-supported"],
];
const source = [
  ["miRTarBase2025", "miRTarBase 2025"],
  ["TarBase9", "TarBase v9"],
];
export default function Download() {
  const [url, setUrl] = useSearchParams(),
    table = selectedTable(url),
    params = filterParams(table, url),
    key = JSON.stringify([table, params]);
  const [settled, setSettled] = useState(key);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(key), 250);
    return () => clearTimeout(timer);
  }, [key]);
  const limited = restriction(table, params),
    ready = key === settled && !limited;
  const preview = useJson<Preview>(
    ready ? `/api/export/${table}/preview` : null,
    params,
  );
  const count = useJson<Count>(
    ready ? `/api/export/${table}/count` : null,
    params,
  );
  const change = (values: Record<string, string | null>) => {
    const next = new URLSearchParams(url);
    next.set("table", table);
    Object.entries(values).forEach(([k, v]) =>
      v ? next.set(k, v) : next.delete(k),
    );
    if (values.network === "restricted") {
      const assays = (next.get("assay") || "")
        .split(",")
        .filter((v) => v && v !== "expression_profile");
      assays.length
        ? next.set("assay", assays.join(","))
        : next.delete("assay");
    }
    setUrl(next);
  };
  const field = (label: string, name: string, placeholder = "") => (
    <label className={s.field}>
      <span>{label}</span>
      <input
        aria-label={label}
        value={params[name] || ""}
        placeholder={placeholder}
        onChange={(e) => change({ [name]: e.target.value })}
      />
    </label>
  );
  const select = (
    label: string,
    name: string,
    options: string[][],
    fallback = "",
  ) => (
    <label className={s.field}>
      <span>{label}</span>
      <select
        aria-label={label}
        value={params[name] || fallback}
        onChange={(e) => change({ [name]: e.target.value })}
      >
        {options.map(([v, t]) => (
          <option key={v} value={v}>
            {t}
          </option>
        ))}
      </select>
    </label>
  );
  const multiple = (label: string, name: string, options: string[][]) => {
    const chosen = [
      ...(params[name] || "").split(","),
      ...(name === "evidence_classes"
        ? (params.evidence_class || "").split(",")
        : []),
    ];
    return (
      <details className={s.multi}>
        <summary>
          {label}
          <span>
            {options
              .filter(([value]) => chosen.includes(value))
              .map(([, text]) => text)
              .join(", ") || "Any"}
          </span>
        </summary>
        <fieldset className={s.checks}>
          <legend>{label}</legend>
          {options.map(([value, text]) => (
            <label key={value}>
              <input
                type="checkbox"
                checked={chosen.includes(value)}
                onChange={(e) =>
                  change({
                    ...(name === "evidence_classes"
                      ? { evidence_class: null }
                      : {}),
                    [name]: (e.target.checked
                      ? [...chosen.filter(Boolean), value]
                      : chosen.filter((v) => v !== value)
                    ).join(","),
                  })
                }
              />
              {text}
            </label>
          ))}
        </fieldset>
      </details>
    );
  };
  const downloadUrl = `${API_BASE}/api/export/${table}/tsv?${new URLSearchParams(params)}`;
  const canDownload = ready && !!preview.data && !preview.error;
  return (
    <div className={s.page}>
      <section className={s.hero}>
        <div className={s.inner}>
          <div>
            <h1>Download</h1>
            <p>
              CRITIC is accessible without registration. TSV exports from this
              page record the data release, counting unit and applied filters.
            </p>
          </div>
          <div className={s.cards}>
            <a className={s.card} href="#custom">
              <code>TSV</code>
              <strong>Custom export</strong>
              <span>
                Pick a table, set filters, preview, then download only what
                matches.
              </span>
            </a>
            <Link className={s.card} to="/search">
              <code>FASTA</code>
              <strong>Isoform sequences</strong>
              <span>
                Multi-record FASTA per circRNA, from the Full-length isoforms
                tab of its entry page.
              </span>
            </Link>
          </div>
        </div>
      </section>
      <section className={s.body}>
        <div className={s.inner}>
          <div className={s.heading}>
            <h2 id="custom">Custom export</h2>
            <Link to="/about#cite">How to cite →</Link>
          </div>
          <p className={s.intro}>
            Build a subset without downloading whole tables.
          </p>
          <div className={s.builder}>
            <div className={s.step}>
              <strong className={s.stepTitle}>1 · Table</strong>
              <div className={s.choices}>
                {Object.entries(tables).map(([value, label]) => (
                  <label
                    className={`${s.choice} ${table === value ? s.selected : ""}`}
                    key={value}
                  >
                    <input
                      type="radio"
                      name="export-table"
                      checked={table === value}
                      onChange={() =>
                        setUrl(switchTable(url, value as ExportTable))
                      }
                    />
                    {label}
                  </label>
                ))}
              </div>
            </div>
            <div className={s.step}>
              <strong className={s.stepTitle}>2 · Filters</strong>
              <div className={s.filters}>
                {select("Species", "species", [
                  ["", "All species"],
                  ["Homo sapiens", "Human"],
                  ["Mus musculus", "Mouse"],
                ])}
                {table === "catalog" && (
                  <>
                    {field("Query", "q", "ID, gene or location prefix")}
                    {field("Chromosome", "chr", "chr2")}
                    {select("Mapping status", "mapping", [
                      ["", "All mapping states"],
                      ["unresolved", "Unresolved"],
                    ])}
                  </>
                )}
                {(table === "interactions" || table === "axes") &&
                  field("circRNA ID", "circrna_id", "hsa-BARD1_0004")}
                {table === "interactions" && (
                  <>
                    {select("Evidence class", "evidence_class", [
                      ["", "All classes"],
                      ...evidence,
                    ])}
                    {field("Partner symbol exact", "partner_symbol", "BCL2")}
                  </>
                )}
                {(table === "axes" || table === "evidence") && (
                  <>
                    {select(
                      "Network",
                      "network",
                      [
                        ["default", "default"],
                        ["restricted", "Evidence beyond profiling"],
                      ],
                      "default",
                    )}
                    {field("miRNA", "mirna_symbol", "hsa-miR-7-5p")}
                    {field("Target", "mrna_symbol", "EGFR")}
                  </>
                )}
                {table === "axes" && (
                  <label className={s.field}>
                    <span>Contact overlap</span>
                    <select
                      aria-label="Contact overlap"
                      value={
                        params.convergence === "true"
                          ? params.bsj_supported === "true"
                            ? "bsj"
                            : "protein-coding"
                          : "all"
                      }
                      onChange={(e) =>
                        change({
                          convergence: e.target.value === "all" ? null : "true",
                          bsj_supported:
                            e.target.value === "bsj" ? "true" : null,
                        })
                      }
                    >
                      <option value="all">All candidate axes</option>
                      <option value="protein-coding">Protein-coding</option>
                      <option value="bsj">BSJ-supported</option>
                    </select>
                  </label>
                )}
                {table === "evidence" &&
                  select(
                    "Contribution",
                    "contribution",
                    [
                      ["all", "All records"],
                      ["used", "Used for this network"],
                      ["not_used", "Not used for this network"],
                    ],
                    "all",
                  )}
              </div>
              {table === "catalog" && (
                <>
                  <div className={s.filters}>
                    {[
                      ["has_isoform", "Isoform annotation"],
                      ["has_axes", "Candidate axes"],
                      ["has_chimeric", "Chimeric contacts"],
                    ].map(([key, label]) => (
                      <div key={key}>
                        {select(label, key, [
                          ["", "Any"],
                          ["true", "Present"],
                          ["false", "Absent"],
                        ])}
                      </div>
                    ))}
                    {select("Interaction records", "has_interaction", [
                      ["", "Any"],
                      ["true", "Present"],
                    ])}
                  </div>
                  {multiple("Evidence class", "evidence_classes", evidence)}
                </>
              )}
              {table === "axes" &&
                multiple("Assay", "assay", [
                  ["reporter", "Reporter"],
                  ["target_RNA", "Target RNA"],
                  ["target_protein", "Target protein"],
                  ...(params.network === "restricted"
                    ? []
                    : [["expression_profile", "Expression profiling"]]),
                ])}
              {(table === "axes" || table === "evidence") &&
                multiple("Source", "source", source)}
              {limited && (
                <p className={s.status} role="status">
                  {limited}
                </p>
              )}
            </div>
            <div className={s.step}>
              <strong className={s.stepTitle}>3 · Preview · first rows</strong>
              {limited ? (
                <p className={s.status}>—</p>
              ) : preview.error ? (
                <p className={s.error} role="alert">
                  {preview.error}
                </p>
              ) : !preview.data ? (
                <p className={s.status} role="status">
                  Loading preview…
                </p>
              ) : (
                <>
                  <div className={s.tableWrap}>
                    <table className={s.preview} aria-label="Export preview">
                      <thead>
                        <tr>
                          {preview.data.headers.map((h) => (
                            <th
                              key={h}
                              className={nowrapColumn(h) ? s.nowrap : undefined}
                            >
                              {h}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {preview.data.rows.map((row, i) => (
                          <tr key={i}>
                            {row.map((v, j) => (
                              <td
                                key={j}
                                className={
                                  nowrapColumn(preview.data!.headers[j])
                                    ? s.nowrap
                                    : undefined
                                }
                              >
                                {v}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  {!preview.data.rows.length && (
                    <p className={s.status}>No records match these filters.</p>
                  )}
                </>
              )}
            </div>
            <div className={s.finish}>
              <span>
                4 ·{" "}
                <strong>
                  {count.data?.status === "complete"
                    ? count.data.total?.toLocaleString("en-US")
                    : "—"}{" "}
                  {count.data?.total === 1 ? "row" : "rows"}
                </strong>{" "}
                match · TSV; the file header records the release, applied
                filters and counting unit
                {!limited && (
                  <small className={s.status}>
                    {count.error
                      ? " · Count unavailable"
                      : count.data?.status === "timeout"
                        ? " · Count timed out"
                        : !count.data
                          ? " · Counting…"
                          : ""}
                  </small>
                )}
              </span>
              <a
                className={s.download}
                aria-disabled={!canDownload}
                href={canDownload ? downloadUrl : undefined}
                onClick={(e) => {
                  if (!canDownload) e.preventDefault();
                }}
              >
                Download TSV
              </a>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
