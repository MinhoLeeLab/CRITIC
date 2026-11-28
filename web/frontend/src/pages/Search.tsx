import { useEffect, useState } from "react";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import { API_BASE } from "../api/client";
import { useJson } from "../features/entryAxes/useJson";
import {
  numberText as n,
  pageNumber,
  pageSize,
} from "../features/entryAxes/model";
import { assemblyLabel } from "../features/entryAxes/display";
import { Results, Suggestion, searchFilters } from "../features/search/model";
import { useSearchSubmit } from "../features/search/useSearchSubmit";
import s from "../features/search/Search.module.css";
const evidence: Record<string, string> = {
  predicted_only: "Predicted-only",
  ago_clip_supported: "AGO-CLIP-supported",
  chimeric_read_supported: "Chimeric-read",
};
const availability: Record<string, string> = {
  has_isoform: "Has isoform models",
  has_interaction: "Has interaction records",
  has_axes: "Has candidate axes",
  has_chimeric: "Has chimeric contacts",
};
export default function Search() {
  const [url, setUrl] = useSearchParams(),
    location = useLocation(),
    { submit, message } = useSearchSubmit();
  const query = url.get("q") || "",
    species = url.get("species") || "",
    page = pageNumber(url.get("page")),
    size = pageSize(url.get("rows"));
  const [draft, setDraft] = useState(query),
    [debounced, setDebounced] = useState(""),
    [open, setOpen] = useState(false),
    [active, setActive] = useState(-1);
  const filters = searchFilters(url),
    sort = url.get("sort_by") || "circrna_id",
    order = url.get("sort_order") || "asc";
  const results = useJson<Results>("/api/search/results", {
    ...filters,
    page,
    page_size: size,
    sort_by: sort,
    sort_order: order,
    include_evidence_counts: "true",
  });
  // Optional requests start after the primary result settles, preserving its priority.
  const facets = useJson<{ counts: Record<string, Record<string, number>> }>(
    results.data ? "/api/search/facets" : null,
    filters,
  );
  const suggestions = useJson<{ results: Suggestion[] }>(
    open &&
      (debounced.match(/[\p{L}\p{N}]/gu) || []).length >= 2 &&
      draft === debounced
      ? "/api/search/suggestions"
      : null,
    { q: debounced, ...(species ? { species } : {}) },
  );
  const choices = suggestions.data?.results || [];
  const resolution = (
    location.state as {
      resolution?: {
        message: string;
        candidates?: { bsj_id: number; circrna_id: string; species: string }[];
      };
    } | null
  )?.resolution;
  useEffect(() => {
    setDraft(query);
    setOpen(false);
    setActive(-1);
  }, [query, location.key]);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(draft), 150);
    setActive(-1);
    return () => clearTimeout(timer);
  }, [draft, species]);
  const update = (values: Record<string, string | null>, reset = true) => {
    const next = new URLSearchParams(url);
    if (reset) next.delete("page");
    Object.entries(values).forEach(([k, v]) =>
      v ? next.set(k, v) : next.delete(k),
    );
    setUrl(next);
  };
  const run = (value = draft, sp = species) => {
    setOpen(false);
    void submit(value, sp);
  };
  const selected = Array.from(
    new Set(
      [
        ...(filters.evidence_classes || "").split(","),
        filters.evidence_class || "",
      ].filter(Boolean),
    ),
  );
  const toggleEvidence = (key: string) => {
    const next = selected.includes(key)
      ? selected.filter((v) => v !== key)
      : [...selected, key];
    update({
      evidence_classes: next.join(","),
      evidence_class: null,
      evidence: null,
    });
  };
  const facet = (group: string, key: string) => {
    const value = facets.data?.counts[group]?.[key];
    return (
      <span
        className={s.facetCount}
        title={
          facets.error || (!facets.data ? "Facet counts pending" : undefined)
        }
      >
        {value == null ? "—" : n(value)}
      </span>
    );
  };
  const sortBy = (key: string) =>
    update({
      sort_by: key,
      sort_order: sort === key && order === "asc" ? "desc" : "asc",
    });
  return (
    <div className={s.page}>
      <section className={s.hero}>
        <div className={s.inner}>
          <div className={s.titleRow}>
            <div>
              <h1>Search the catalog</h1>
              <p>
                Search by circRNA identifier, circBase alias, gene symbol or
                genomic-location prefix. Primary identifiers and preserved
                aliases resolve to a shared BSJ identity.
              </p>
            </div>
          </div>
          <div className={s.cards}>
            {[
              ["circAtlas ID", "hsa-CDR1_0001"],
              ["circBase alias", "hsa_circ_0001946"],
              ["Gene symbol", "BARD1"],
              ["Genomic location prefix", "chr2:2147"],
            ].map(([label, value]) => (
              <button
                type="button"
                key={label}
                className={draft === value ? s.selectedCard : ""}
                onClick={() => {
                  setDraft(value);
                  setOpen(true);
                  document.getElementById("catalog-query")?.focus();
                }}
              >
                <strong>{label}</strong>
                <span>{value}</span>
              </button>
            ))}
          </div>
          <form
            className={s.searchForm}
            onSubmit={(e) => {
              e.preventDefault();
              run();
            }}
          >
            <div className={s.species} role="group" aria-label="Species">
              {[
                ["", "All"],
                ["Homo sapiens", "Human · GRCh38"],
                ["Mus musculus", "Mouse · GRCm38"],
              ].map(([value, label]) => (
                <button
                  type="button"
                  aria-pressed={species === value}
                  className={species === value ? s.active : ""}
                  key={value}
                  title={
                    value === "Homo sapiens"
                      ? "hg38"
                      : value === "Mus musculus"
                        ? "mm10"
                        : undefined
                  }
                  onClick={() => {
                    setOpen(false);
                    update({ species: value });
                  }}
                >
                  {label}
                </button>
              ))}
            </div>
            <div className={s.queryBox}>
              <div className={s.inputWrap}>
                <svg
                  width="20"
                  height="20"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="#6B7280"
                  strokeWidth="2"
                  aria-hidden="true"
                >
                  <circle cx="11" cy="11" r="7" />
                  <path d="M20 20l-3.5-3.5" />
                </svg>
                <input
                  id="catalog-query"
                  role="combobox"
                  aria-label="Search query"
                  aria-expanded={open}
                  aria-controls="catalog-suggestions"
                  aria-autocomplete="list"
                  aria-activedescendant={
                    open && active >= 0 ? `suggestion-${active}` : undefined
                  }
                  value={draft}
                  onFocus={() => setOpen(true)}
                  onBlur={() => setOpen(false)}
                  onChange={(e) => {
                    setDraft(e.target.value);
                    setOpen(true);
                  }}
                  onKeyDown={(e) => {
                    if (e.key === "Escape") {
                      setOpen(false);
                      setActive(-1);
                    } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
                      e.preventDefault();
                      setOpen(true);
                      setActive((i) =>
                        choices.length
                          ? (i +
                              (e.key === "ArrowDown" ? 1 : -1) +
                              choices.length) %
                            choices.length
                          : -1,
                      );
                    } else if (
                      e.key === "Enter" &&
                      open &&
                      active >= 0 &&
                      choices[active]
                    ) {
                      e.preventDefault();
                      run(choices[active].symbol, choices[active].species);
                    }
                  }}
                />
              </div>
              {open && (draft.match(/[\p{L}\p{N}]/gu) || []).length >= 2 && (
                <div
                  className={s.suggestions}
                  id="catalog-suggestions"
                  role="listbox"
                  aria-label="Suggestions"
                >
                  <span>Suggestions</span>
                  {choices.map((item, i) => (
                    <button
                      type="button"
                      role="option"
                      id={`suggestion-${i}`}
                      aria-selected={i === active}
                      key={`${item.kind}/${item.symbol}/${item.species}`}
                      className={i === active ? s.selectedOption : ""}
                      onMouseDown={(e) => e.preventDefault()}
                      onClick={() => run(item.symbol, item.species)}
                    >
                      <strong>{item.kind}</strong>
                      <code>{item.symbol}</code>
                      <small>
                        {item.species === "Homo sapiens" ? "Human" : "Mouse"}
                      </small>
                    </button>
                  ))}
                  {suggestions.error ? (
                    <span>
                      Suggestions unavailable. You can still submit the search.
                    </span>
                  ) : !suggestions.data ? (
                    <span>Loading suggestions…</span>
                  ) : !choices.length ? (
                    <span>No prefix suggestions.</span>
                  ) : null}
                  <span>↑↓ to move · Enter to open · Esc to close</span>
                </div>
              )}
            </div>
            <button className={s.searchButton} type="submit">
              Search
            </button>
          </form>
          {message && <p role="alert">{message}</p>}
        </div>
      </section>
      <section className={s.content}>
        <div className={s.layout}>
          <aside className={s.sidebar} aria-label="Filters">
            <div className={s.filterTitle}>
              <strong>Filters</strong>
              <button
                onClick={() => {
                  const next = new URLSearchParams();
                  if (query) next.set("q", query);
                  if (species) next.set("species", species);
                  setUrl(next);
                }}
              >
                Clear all
              </button>
            </div>
            <fieldset>
              <legend>Annotation coverage</legend>
              {Object.entries(availability).map(([key, label]) => (
                <label key={key}>
                  <input
                    type="checkbox"
                    checked={url.get(key) === "true"}
                    onChange={(e) =>
                      update({ [key]: e.target.checked ? "true" : null })
                    }
                  />
                  <span>{label}</span>
                  {facet("availability", key)}
                </label>
              ))}
            </fieldset>
            <fieldset>
              <legend>Evidence class</legend>
              {Object.entries(evidence).map(([key, label]) => (
                <label key={key}>
                  <input
                    type="checkbox"
                    checked={selected.includes(key)}
                    onChange={() => toggleEvidence(key)}
                  />
                  <span className={`${s.marker} ${s[key]}`} />
                  <span>{label}</span>
                  {facet("evidence", key)}
                </label>
              ))}
            </fieldset>
            <fieldset>
              <legend>Mapping status</legend>
              <label>
                <input
                  type="checkbox"
                  checked={url.get("mapping") === "unresolved"}
                  onChange={(e) =>
                    update({ mapping: e.target.checked ? "unresolved" : null })
                  }
                />
                <span>Unresolved (kept with status)</span>
                {facet("mapping", "unresolved")}
              </label>
              <p>
                Aliases are identifier matches, independent of mapping status.
              </p>
            </fieldset>
            {facets.error && (
              <p role="status">
                Facet counts unavailable. Filters and results remain available.
              </p>
            )}
          </aside>
          <div className={s.results}>
            <div className={s.interpretation} role="status">
              <svg
                width="18"
                height="18"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.8"
                aria-hidden="true"
              >
                <circle cx="12" cy="12" r="9" />
                <path d="M12 11v6m0-10v1" />
              </svg>
              <span>
                {!query
                  ? "Showing catalog entries matching your filters."
                  : results.data?.interpretation.startsWith(
                        "Genomic-location prefix",
                      )
                    ? `Showing BSJ start coordinates beginning with “${query}”. This is a coordinate-prefix search.`
                    : results.data?.interpretation.startsWith(
                          "Exact chromosome query",
                        )
                      ? `Showing entries on chromosome “${query}”.`
                      : `Showing identifiers, aliases and host genes containing “${query}”.`}{" "}
                Explicitly unresolved coordinate records retain their status
                rather than being presented as validated mappings.
              </span>
            </div>
            {resolution && (
              <div className={s.resolution} role="status">
                {resolution.message}
                {resolution.candidates?.map((row) => (
                  <div key={row.bsj_id}>
                    <Link
                      to={`/circrna/bsj:${row.bsj_id}?tab=isoforms&via_alias=${encodeURIComponent(query)}`}
                    >
                      {row.circrna_id}
                    </Link>{" "}
                    · {row.species}
                  </div>
                ))}
              </div>
            )}
            {results.error ? (
              <p role="alert">{results.error}</p>
            ) : !results.data ? (
              <p role="status">Loading search results…</p>
            ) : (
              <>
                <div className={s.resultToolbar}>
                  <strong>
                    {n(results.data.total)} BSJ{" "}
                    {results.data.total === 1 ? "entry" : "entries"}
                  </strong>
                  <span>
                    {query ? `for “${query}”` : "All queries"} ·{" "}
                    {species === "Homo sapiens"
                      ? "Human"
                      : species === "Mus musculus"
                        ? "Mouse"
                        : "All species"}
                  </span>
                  {Object.entries(availability)
                    .filter(([key]) => url.get(key) === "true")
                    .map(([key, label]) => (
                      <button
                        className={s.chip}
                        key={key}
                        onClick={() => update({ [key]: null })}
                      >
                        {label} ×
                      </button>
                    ))}
                  <a
                    className={s.export}
                    href={`${API_BASE}/api/search/export?${new URLSearchParams(filters)}`}
                  >
                    Export results · TSV
                  </a>
                </div>
                <div className={s.tableWrap}>
                  <table aria-label="Search results">
                    <thead>
                      <tr>
                        <th>
                          <button onClick={() => sortBy("circrna_id")}>
                            circRNA ID ↕
                          </button>
                        </th>
                        <th>circBase alias</th>
                        <th>
                          Location
                          {species === "Homo sapiens"
                            ? " (GRCh38)"
                            : species === "Mus musculus"
                              ? " (GRCm38)"
                              : " / assembly"}
                        </th>
                        <th>
                          <button onClick={() => sortBy("isoform_count")}>
                            Isoforms ↕
                          </button>
                        </th>
                        <th>
                          <button onClick={() => sortBy("interaction_count")}>
                            Interaction records ↕
                          </button>
                        </th>
                        <th>
                          <button onClick={() => sortBy("cerna_axis_count")}>
                            ceRNA axes ↕
                          </button>
                        </th>
                        <th>Mapping</th>
                      </tr>
                    </thead>
                    <tbody>
                      {results.data.results.map((row) => (
                        <tr key={row.bsj_id}>
                          <td>
                            {row.circrna_id ? (
                              <Link
                                to={`/circrna/${encodeURIComponent(row.circrna_id)}?tab=isoforms${row.matched_aliases.includes(query) ? "&via_alias=" + encodeURIComponent(query) : ""}`}
                              >
                                {row.circrna_id}
                              </Link>
                            ) : (
                              <span title="No queryable entry identifier">
                                —
                              </span>
                            )}
                          </td>
                          <td>
                            {row.circrna_id_alt || "—"}
                            {row.matched_aliases.length > 0 && (
                              <small title={row.matched_aliases.join(", ")}>
                                Alias match
                              </small>
                            )}
                          </td>
                          <td>
                            {row.chr && row.bsj_start != null
                              ? `${row.chr}:${n(row.bsj_start)}–${n(row.bsj_end)} ${row.strand || ""}`
                              : "Coordinates unavailable"}
                            {!species && (
                              <small title={row.genome_assembly || undefined}>
                                {assemblyLabel(row.genome_assembly)} ·{" "}
                                {row.species}
                              </small>
                            )}
                          </td>
                          <td>{n(row.isoform_count)}</td>
                          <td>
                            {n(row.interaction_count)}
                            {row.interaction_count ===
                            0 ? null : row.evidence_counts ? (
                              <>
                                <div
                                  className={s.evidenceBar}
                                  aria-label={Object.entries(
                                    row.evidence_counts,
                                  )
                                    .map(
                                      ([key, value]) =>
                                        `${evidence[key]}: ${n(value)}`,
                                    )
                                    .join("; ")}
                                >
                                  {row.interaction_count! > 0 &&
                                    Object.entries(row.evidence_counts).map(
                                      ([key, value]) => (
                                        <i
                                          key={key}
                                          className={s[key]}
                                          style={{
                                            width: `${(100 * value) / row.interaction_count!}%`,
                                          }}
                                          title={`${evidence[key]}: ${n(value)}`}
                                        />
                                      ),
                                    )}
                                </div>
                                {row.interaction_count === 0 && (
                                  <small>No interaction records</small>
                                )}
                              </>
                            ) : (
                              <small>Evidence breakdown unavailable</small>
                            )}
                          </td>
                          <td>{n(row.cerna_axis_count)}</td>
                          <td>
                            {row.coordinate_status === "unresolved" ? (
                              <span
                                className={s.unresolved}
                                title={row.mapping_status
                                  ?.map((v) => v.reason)
                                  .join(", ")}
                              >
                                Unresolved
                              </span>
                            ) : (
                              <span title={row.coordinate_status_note}>—</span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {!results.data.total && (
                  <p>No BSJ entries match these conditions.</p>
                )}
                <div className={s.tableFooter}>
                  <div className={s.legend}>
                    {results.data.results.some(
                      (r) => r.evidence_counts && !!r.interaction_count,
                    ) &&
                      Object.entries(evidence).map(([key, label]) => (
                        <span key={key}>
                          <i className={`${s.marker} ${s[key]}`} />
                          {label}
                        </span>
                      ))}
                  </div>
                  <div className={s.pagination}>
                    <label>
                      Rows{" "}
                      <select
                        aria-label="Search rows"
                        value={size}
                        onChange={(e) => update({ rows: e.target.value })}
                      >
                        {[25, 50, 100].map((v) => (
                          <option key={v}>{v}</option>
                        ))}
                      </select>
                    </label>
                    {results.data.total > size && (
                      <>
                        <button
                          aria-label="Previous page"
                          disabled={page <= 1}
                          onClick={() =>
                            update({ page: String(page - 1) }, false)
                          }
                        >
                          ‹
                        </button>
                        <span>
                          {page} / {Math.ceil(results.data.total / size)}
                        </span>
                        <button
                          aria-label="Next page"
                          disabled={page * size >= results.data.total}
                          onClick={() =>
                            update({ page: String(page + 1) }, false)
                          }
                        >
                          ›
                        </button>
                      </>
                    )}
                  </div>
                </div>
              </>
            )}
            <div className={s.share}>
              <strong>Shareable searches</strong>
              <span>
                Query, species and filters live in the URL. Copy the address bar
                to share or bookmark this exact result set.
              </span>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
