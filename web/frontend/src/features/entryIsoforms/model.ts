export interface Isoform {
  isoform_id: number;
  isoform_uid: string | null;
  exon_chain: string | null;
  isoform_length: number | null;
  detection_tech: string | null;
  expressed_in: string | null;
  sequence: string | null;
  isoform_source: string | null;
}
export interface Exon {
  start: number;
  end: number;
  length: number;
  left: number;
  width: number;
}
export function parseExons(
  chain: string | null,
  start: number | null,
  end: number | null,
): Exon[] | null {
  if (!chain || start == null || end == null || start < 1 || end < start)
    return null;
  const parts = chain.split(",");
  const exons: Exon[] = [];
  for (const part of parts) {
    const match = /^e[1-9][0-9]*:([1-9][0-9]*)-([1-9][0-9]*)$/.exec(part);
    if (!match) return null;
    const a = Number(match[1]),
      b = Number(match[2]);
    if (
      !Number.isSafeInteger(a) ||
      !Number.isSafeInteger(b) ||
      a < start ||
      b > end ||
      b < a ||
      (exons.length && a <= exons[exons.length - 1].end)
    )
      return null;
    exons.push({
      start: a,
      end: b,
      length: b - a + 1,
      left: (100 * (a - start)) / (end - start + 1),
      width: (100 * (b - a + 1)) / (end - start + 1),
    });
  }
  return exons;
}
export function storedFastaRecord(
  text: string,
  canonical: string,
  iso: Isoform,
): string {
  if (!iso.isoform_uid || !iso.sequence || iso.isoform_length == null)
    throw new Error("This model has no identifiable stored sequence.");
  const records = text.match(/^>[^\n]*\n(?:[^>\n][^\n]*(?:\n|$))*/gm) || [];
  const matches = records.filter((record) => {
    const header = record.slice(0, record.indexOf("\n")).replace(/\r$/, "");
    const suffix =
      /\|(\d+)bp\|length_lt_200=(true|false)\|mapping_status=([^|\r\n]+)$/.exec(
        header,
      );
    if (!suffix || !header.startsWith(">" + canonical + "|")) return false;
    const uid = header.slice(canonical.length + 2, suffix.index);
    return (
      uid === iso.isoform_uid &&
      Number(suffix[1]) === iso.isoform_length &&
      (suffix[2] === "true") === (iso.isoform_length! < 200) &&
      record.slice(record.indexOf("\n") + 1).replace(/[\r\n]/g, "") ===
        iso.sequence
    );
  });
  if (matches.length !== 1)
    throw new Error(
      "The server FASTA does not uniquely match this stored model.",
    );
  return matches[0];
}
export function direction(strand: string | null) {
  return strand === "-"
    ? "Transcript direction ← (− strand)"
    : strand === "+"
      ? "Transcript direction → (+ strand)"
      : "Transcript direction unavailable";
}

export function tissueLabel(raw: string | null) {
  if (!raw) return "—";
  try {
    const value = JSON.parse(raw);
    return Array.isArray(value) && value.every((v) => typeof v === "string")
      ? value.map((v) => v.replace(/,\s*/g, ", ")).join(", ") || "—"
      : raw;
  } catch {
    return raw;
  }
}

export function tissueValues(raw: string | null): string[] {
  if (!raw) return [];
  try {
    const value = JSON.parse(raw);
    return Array.isArray(value) && value.every((v) => typeof v === "string")
      ? value
      : [raw];
  } catch {
    return [raw];
  }
}

// Use half-open boundaries internally; source coordinates remain one-based inclusive.
// All models share one transform built from the union of every valid model's exons.
export function compressedAxis(
  models: Isoform[],
  start: number | null,
  end: number | null,
) {
  if (start == null || end == null || end < start) return null;
  const intervals = models
    .flatMap((row) => parseExons(row.exon_chain, start, end) || [])
    .map((e) => [e.start, e.end + 1])
    .sort((a, b) => a[0] - b[0]);
  if (!intervals.length) return null;
  const merged: number[][] = [];
  intervals.forEach(([a, b]) => {
    const last = merged[merged.length - 1];
    if (last && a <= last[1]) last[1] = Math.max(last[1], b);
    else merged.push([a, b]);
  });
  const segments: {
    start: number;
    end: number;
    gap: boolean;
    left: number;
    width: number;
  }[] = [];
  let cursor = start;
  merged.forEach(([a, b]) => {
    if (a > cursor)
      segments.push({ start: cursor, end: a, gap: true, left: 0, width: 0 });
    segments.push({ start: a, end: b, gap: false, left: 0, width: 0 });
    cursor = b;
  });
  if (cursor < end + 1)
    segments.push({
      start: cursor,
      end: end + 1,
      gap: true,
      left: 0,
      width: 0,
    });
  const gaps = segments.filter((s) => s.gap).length,
    covered = merged.reduce((n, [a, b]) => n + b - a, 0);
  const width = Math.max(800, 400 + gaps * 12),
    scale = (width - gaps * 12) / covered;
  let x = 0;
  segments.forEach((s) => {
    s.left = x;
    s.width = s.gap ? 12 : (s.end - s.start) * scale;
    x += s.width;
  });
  const position = (p: number) => {
    const seg =
      segments.find((s) => p >= s.start && p < s.end) ||
      segments[segments.length - 1];
    return seg.left + ((p - seg.start) * seg.width) / (seg.end - seg.start);
  };
  return {
    width,
    segments,
    position,
    scale,
    exons: (chain: string | null) =>
      (parseExons(chain, start, end) || []).map((e) => ({
        ...e,
        left: position(e.start),
        width: position(e.end + 1) - position(e.start),
      })),
  };
}
