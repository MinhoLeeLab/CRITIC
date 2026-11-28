import {
  assemblyLabel,
  bindingLabel,
  multiValueLabel,
  records,
} from "../entryAxes/display";
import { useEffect, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { api, API_BASE, CircRNA } from "../../api/client";
import EntryHeader from "../entryAxes/EntryHeader";
import {
  InteractionPage,
  numberText as n,
  pageNumber,
  pageSize,
} from "../entryAxes/model";
import { useJson } from "../entryAxes/useJson";
import {
  Isoform,
  parseExons,
  storedFastaRecord,
  direction,
  tissueLabel,
  tissueValues,
  compressedAxis,
} from "./model";
import shared from "../entryAxes/EntryAxes.module.css";
import s from "./EntryIsoforms.module.css";
const missing = "—";
const evidence: Record<string, { label: string; marker: string }> = {
  predicted_only: { label: "Predicted-only", marker: s.predicted },
  ago_clip_supported: { label: "AGO-CLIP-supported", marker: s.ago },
  chimeric_read_supported: { label: "Chimeric-read", marker: s.chimeric },
};
export default function EntryIsoforms() {
  const { id = "" } = useParams();
  const detail = useJson<CircRNA>(`/api/circrna/${encodeURIComponent(id)}`);
  return (
    <div className={shared.page}>
      {detail.data ? (
        <Loaded key={detail.data.bsj_id} circ={detail.data} />
      ) : (
        <div className={s.content}>
          {detail.error ? (
            <p role="alert">{detail.error}</p>
          ) : (
            <p role="status">Loading…</p>
          )}
        </div>
      )}
    </div>
  );
}
function Loaded({ circ }: { circ: CircRNA }) {
  const [url, setUrl] = useSearchParams(),
    [message, setMessage] = useState("");
  const fasta = useRef<Promise<string> | null>(null);
  const models = useJson<Isoform[]>(`/api/circrna/bsj:${circ.bsj_id}/isoforms`);
  const interactionRef = useRef<HTMLDivElement>(null);
  const update = (values: Record<string, string | null>) => {
    const next = new URLSearchParams(url);
    Object.entries(values).forEach(([k, v]) =>
      v ? next.set(k, v) : next.delete(k),
    );
    if ("iso_page" in values) next.delete("isoform_id");
    setUrl(next);
  };
  useEffect(() => {
    if (url.get("tab") === "interactions")
      interactionRef.current?.scrollIntoView({ block: "start" });
  }, [url]);
  const all = models.data || [],
    tech = url.get("tech") || "",
    tissue = url.get("tissue") || "",
    hideShort = url.get("hide_short") === "true",
    hasSequence = url.get("has_sequence") !== "false";
  const ascending = url.get("iso_order") === "asc",
    size = pageSize(url.get("iso_rows"));
  const compressed = compressedAxis(all, circ.bsj_start, circ.bsj_end);
  const filtered = all
    .filter(
      (row) =>
        (!tech || row.detection_tech === tech) &&
        (!tissue || tissueValues(row.expressed_in).includes(tissue)) &&
        (!hideShort ||
          (row.isoform_length != null && row.isoform_length >= 200)) &&
        (!hasSequence || !!row.sequence),
    )
    .sort((a, b) =>
      a.isoform_length == null
        ? b.isoform_length == null
          ? 0
          : 1
        : b.isoform_length == null
          ? -1
          : (ascending ? 1 : -1) * (a.isoform_length - b.isoform_length),
    );
  const showAll = url.get("show_all_exons") === "true",
    tracks = showAll ? filtered : filtered.slice(0, 4),
    isoPage = pageNumber(url.get("iso_page"));
  useEffect(() => {
    const id = url.get("isoform_id");
    if (!models.data || !id) return;
    const index = filtered.findIndex((row) => String(row.isoform_id) === id);
    if (index >= 0 && Math.floor(index / size) + 1 !== isoPage) {
      const next = new URLSearchParams(url);
      next.set("iso_page", String(Math.floor(index / size) + 1));
      setUrl(next, { replace: true });
    }
  }, [models.data, filtered, isoPage, url, setUrl, size]);
  const visible = filtered.slice((isoPage - 1) * size, isoPage * size);
  const copy = async (row: Isoform) => {
    try {
      if (!row.sequence) throw new Error("No stored sequence.");
      await navigator.clipboard.writeText(row.sequence);
      setMessage(`Copied sequence for ${row.isoform_id}`);
    } catch {
      setMessage("Unable to copy the stored sequence.");
    }
  };
  const downloadOne = async (row: Isoform) => {
    try {
      if (!fasta.current)
        fasta.current = api
          .get<string>(`/api/circrna/bsj:${circ.bsj_id}/fasta`, {
            responseType: "text",
          })
          .then((r) => r.data)
          .catch((error) => {
            fasta.current = null;
            throw error;
          });
      const record = storedFastaRecord(
        await fasta.current,
        circ.circrna_id,
        row,
      );
      const blob = URL.createObjectURL(
        new Blob([record], { type: "text/plain" }),
      );
      const a = document.createElement("a");
      a.href = blob;
      a.download = `${circ.circrna_id}_${row.isoform_id}.fasta`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(blob), 1000);
      setMessage(`Downloaded stored FASTA for ${row.isoform_id}`);
    } catch (error) {
      setMessage(
        error instanceof Error
          ? error.message
          : "Unable to download this model.",
      );
    }
  };
  const selected = url.get("isoform_id");
  return (
    <>
      <EntryHeader circ={circ} />
      <section className={s.content}>
        <div className={s.inner}>
          <div className={shared.explanation}>
            <div className={shared.explanationText}>
              <strong>Full-length isoforms</strong>
              <span className={shared.description}>
                FL-circAS isoform models that share this BSJ. Each has its exon
                chain, length, detection technology and source tissue or cell
                line, plus a stored mature sequence reconstructed 5′→3′ from{" "}
                {assemblyLabel(circ.genome_assembly)}.
              </span>
            </div>
            <a
              className={`${shared.button} ${shared.smallButton} ${shared.dark}`}
              href={`${API_BASE}/api/circrna/bsj:${circ.bsj_id}/fasta`}
            >
              FASTA · all with sequence
            </a>
          </div>
          {models.error ? (
            <p role="alert">{models.error}</p>
          ) : !models.data ? (
            <p role="status">Loading isoforms…</p>
          ) : (
            <>
              <div className={s.trackPanel}>
                <div className={s.trackHeading}>
                  <strong>Exon structure</strong>
                  <div className={s.direction}>
                    <span>{direction(circ.strand)}</span>
                    {circ.genome_assembly &&
                      circ.chr &&
                      circ.bsj_start &&
                      circ.bsj_end && (
                        <a
                          href={`https://genome.ucsc.edu/cgi-bin/hgTracks?db=${encodeURIComponent(circ.genome_assembly)}&position=${encodeURIComponent(`${circ.chr}:${circ.bsj_start}-${circ.bsj_end}`)}`}
                          target="_blank"
                          rel="noreferrer"
                        >
                          Open in UCSC ↗
                        </a>
                      )}
                  </div>
                </div>
                <div className={s.trackScroll}>
                  <div
                    style={{
                      minWidth: compressed ? compressed.width + 132 : 932,
                    }}
                  >
                    <div
                      className={s.axis}
                      style={{
                        width: compressed ? compressed.width + 132 : 932,
                      }}
                    >
                      <span>{n(circ.bsj_start)}</span>
                      <span>{n(circ.bsj_end)}</span>
                    </div>
                    {tracks.map((row) => {
                      const exons = compressed?.exons(row.exon_chain);
                      return (
                        <div className={s.trackRow} key={row.isoform_id}>
                          <span
                            className={s.trackLabel}
                            title={row.isoform_uid || missing}
                          >
                            {row.isoform_id}
                          </span>
                          {exons?.length ? (
                            <div
                              className={s.track}
                              style={{ width: compressed!.width, flex: "none" }}
                              role="img"
                              aria-label={`Exons of ${row.isoform_id}; genomic coordinates increase left to right; ${direction(circ.strand)}`}
                            >
                              <div className={s.trackLine} />
                              {compressed?.segments
                                .filter((seg) => seg.gap)
                                .map((seg) => (
                                  <span
                                    className={s.gap}
                                    style={{ left: seg.left, width: seg.width }}
                                    key={seg.start}
                                    title={`Shared intronic gap ${seg.start}–${seg.end - 1}; shortened to 12 px`}
                                  >
                                    {"//"}
                                  </span>
                                ))}
                              {exons.map((exon, i) => (
                                <span
                                  key={i}
                                  className={`${s.exon} ${String(row.isoform_id) === selected ? s.selectedExon : ""}`}
                                  style={{ left: exon.left, width: exon.width }}
                                  title={`${exon.start}–${exon.end}; ${exon.length} nt (inclusive)`}
                                />
                              ))}
                            </div>
                          ) : (
                            <span className={shared.note}>
                              Exon structure unavailable or invalid.
                            </span>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </div>
                {!tracks.length && (
                  <span>No isoforms match these filters.</span>
                )}
                <span className={s.trackNote}>
                  Shared intronic gaps shortened to a fixed width; exon widths
                  to scale. Sorted by stored length (
                  {ascending ? "ascending" : "descending"}). Showing{" "}
                  {tracks.length} of {n(filtered.length)} models.
                </span>
                {filtered.length > 4 && (
                  <button
                    className={s.showAll}
                    onClick={() =>
                      update({ show_all_exons: showAll ? null : "true" })
                    }
                  >
                    {showAll ? "Show first 4" : "Show all"} exon models
                  </button>
                )}
              </div>
              <div className={s.toolbar}>
                <span className={s.total}>
                  {n(filtered.length)} isoform{" "}
                  {filtered.length === 1 ? "record" : "records"}
                </span>
                <select
                  aria-label="Detection technology"
                  value={tech}
                  onChange={(e) =>
                    update({ tech: e.target.value, iso_page: null })
                  }
                >
                  <option value="">All technologies</option>
                  {Array.from(
                    new Set(all.map((r) => r.detection_tech).filter(Boolean)),
                  )
                    .sort()
                    .map((t) => (
                      <option key={t!} value={t!}>
                        {multiValueLabel(t)}
                      </option>
                    ))}
                </select>
                <select
                  aria-label="Tissue or cell line"
                  value={tissue}
                  onChange={(e) =>
                    update({ tissue: e.target.value, iso_page: null })
                  }
                >
                  <option value="">All tissues &amp; cell lines</option>
                  {Array.from(
                    new Set(all.flatMap((r) => tissueValues(r.expressed_in))),
                  )
                    .sort()
                    .map((t) => (
                      <option key={t!} value={t!}>
                        {tissueLabel(t)}
                      </option>
                    ))}
                </select>
                <label>
                  <input
                    type="checkbox"
                    checked={hideShort}
                    onChange={(e) =>
                      update({
                        hide_short: e.target.checked ? "true" : null,
                        iso_page: null,
                      })
                    }
                  />
                  Hide &lt; 200 nt
                </label>
                <label>
                  <input
                    type="checkbox"
                    checked={hasSequence}
                    onChange={(e) =>
                      update({
                        has_sequence: e.target.checked ? null : "false",
                        iso_page: null,
                      })
                    }
                  />
                  Has stored sequence
                </label>
              </div>
              <div className={s.tableWrap}>
                <table className={s.table} aria-label="Isoform records">
                  <thead>
                    <tr>
                      {[
                        "Isoform",
                        "Length (nt)",
                        "Exons",
                        "Detection technology",
                        "Tissues / cell lines",
                        "Sequence",
                      ].map((h) => (
                        <th key={h}>
                          {h === "Length (nt)" ? (
                            <button
                              onClick={() =>
                                update({
                                  iso_order: ascending ? null : "asc",
                                  iso_page: null,
                                })
                              }
                              aria-label="Sort isoforms by length"
                            >
                              Length (nt) ↕
                            </button>
                          ) : (
                            h
                          )}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {visible.map((row) => (
                      <tr
                        key={row.isoform_id}
                        id={`isoform-${row.isoform_id}`}
                        className={
                          String(row.isoform_id) === selected
                            ? shared.selected
                            : ""
                        }
                      >
                        <td title={row.isoform_uid || missing}>
                          {row.isoform_id}
                        </td>
                        <td className={s.numeric}>
                          {n(row.isoform_length)}
                          {row.isoform_length != null &&
                            row.isoform_length < 200 && (
                              <span
                                className={s.short}
                                title="Sequence length is less than 200 nt; this is not a biological completeness assessment."
                              >
                                &lt; 200
                              </span>
                            )}
                        </td>
                        <td>
                          {n(
                            parseExons(
                              row.exon_chain,
                              circ.bsj_start,
                              circ.bsj_end,
                            )?.length,
                          )}
                        </td>
                        <td
                          title={
                            !row.detection_tech
                              ? "Detection technology is unavailable."
                              : undefined
                          }
                        >
                          {multiValueLabel(row.detection_tech)}
                        </td>
                        <td
                          title={
                            !row.expressed_in
                              ? "Tissue or cell line is unavailable."
                              : undefined
                          }
                        >
                          {tissueLabel(row.expressed_in)}
                        </td>
                        <td className={s.sequence}>
                          {row.sequence ? (
                            <>
                              <button
                                onClick={() => copy(row)}
                                aria-label={`Copy sequence ${row.isoform_id}`}
                              >
                                Copy
                              </button>
                              {row.isoform_uid && (
                                <>
                                  {" "}
                                  ·{" "}
                                  <button
                                    onClick={() => downloadOne(row)}
                                    aria-label={`FASTA ${row.isoform_id}`}
                                  >
                                    FASTA
                                  </button>
                                </>
                              )}
                            </>
                          ) : (
                            <span>No stored sequence</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className={s.pagination}>
                <label>
                  Rows{" "}
                  <select
                    aria-label="Isoform rows"
                    value={size}
                    onChange={(e) =>
                      update({ iso_rows: e.target.value, iso_page: null })
                    }
                  >
                    {[25, 50, 100].map((v) => (
                      <option key={v}>{v}</option>
                    ))}
                  </select>
                </label>
                {filtered.length > size && (
                  <>
                    <button
                      disabled={isoPage <= 1}
                      onClick={() => update({ iso_page: String(isoPage - 1) })}
                    >
                      Previous isoforms
                    </button>
                    <span>
                      Page {isoPage} of{" "}
                      {Math.max(1, Math.ceil(filtered.length / size))}
                    </span>
                    <button
                      disabled={isoPage * size >= filtered.length}
                      onClick={() => update({ iso_page: String(isoPage + 1) })}
                    >
                      Next isoforms
                    </button>
                  </>
                )}
              </div>
              {message && <p role="status">{message}</p>}
            </>
          )}
          <div ref={interactionRef}>
            <Interactions circ={circ} />
          </div>
        </div>
      </section>
    </>
  );
}
function Interactions({ circ }: { circ: CircRNA }) {
  const [url, setUrl] = useSearchParams();
  const type = url.get("evidence_class") || "",
    page = pageNumber(url.get("interaction_page")),
    size = pageSize(url.get("interaction_rows"));
  const path = `/api/circrna/bsj:${circ.bsj_id}/interactions`;
  const predicted = useJson<InteractionPage>(path, {
    evidence_class: "predicted_only",
    page_size: 1,
  });
  const ago = useJson<InteractionPage>(path, {
    evidence_class: "ago_clip_supported",
    page_size: 1,
  });
  const chimeric = useJson<InteractionPage>(path, {
    evidence_class: "chimeric_read_supported",
    page_size: 1,
  });
  const counts: Record<string, number | undefined> = {
    predicted_only: predicted.data?.total,
    ago_clip_supported: ago.data?.total,
    chimeric_read_supported: chimeric.data?.total,
  };
  const rows = useJson<InteractionPage>(path, {
    page,
    page_size: size,
    ...(type ? { evidence_class: type } : {}),
  });
  const update = (
    evidenceClass: string,
    nextPage: number,
    nextSize?: string,
  ) => {
    const next = new URLSearchParams(url);
    next.set("tab", "interactions");
    evidenceClass
      ? next.set("evidence_class", evidenceClass)
      : next.delete("evidence_class");
    next.set("interaction_page", String(nextPage));
    if (nextSize) next.set("interaction_rows", nextSize);
    setUrl(next);
  };
  return (
    <section className={s.interactions} aria-label="Interactions">
      <div className={s.interactionHeading}>
        <h2>Interactions tab</h2>
        <span className={shared.description}>
          {n(circ.interaction_count)} records · each with one evidence class
        </span>
      </div>
      <div
        className={s.evidenceChoices}
        role="group"
        aria-label="Evidence class"
      >
        <button className={!type ? s.active : ""} onClick={() => update("", 1)}>
          All <span>{n(circ.interaction_count)}</span>
        </button>
        {Object.entries(evidence).map(([key, style]) => (
          <button
            key={key}
            className={type === key ? s.active : ""}
            onClick={() => update(key, 1)}
          >
            <span className={`${s.marker} ${style.marker}`} />
            {style.label} <span>{n(counts[key])}</span>
          </button>
        ))}
      </div>
      {rows.error ? (
        <p role="alert">{rows.error}</p>
      ) : !rows.data ? (
        <p role="status">Loading interactions…</p>
      ) : (
        <>
          <div className={s.tableWrap}>
            <table className={`${s.table} ${s.interactionTable}`}>
              <thead>
                <tr>
                  {[
                    "Partner",
                    "Partner type (imported)",
                    "Evidence class",
                    "Linked at",
                    "Source measurements",
                    "Binding region",
                    "Target biotype (source)",
                  ].map((h) => (
                    <th key={h}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.data.results.map((row) => (
                  <tr key={row.pair_id}>
                    <td>{row.partner_symbol || row.partner_id}</td>
                    <td>{row.partner_type || missing}</td>
                    <td>
                      <span className={s.evidenceLabel}>
                        <span
                          className={`${s.marker} ${row.evidence_class === "chimeric_read_supported" && row.binding_region_circ === "nonBSJ supported" ? s.nonBsj : evidence[row.evidence_class]?.marker || ""}`}
                        />
                        {evidence[row.evidence_class]?.label ||
                          row.evidence_class}
                      </span>
                    </td>
                    <td>
                      {row.isoform_link_status === "linked" ? (
                        <Link
                          to={`?tab=isoforms&isoform_id=${row.isoform_id}`}
                          title={row.isoform_uid || missing}
                        >
                          Isoform {row.isoform_id}
                        </Link>
                      ) : row.isoform_link_status === "no_link" ? (
                        <span title="No isoform key; record is linked to this BSJ.">
                          BSJ
                        </span>
                      ) : (
                        <span>
                          {row.isoform_link_status} ·{" "}
                          {row.isoform_id ?? missing}
                        </span>
                      )}
                    </td>
                    <td>
                      {row.evidence_class === "chimeric_read_supported"
                        ? row.chimeric_read_count == null
                          ? missing
                          : `${n(row.chimeric_read_count)} reads`
                        : row.evidence_class === "ago_clip_supported"
                          ? `${n(row.ago_support)} AGO support; MFE ${row.mfe ?? missing}`
                          : `MFE ${row.mfe ?? missing}`}
                    </td>
                    <td
                      className={shared.identifier}
                      title={
                        row.binding_region_circ ||
                        "Binding region is unavailable in this view."
                      }
                    >
                      {bindingLabel(row.binding_region_circ)}
                    </td>
                    <td
                      title={
                        !row.target_annotation?.raw_biotype
                          ? "Source target biotype is unavailable in this view."
                          : undefined
                      }
                    >
                      {row.target_annotation?.raw_biotype || missing}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {!rows.data.results.length && (
            <p>No interaction records match this filter.</p>
          )}
          <p className={shared.note}>
            Contact method and AGO dataset are not available in this view.
          </p>
          <div className={s.pagination}>
            <label>
              Rows{" "}
              <select
                aria-label="Interaction rows"
                value={size}
                onChange={(e) => update(type, 1, e.target.value)}
              >
                {[25, 50, 100].map((v) => (
                  <option key={v}>{v}</option>
                ))}
              </select>
            </label>
            <span>{records(rows.data.total)}</span>
            {rows.data.total > size && (
              <>
                <button
                  disabled={page <= 1}
                  onClick={() => update(type, page - 1)}
                >
                  Previous interactions
                </button>
                <span>
                  Page {page} of{" "}
                  {Math.max(1, Math.ceil(rows.data.total / size))}
                </span>
                <button
                  disabled={page * size >= rows.data.total}
                  onClick={() => update(type, page + 1)}
                >
                  Next interactions
                </button>
              </>
            )}
          </div>
        </>
      )}
      <span className={shared.caption}>
        Evidence class, partner annotation and target biotype are separate
        columns: a chimeric record is never relabelled protein-coding unless the
        source says so.
      </span>
    </section>
  );
}
