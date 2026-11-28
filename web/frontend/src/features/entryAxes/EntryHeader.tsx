import { assemblyLabel } from "./display";
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { CircRNA, API_BASE } from "../../api/client";
import {
  AxisPage,
  InteractionPage,
  MirnaOptions,
  axisParameters,
  overlapValue,
  numberText as n,
} from "./model";
import { useJson } from "./useJson";
import s from "./EntryAxes.module.css";
const missing = "Not provided";
export default function EntryHeader({
  circ,
  network,
  axesExport,
}: {
  circ: CircRNA;
  network?: MirnaOptions | null;
  axesExport?: string | null;
}) {
  const [url] = useSearchParams();
  const tab = url.get("tab") || "isoforms",
    axesTab = ["axes", "triplets"].includes(tab),
    restricted = url.get("restricted") === "true";
  const contactActive = axesTab && overlapValue(url) !== "all";
  const [menu, setMenu] = useState(false),
    [copyState, setCopyState] = useState("");
  const endpoint = `/api/v2/circrna/bsj:${circ.bsj_id}/triplets`;
  const contactCount = useJson<InteractionPage>(
    `/api/circrna/bsj:${circ.bsj_id}/interactions`,
    { evidence_class: "chimeric_read_supported", page_size: 1 },
  );
  const overlapCount = useJson<AxisPage>(endpoint, {
    convergence: "true",
    restricted: String(restricted),
    page_size: 1,
  });
  const fallbackOptions = useJson<MirnaOptions>(
    restricted && network === undefined
      ? `/api/v2/circrna/bsj:${circ.bsj_id}/mirnas`
      : null,
    { restricted: "true" },
  );
  const selectedNetwork = network ?? fallbackOptions.data;
  const fullCount = useJson<AxisPage>(restricted ? endpoint : null, {
    restricted: "true",
    page_size: 1,
  });
  const copy = async (value: string) => {
    try {
      await navigator.clipboard.writeText(value);
      setCopyState("Copied");
    } catch {
      setCopyState("Copy failed. Copy the address from your browser.");
    }
  };
  const download = (path: string, query: Record<string, string>) =>
    `${API_BASE}${path}?${new URLSearchParams(query)}`;
  const filters = axisParameters(url);
  const exportUrl =
    axesExport === undefined
      ? filters
        ? download("/api/v2/download/axes", {
            ...filters,
            circrna_id: `bsj:${circ.bsj_id}`,
          })
        : null
      : axesExport;
  const tabLink = (value: string) => {
    const next = new URLSearchParams(url);
    next.set("tab", value);
    return "?" + next.toString();
  };
  return (
    <section className={s.entryHeader}>
      <div className={s.headerInner}>
        <nav className={s.breadcrumb} aria-label="Breadcrumb">
          <Link to="/search">Search</Link>
          <span>/</span>
          <Link
            to={`/search?q=${encodeURIComponent(circ.gene_symbol || circ.circrna_id)}`}
          >
            {circ.gene_symbol || "Entry"}
          </Link>
          <span>/</span>
          <strong>{circ.circrna_id}</strong>
        </nav>
        <div className={s.headingRow}>
          <div className={s.identity}>
            <div className={s.titleRow}>
              <h1>{circ.circrna_id}</h1>
              <button
                className={s.copyId}
                aria-label="Copy circRNA ID"
                onClick={() => copy(circ.circrna_id)}
              >
                <svg
                  width="16"
                  height="16"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="#4B5563"
                  strokeWidth="2"
                >
                  <rect x="8" y="8" width="12" height="12" rx="2" />
                  <path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3" />
                </svg>
              </button>
              <span className={s.badge}>
                {circ.species === "Homo sapiens"
                  ? "Human"
                  : circ.species === "Mus musculus"
                    ? "Mouse"
                    : circ.species || missing}
              </span>
              <span
                className={s.badge}
                title={circ.genome_assembly || undefined}
              >
                {assemblyLabel(circ.genome_assembly)}
              </span>
              {circ.coordinate_status === "unresolved" && (
                <span
                  className={`${s.badge} ${s.unresolved}`}
                  title={circ.coordinate_status_note}
                >
                  Mapping unresolved
                </span>
              )}
            </div>
            {(() => {
              const alias = url.get("via_alias") || circ.queried_identifier;
              return alias &&
                alias !== circ.circrna_id &&
                circ.queryable_aliases?.includes(alias) ? (
                <p className={s.caption}>
                  Alias {alias} → {circ.circrna_id}
                </p>
              ) : null;
            })()}
            <dl className={s.metadata}>
              <div>
                <dt>Location</dt>
                <dd className={s.mono}>
                  {circ.chr || missing}:{n(circ.bsj_start)}–{n(circ.bsj_end)} (
                  {circ.strand || missing})
                </dd>
              </div>
              <div>
                <dt>Host gene</dt>
                <dd className={s.strong}>{circ.gene_symbol || missing}</dd>
              </div>
              <div>
                <dt>circBase alias</dt>
                <dd className={s.mono}>{circ.circrna_id_alt || missing}</dd>
              </div>
            </dl>
          </div>
          <div className={s.actions}>
            <button
              className={s.button}
              onClick={() => copy(window.location.href)}
            >
              Copy link
            </button>
            <div className={s.download}>
              <button
                className={`${s.button} ${s.dark}`}
                aria-expanded={menu}
                onClick={() => setMenu(!menu)}
              >
                Download ▾
              </button>
              {menu && (
                <div className={s.downloadMenu} aria-label="Entry downloads">
                  <a
                    href={download("/api/download/circrna", {
                      circrna_id: `bsj:${circ.bsj_id}`,
                    })}
                  >
                    Catalog TSV · this circRNA
                  </a>
                  <a
                    href={download("/api/download/interactions", {
                      circrna_id: `bsj:${circ.bsj_id}`,
                    })}
                  >
                    Interactions TSV · all entry records
                  </a>
                  {exportUrl && (
                    <a href={exportUrl}>Axes TSV · current axis filters</a>
                  )}
                  <a href={`${API_BASE}/api/circrna/bsj:${circ.bsj_id}/fasta`}>
                    FASTA · all entry isoforms
                  </a>
                </div>
              )}
            </div>
            {copyState && <span role="status">{copyState}</span>}
          </div>
        </div>
        <div className={s.tiles}>
          {[
            [
              "Full-length isoforms",
              n(circ.isoform_count),
              "FL-circAS isoform records",
            ],
            [
              "Interaction records",
              n(circ.interaction_count),
              contactCount.data
                ? `incl. ${n(contactCount.data.total)} chimeric-contact`
                : contactCount.error || "Loading chimeric-contact count…",
            ],
            [
              "Candidate ceRNA axes",
              n(
                selectedNetwork?.total_axes ??
                  (restricted ? fullCount.data?.total : circ.cerna_axis_count),
              ),
              `${n(selectedNetwork?.total_symbols ?? (restricted ? undefined : circ.cerna_mirna_count))} miRNAs · ${n(restricted ? fullCount.data?.relation_total : circ.cerna_mrna_count)} targets`,
            ],
            [
              "Contact-graph overlap",
              n(overlapCount.data?.total),
              overlapCount.data
                ? `axes · ${n(overlapCount.data.relation_total)} targets`
                : overlapCount.error || "Loading main/default overlap…",
            ],
          ].map(([label, value, note]) => (
            <div
              className={s.tile}
              key={label}
              title="Selected network summary"
            >
              <span className={s.tileLabel}>{label}</span>
              <span className={s.tileValue}>{value}</span>
              <span className={s.tileNote}>{note}</span>
            </div>
          ))}
        </div>
        <nav className={s.tabs} aria-label="Entry sections">
          <Link
            className={`${s.tab} ${!axesTab && tab !== "interactions" ? s.activeTab : ""}`}
            to={tabLink("isoforms")}
          >
            Full-length isoforms{" "}
            <span className={s.tabCount}>{n(circ.isoform_count)}</span>
          </Link>
          <Link
            className={`${s.tab} ${tab === "interactions" ? s.activeTab : ""}`}
            to={tabLink("interactions")}
          >
            Interactions{" "}
            <span className={s.tabCount}>{n(circ.interaction_count)}</span>
          </Link>
          <Link
            className={`${s.tab} ${axesTab && !contactActive ? s.activeTab : ""}`}
            to={(() => {
              const next = new URLSearchParams(url);
              next.set("tab", "axes");
              ["overlap", "convergence", "bsj_supported"].forEach((k) =>
                next.delete(k),
              );
              return "?" + next;
            })()}
          >
            Candidate ceRNA axes{" "}
            <span className={s.tabCount}>
              {n(
                selectedNetwork?.total_axes ??
                  (restricted ? fullCount.data?.total : circ.cerna_axis_count),
              )}
            </span>
          </Link>
          <Link
            className={`${s.tab} ${contactActive ? s.activeTab : ""}`}
            to={(() => {
              const next = new URLSearchParams(url);
              next.set("tab", "axes");
              next.set("overlap", "protein-coding");
              next.delete("bsj_supported");
              return "?" + next;
            })()}
          >
            Contact overlap{" "}
            <span className={s.tabCount}>{n(overlapCount.data?.total)}</span>
          </Link>
        </nav>
      </div>
    </section>
  );
}
