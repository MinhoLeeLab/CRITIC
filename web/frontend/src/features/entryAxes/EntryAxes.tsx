import {
  bindingLabel,
  multiValueLabel,
  records as recordLabel,
} from "./display";
import { Fragment, useEffect } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { API_BASE, CircRNA } from "../../api/client";
import {
  Axis,
  AxisPage,
  InteractionPage,
  SourcePage,
  MirnaOptions,
  pageSize,
  assays,
  sources,
  numberText as n,
  pageNumber,
  overlapValue,
  axisParameters,
  exactInteractions,
  contributesToFilters,
  selectionKeys,
} from "./model";
import { useJson } from "./useJson";
import s from "./EntryAxes.module.css";
import EntryHeader from "./EntryHeader";
type Change = (values: Record<string, string | null>, clear?: boolean) => void;
const missing = "—";
function State({
  error,
  ready,
  empty,
}: {
  error: string | null;
  ready: boolean;
  empty?: boolean;
}) {
  return error ? (
    <p role="alert">{error}</p>
  ) : !ready ? (
    <p role="status">Loading…</p>
  ) : empty ? (
    <p>No matching records on this page.</p>
  ) : null;
}
function Pager({
  total,
  page,
  size,
  change,
  name,
}: {
  total: number;
  page: number;
  size: number;
  change: Change;
  name: string;
}) {
  if (total <= size)
    return <span className={s.caption}>{recordLabel(total)}</span>;
  return (
    <div className={s.evidencePager}>
      <button
        disabled={page <= 1}
        onClick={() => change({ [name]: String(page - 1) }, false)}
      >
        Previous
      </button>
      <span>
        Page {page} of {Math.max(1, Math.ceil(total / size))} ·{" "}
        {recordLabel(total)}
      </span>
      <button
        disabled={page * size >= total}
        onClick={() => change({ [name]: String(page + 1) }, false)}
      >
        Next
      </button>
    </div>
  );
}
function SourceRecords({
  data,
  params,
}: {
  data: SourcePage;
  params: Record<string, string>;
}) {
  return (
    <div className={s.sourceGrid}>
      {["Source", "Assay (original)", "PMID"].map((label) => (
        <span className={s.gridLabel} key={label}>
          {label}
        </span>
      ))}
      {data.results.map((row) => (
        <Fragment key={row.evidence_id}>
          <span>{sources[row.source] || row.source}</span>
          <span
            title={
              !row.assay_raw ? "Assay is unavailable in this view." : undefined
            }
          >
            {row.assay_raw || missing}
          </span>
          <span className={s.identifier}>
            {row.publication_url ? (
              <a href={row.publication_url} target="_blank" rel="noreferrer">
                {row.pmid_norm || row.pmid_raw}
              </a>
            ) : (
              row.pmid_raw || missing
            )}
          </span>
          {(!row.contributes_to_axis || !contributesToFilters(row, params)) && (
            <span className={s.rowState} title={row.reason_codes.join(", ")}>
              {row.contributes_to_axis
                ? contributesToFilters(row, params)
                  ? "Used for this axis · matches current filters"
                  : "Used for this axis · outside current assay/source filters"
                : "Not used for this axis under the selected network’s source-evidence rules."}
            </span>
          )}
        </Fragment>
      ))}
    </div>
  );
}
function Evidence({
  axis,
  circ,
  release,
  params,
  url,
  change,
}: {
  axis: Axis;
  circ: CircRNA;
  release: string;
  params: Record<string, string>;
  url: URLSearchParams;
  change: Change;
}) {
  const mirna = axis.mirna_symbol || axis.mirna_id,
    target = axis.mrna_symbol || axis.mrna_id,
    species = axis.species || "";
  const circPage = pageNumber(url.get("circ_evidence_page")),
    sourcePage = pageNumber(url.get("evidence_page")),
    contactPage = pageNumber(url.get("contact_page")),
    unusedPage = pageNumber(url.get("unused_page"));
  const base = `/api/circrna/bsj:${circ.bsj_id}/interactions`,
    showUnused = url.get("show_unused") === "true";
  const sites = useJson<InteractionPage>(base, {
    species,
    partner_symbol: mirna,
    partner_symbol_exact: "true",
    partner_type: "miRNA",
    evidence_class: "ago_clip_supported",
    page: circPage,
    page_size: 10,
  });
  const pair = {
    species,
    mirna_id: axis.mirna_id,
    mrna_id: axis.mrna_id,
    release_id: release,
    page_size: 10,
  };
  const records = useJson<SourcePage>("/api/v2/pair/evidence", {
    ...pair,
    contribution: "true",
    page: sourcePage,
  });
  const unused = useJson<SourcePage>(
    showUnused ? "/api/v2/pair/evidence" : null,
    { ...pair, contribution: "false", page: unusedPage },
  );
  const contacts = useJson<InteractionPage>(base, {
    species,
    partner_symbol: target,
    partner_symbol_exact: "true",
    evidence_class: "chimeric_read_supported",
    page: contactPage,
    page_size: 10,
  });
  const siteRows = exactInteractions(
      sites.data?.results || [],
      mirna,
      species,
      "mirna",
    ),
    contactRows = exactInteractions(
      contacts.data?.results || [],
      target,
      species,
      "contact",
    );
  return (
    <section className={s.evidence} aria-label="Selected axis evidence">
      <div className={s.evidenceHeading}>
        <div className={s.evidenceTitle}>
          <span className={s.caption}>Evidence for the selected axis</span>
          <span className={s.axisName}>
            {circ.circrna_id} → {mirna} → {target}
          </span>
        </div>
      </div>
      <div className={s.components}>
        <div className={s.component}>
          <span className={`${s.componentTitle} ${s.circTitle}`}>
            circRNA–miRNA component · FL-circAS
          </span>
          <span className={s.caption}>
            AGO-CLIP-supported sites of {mirna} on isoforms of {circ.circrna_id}
          </span>
          <State
            error={sites.error}
            ready={!!sites.data}
            empty={!!sites.data && !siteRows.length}
          />
          {!!siteRows.length && (
            <div className={s.circGrid}>
              {["Isoform", "Site", "AGO-CLIP support"].map((label) => (
                <span className={s.gridLabel} key={label}>
                  {label}
                </span>
              ))}
              {siteRows.map((row) => (
                <Fragment key={row.pair_id}>
                  <span
                    className={s.identifier}
                    title={`UID: ${row.isoform_uid || missing}; link: ${row.isoform_link_status}; MFE: ${row.mfe ?? missing}`}
                  >
                    {row.isoform_link_status === "linked" ? (
                      <Link to={`?tab=isoforms&isoform_id=${row.isoform_id}`}>
                        {row.isoform_id}
                      </Link>
                    ) : (
                      `${row.isoform_id ?? missing} (${row.isoform_link_status})`
                    )}
                  </span>
                  <span className={s.identifier}>
                    {row.binding_region_circ || missing}
                  </span>
                  <span
                    title={
                      row.ago_support == null
                        ? "AGO support is unavailable in this view."
                        : undefined
                    }
                  >
                    {row.ago_support ?? missing}
                  </span>
                </Fragment>
              ))}
            </div>
          )}
          {sites.data && (
            <Pager
              total={sites.data.total}
              page={circPage}
              size={10}
              change={change}
              name="circ_evidence_page"
            />
          )}
          <span className={s.note}>
            AGO dataset is not available in this view. miRNA identity is
            assigned by sequence prediction; AGO-CLIP shows occupancy only.
          </span>
        </div>
        <div className={s.component}>
          <span className={s.componentTitle}>
            miRNA–target component · source records
          </span>
          <State
            error={records.error}
            ready={!!records.data}
            empty={records.data?.total === 0}
          />
          {records.data && (
            <>
              <strong>
                Used for this axis · {recordLabel(records.data.total)}
              </strong>
              <SourceRecords data={records.data} params={params} />
              <Pager
                total={records.data.total}
                page={sourcePage}
                size={10}
                change={change}
                name="evidence_page"
              />
              {records.data.category_totals && (
                <button
                  className={s.foldButton}
                  aria-expanded={showUnused}
                  onClick={() =>
                    change(
                      {
                        show_unused: showUnused ? null : "true",
                        unused_page: null,
                      },
                      false,
                    )
                  }
                >
                  {showUnused ? "Hide" : "Show"}{" "}
                  {n(records.data.category_totals.not_used)} records not used
                  for this axis
                </button>
              )}
            </>
          )}
          {showUnused && (
            <div aria-label="Records not used for this axis">
              <State
                error={unused.error}
                ready={!!unused.data}
                empty={unused.data?.total === 0}
              />
              {unused.data && (
                <>
                  <SourceRecords data={unused.data} params={params} />
                  <Pager
                    total={unused.data.total}
                    page={unusedPage}
                    size={10}
                    change={change}
                    name="unused_page"
                  />
                </>
              )}
            </div>
          )}
          <span className={s.note}>
            A publication in both databases counts as two source groups but one
            PMID.
          </span>
        </div>
        <div className={`${s.component} ${s.contactComponent}`}>
          <span className={`${s.componentTitle} ${s.contactTitle}`}>
            Chimeric contact with {target} · CircTarget
          </span>
          <State
            error={contacts.error}
            ready={!!contacts.data}
            empty={!!contacts.data && !contactRows.length}
          />
          {contactRows.map((row) => (
            <dl className={s.contactDetails} key={row.pair_id}>
              <dt>Binding region</dt>
              <dd
                className={s.strong}
                title={
                  row.binding_region_circ ||
                  "Binding region is unavailable in this view."
                }
              >
                {bindingLabel(row.binding_region_circ)}
              </dd>
              <dt>Cell line / tissue</dt>
              <dd>{multiValueLabel(row.cell_line_tissue)}</dd>
              <dt>Reads</dt>
              <dd
                title={
                  row.chimeric_read_count == null
                    ? "Read count is unavailable in this view."
                    : undefined
                }
              >
                {row.chimeric_read_count ?? missing}
              </dd>
              <dt>Target biotype (source)</dt>
              <dd>{row.target_annotation?.raw_biotype || missing}</dd>
            </dl>
          ))}
          {contacts.data && (
            <Pager
              total={contacts.data.total}
              page={contactPage}
              size={10}
              change={change}
              name="contact_page"
            />
          )}
          <span className={s.note}>
            Contact method is not available in this view. Non-BSJ reads cannot
            tell the circle from overlapping linear{" "}
            {circ.gene_symbol || "host-gene"} transcripts.
          </span>
        </div>
      </div>
    </section>
  );
}
export default function EntryAxes() {
  const { id = "" } = useParams();
  const detail = useJson<CircRNA>(`/api/circrna/${encodeURIComponent(id)}`);
  return (
    <div className={s.page}>
      {detail.data ? (
        <Loaded key={detail.data.bsj_id} circ={detail.data} />
      ) : (
        <section className={s.content}>
          <State error={detail.error} ready={false} />
        </section>
      )}
    </div>
  );
}
function Loaded({ circ }: { circ: CircRNA }) {
  const [url, setUrl] = useSearchParams();
  const params = axisParameters(url),
    overlap = overlapValue(url),
    restricted = url.get("restricted") === "true";
  const page = pageNumber(url.get("axis_page"));
  const endpoint = `/api/v2/circrna/bsj:${circ.bsj_id}/triplets`;
  const axes = useJson<AxisPage>(params ? endpoint : null, {
    ...params,
    ...(overlap !== "all" ? { include_contact_support: "true" } : {}),
    page,
    page_size: pageSize(url.get("axis_page_size")),
  });
  const options = useJson<MirnaOptions>(
    `/api/v2/circrna/bsj:${circ.bsj_id}/mirnas`,
    {
      restricted: String(restricted),
      ...(url.get("species") ? { species: url.get("species")! } : {}),
    },
  );
  const size = pageSize(url.get("axis_page_size"));
  const change: Change = (values, clear = true) => {
    const next = new URLSearchParams(url);
    if (clear) {
      selectionKeys.forEach((key) => next.delete(key));
      next.delete("axis_page");
    }
    Object.entries(values).forEach(([key, value]) =>
      value ? next.set(key, value) : next.delete(key),
    );
    setUrl(next);
  };
  const selected = axes.data?.results.find(
    (row) =>
      (row.mirna_symbol || row.mirna_id) === url.get("selected_mirna") &&
      (row.mrna_symbol || row.mrna_id) === url.get("selected_target") &&
      row.species === url.get("selected_species"),
  );
  const choose = (row: Axis) =>
    change(
      {
        ...Object.fromEntries(selectionKeys.map((key) => [key, null])),
        selected_mirna: row.mirna_symbol || row.mirna_id,
        selected_target: row.mrna_symbol || row.mrna_id,
        selected_species: row.species,
      },
      false,
    );
  const filterValues = (key: string, all: string[]) =>
    url.has(key) ? (url.get(key) || "").split(",") : all;
  const toggle = (key: string, value: string, all: string[]) => {
    const values = filterValues(key, all).filter((v) => v !== "none");
    const next = values.includes(value)
      ? values.filter((v) => v !== value)
      : [...values, value];
    change({
      [key]: next.length === all.length ? null : next.join(",") || "none",
    });
  };
  const setOverlap = (value: string) =>
    change({
      overlap: null,
      convergence: value === "all" ? null : "true",
      bsj_supported: value === "bsj" ? "true" : null,
    });
  const download = (path: string, query: Record<string, string>) =>
    `${API_BASE}${path}?${new URLSearchParams(query)}`;
  const exportUrl = params
    ? download("/api/v2/download/axes", {
        ...params,
        circrna_id: `bsj:${circ.bsj_id}`,
        ...(axes.data ? { release_id: axes.data.release_id } : {}),
      })
    : null;
  const mirnas = options.data?.results || [];
  useEffect(() => {
    const symbol = url.get("mirna_symbol");
    if (
      options.data &&
      symbol &&
      !options.data.results.some((row) => row.symbol === symbol)
    ) {
      const next = new URLSearchParams(url);
      next.delete("mirna_symbol");
      next.delete("axis_page");
      selectionKeys.forEach((key) => next.delete(key));
      setUrl(next, { replace: true });
    }
  }, [options.data, url, setUrl]);
  const assayOptions = Object.keys(assays).filter(
    (a) => !(restricted && a === "expression_profile"),
  );
  return (
    <>
      <EntryHeader circ={circ} network={options.data} axesExport={exportUrl} />
      <section className={s.content}>
        <div className={s.contentInner}>
          <div className={s.explanation}>
            <div className={s.explanationText}>
              <strong>What this tab shows</strong>
              <span className={s.description}>
                Each row is one BSJ–miRNA–target candidate axis: an
                AGO-CLIP-supported circRNA–miRNA site joined to a miRNA–target
                record by exact mature-miRNA symbol. Support is counted
                separately for each half. Candidates do not establish a ceRNA
                mechanism.
              </span>
              <span className={s.caption}>
                Source groups count each database–publication pair; PMIDs count
                unique publications. A paper in both miRTarBase and TarBase
                gives 2 source groups and 1 PMID.
              </span>
            </div>
          </div>
          <div className={s.layout}>
            <aside className={s.filters} aria-label="Axis filters">
              <div className={s.filterHeading}>
                <strong>Filters</strong>
                <button
                  className={s.reset}
                  onClick={() => setUrl({ tab: "axes" })}
                >
                  Reset
                </button>
              </div>
              <fieldset className={s.fieldset}>
                <legend>miRNA–target assay type</legend>
                {Object.entries(assays).map(([value, label]) => (
                  <label className={s.choice} key={value}>
                    <input
                      type="checkbox"
                      disabled={restricted && value === "expression_profile"}
                      checked={
                        assayOptions.includes(value) &&
                        filterValues("assay", assayOptions).includes(value)
                      }
                      onChange={() => toggle("assay", value, assayOptions)}
                    />
                    <span>{label}</span>
                  </label>
                ))}
                <label className={s.toggle}>
                  <span>Evidence beyond profiling</span>
                  <input
                    type="checkbox"
                    role="switch"
                    checked={restricted}
                    onChange={() => {
                      const next = url
                        .get("assay")
                        ?.split(",")
                        .filter((a) => a !== "expression_profile");
                      change({
                        restricted: restricted ? null : "true",
                        assay:
                          !restricted && next
                            ? next.join(",") || "none"
                            : url.get("assay"),
                      });
                    }}
                  />
                </label>
                <span className={s.note}>
                  Keeps pairs with at least one reporter, target-RNA or
                  target-protein record.
                </span>
              </fieldset>
              <fieldset className={`${s.fieldset} ${s.divided}`}>
                <legend>Source</legend>
                {Object.entries(sources).map(([value, label]) => (
                  <label className={s.choice} key={value}>
                    <input
                      type="checkbox"
                      checked={filterValues(
                        "source",
                        Object.keys(sources),
                      ).includes(value)}
                      onChange={() =>
                        toggle("source", value, Object.keys(sources))
                      }
                    />
                    <span>{label}</span>
                  </label>
                ))}
              </fieldset>
              <fieldset className={`${s.fieldset} ${s.divided}`}>
                <legend>Chimeric-contact overlap</legend>
                {[
                  ["all", "Show all axes"],
                  ["pc", "Target has a protein-coding contact"],
                  ["bsj", "BSJ-supported contacts only"],
                ].map(([value, label]) => (
                  <label className={s.choice} key={value}>
                    <input
                      type="radio"
                      name="overlap"
                      checked={overlap === value}
                      onChange={() => setOverlap(value)}
                    />
                    <span>{label}</span>
                  </label>
                ))}
              </fieldset>
              <div className={s.textFilters}>
                <label htmlFor="axis-mirna">miRNA</label>
                <select
                  id="axis-mirna"
                  value={url.get("mirna_symbol") || ""}
                  onChange={(e) => change({ mirna_symbol: e.target.value })}
                >
                  <option value="">
                    {options.data
                      ? `All ${n(options.data.total_symbols)} miRNAs`
                      : options.error
                        ? "miRNA list unavailable"
                        : "Loading miRNAs…"}
                  </option>
                  {mirnas.map((m) => (
                    <option key={m.symbol} value={m.symbol}>
                      {m.symbol} · {n(m.axis_count)} axes
                    </option>
                  ))}
                </select>
                <span className={s.note}>
                  Counts cover this circRNA in the selected network, before
                  table filters.
                </span>
                {options.error && <span role="alert">{options.error}</span>}
                <label htmlFor="axis-target">Target</label>
                <input
                  id="axis-target"
                  type="search"
                  placeholder="Gene symbol"
                  value={url.get("mrna_symbol") || ""}
                  onChange={(e) => change({ mrna_symbol: e.target.value })}
                />
              </div>
            </aside>
            <div className={s.results}>
              <div className={s.toolbar}>
                {axes.data && (
                  <>
                    <span className={s.total}>{n(axes.data.total)} axes</span>
                    <span className={s.description}>
                      {n(axes.data.relation_total)} targets · of{" "}
                      {n(options.data?.total_axes)} axes for this circRNA
                    </span>
                  </>
                )}
                {overlap !== "all" && (
                  <button
                    className={s.filterTag}
                    onClick={() => setOverlap("all")}
                  >
                    {overlap === "bsj"
                      ? "BSJ-supported contact overlap"
                      : "Protein-coding contact overlap"}{" "}
                    <span aria-hidden="true">×</span>
                  </button>
                )}
                <div className={s.spacer} />
                <label className={s.pageSize}>
                  Rows{" "}
                  <select
                    aria-label="Axes per page"
                    value={size}
                    onChange={(e) => change({ axis_page_size: e.target.value })}
                  >
                    {[25, 50, 100].map((value) => (
                      <option key={value}>{value}</option>
                    ))}
                  </select>
                </label>
                {axes.data && exportUrl && (
                  <a
                    className={`${s.button} ${s.smallButton} ${s.dark}`}
                    href={exportUrl}
                  >
                    Export {n(axes.data.total)} axes · TSV
                  </a>
                )}
              </div>
              {params ? (
                <State
                  error={axes.error}
                  ready={!!axes.data}
                  empty={axes.data?.total === 0}
                />
              ) : (
                <p>Select at least one assay type and one source.</p>
              )}
              {!!axes.data?.results.length && (
                <div className={s.tableWrap}>
                  <table className={s.table}>
                    <thead title="Support counts describe the full selected network pair. Filters select pairs without redefining these counts.">
                      <tr>
                        <th rowSpan={2}>Target</th>
                        <th rowSpan={2}>miRNA</th>
                        <th
                          colSpan={2}
                          scope="colgroup"
                          className={s.circGroup}
                        >
                          circRNA–miRNA support
                        </th>
                        <th
                          colSpan={3}
                          scope="colgroup"
                          className={s.targetGroup}
                        >
                          miRNA–target support
                        </th>
                        <th rowSpan={2} className={s.groupStart}>
                          Assay groups
                        </th>
                        <th rowSpan={2}>Contact</th>
                        <th rowSpan={2} className={s.detailsHeading}>
                          <span className={s.srOnly}>Details</span>
                        </th>
                      </tr>
                      <tr>
                        {[
                          "Records",
                          "Isoform models",
                          "Records",
                          "Source groups",
                          "PMIDs",
                        ].map((label, i) => (
                          <th
                            key={i}
                            className={`${s.subhead} ${i === 0 || i === 2 ? s.groupStart : ""}`}
                          >
                            {label}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {axes.data.results.map((row) => (
                        <tr
                          key={`${row.species}/${row.mirna_id}/${row.mrna_id}`}
                          className={selected === row ? s.selected : ""}
                        >
                          <td className={`${s.identifier} ${s.strong}`}>
                            {row.mrna_symbol || row.mrna_id}
                          </td>
                          <td className={s.identifier}>
                            {row.mirna_symbol || row.mirna_id}
                          </td>
                          {[
                            row.circ_evidence_records,
                            row.unique_isoform_count,
                            row.evidence_row_count,
                            row.evidence_group_count,
                            row.distinct_pmid_count,
                          ].map((value, i) => (
                            <td
                              key={i}
                              className={`${s.numeric} ${i === 0 || i === 2 ? s.groupStart : ""}`}
                            >
                              {n(value)}
                            </td>
                          ))}
                          <td className={`${s.groupStart} ${s.numeric}`}>
                            {row.contributing_evidence_classes
                              .map((a) => assays[a] || a)
                              .join(", ")}
                          </td>
                          <td>
                            {overlap !== "all" ? (
                              row.contact_bsj_support ? (
                                <span className={s.contactBadge}>
                                  <span
                                    className={`${s.contactMarker} ${row.contact_bsj_support === "BSJ-supported" ? s.supported : ""}`}
                                  />
                                  {row.contact_bsj_support}
                                </span>
                              ) : (
                                <span title="Contact support is unavailable">
                                  —
                                </span>
                              )
                            ) : (
                              <span className={s.caption}>Not assessed</span>
                            )}
                          </td>
                          <td>
                            <button
                              className={s.expand}
                              aria-label={`Show evidence for ${row.mirna_symbol || row.mirna_id} → ${row.mrna_symbol || row.mrna_id}`}
                              aria-expanded={selected === row}
                              onClick={() => choose(row)}
                            >
                              {selected === row ? "▴" : "▾"}
                            </button>
                          </td>
                        </tr>
                      ))}
                      {axes.data.total > size && (
                        <tr>
                          <td colSpan={10} className={s.pagination}>
                            <button
                              disabled={page <= 1}
                              onClick={() =>
                                change({ axis_page: String(page - 1) })
                              }
                            >
                              Previous
                            </button>
                            Page {page} of {Math.ceil(axes.data.total / size)} ·{" "}
                            {n(Math.max(0, axes.data.total - page * size))} more
                            axes{" "}
                            <button
                              disabled={page * size >= axes.data.total}
                              onClick={() =>
                                change({ axis_page: String(page + 1) })
                              }
                            >
                              Next
                            </button>
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              )}
              {selected && axes.data && params && (
                <Evidence
                  axis={selected}
                  circ={circ}
                  release={axes.data.release_id}
                  params={params}
                  url={url}
                  change={change}
                />
              )}
              <div className={s.interpretation}>
                <strong>Interpretation</strong>
                <span className={s.description}>
                  Contact and candidate records can originate from different
                  samples and studies. A shared target does not establish that
                  both relationships occur in the same biological context.
                </span>
              </div>
            </div>
          </div>
        </div>
      </section>
    </>
  );
}
