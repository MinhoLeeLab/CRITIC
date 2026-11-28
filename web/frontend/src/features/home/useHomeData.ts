import { useEffect, useRef, useState } from "react";
import { CircRNA } from "../../api/client";
import { AxisPage, InteractionPage } from "../entryAxes/model";
import { useJson } from "../entryAxes/useJson";
import { useStatistics } from "../../hooks/useStatistics";
export function useVisible() {
  const ref = useRef<HTMLElement>(null),
    [visible, setVisible] = useState(false);
  useEffect(() => {
    const node = ref.current;
    if (!node) return;
    if (typeof IntersectionObserver === "undefined") {
      setVisible(true);
      return;
    }
    const observer = new IntersectionObserver((entries) => {
      if (entries.some((e) => e.isIntersecting)) {
        setVisible(true);
        observer.disconnect();
      }
    });
    observer.observe(node);
    return () => observer.disconnect();
  }, []);
  return { ref, visible };
}
export const n = (value: number | null | undefined) =>
  value == null ? "—" : value.toLocaleString("en-US");
export function contactLabel(page: AxisPage | null) {
  const flags = page?.results[0]?.contact_support_flags;
  return flags
    ? flags.bsj && flags.non_bsj
      ? "BSJ-supported and non-BSJ records"
      : flags.bsj
        ? "BSJ-supported record"
        : flags.non_bsj
          ? "non-BSJ record"
          : "—"
    : "—";
}
export function useHomeData() {
  const preview = useVisible(),
    feature3 = useVisible(),
    feature4 = useVisible(),
    cases = useVisible();
  const stats = useStatistics();
  const bard = useJson<CircRNA>(
    preview.visible || feature4.visible || cases.visible
      ? "/api/circrna/hsa-BARD1_0004"
      : null,
  );
  const overlap = useJson<AxisPage>(
    preview.visible || feature4.visible
      ? "/api/v2/circrna/hsa-BARD1_0004/triplets"
      : null,
    { convergence: "true", page_size: 1 },
  );
  const cdr = useJson<CircRNA>(
    cases.visible ? "/api/circrna/hsa_circ_0001946" : null,
  );
  const egfr = useJson<AxisPage>(
    feature3.visible || cases.visible
      ? "/api/v2/circrna/hsa_circ_0001946/triplets"
      : null,
    { mirna_symbol: "hsa-miR-7-5p", mrna_symbol: "EGFR", page_size: 1 },
  );
  const bcl2 = useJson<AxisPage>(
    feature4.visible || cases.visible
      ? "/api/v2/circrna/hsa-BARD1_0004/triplets"
      : null,
    {
      mrna_symbol: "BCL2",
      convergence: "true",
      include_contact_support: "true",
      page_size: 10,
    },
  );
  const myh9 = useJson<AxisPage>(
    feature4.visible || cases.visible
      ? "/api/v2/circrna/hsa-BARD1_0004/triplets"
      : null,
    { mrna_symbol: "MYH9", page_size: 1 },
  );
  const xrcc5 = useJson<AxisPage>(
    feature4.visible || cases.visible
      ? "/api/v2/circrna/hsa-BARD1_0004/triplets"
      : null,
    { mrna_symbol: "XRCC5", page_size: 1 },
  );
  const myh9Contact = useJson<InteractionPage>(
    feature4.visible || cases.visible
      ? "/api/circrna/hsa-BARD1_0004/interactions"
      : null,
    {
      partner_symbol: "MYH9",
      partner_symbol_exact: "true",
      evidence_class: "chimeric_read_supported",
      page_size: 1,
    },
  );
  const xrcc5Contact = useJson<InteractionPage>(
    feature4.visible || cases.visible
      ? "/api/circrna/hsa-BARD1_0004/interactions"
      : null,
    {
      partner_symbol: "XRCC5",
      partner_symbol_exact: "true",
      evidence_class: "chimeric_read_supported",
      page_size: 1,
    },
  );
  const noAxes = (axes: typeof myh9, contacts: typeof myh9Contact) =>
    !!axes.data &&
    !axes.error &&
    axes.data.total === 0 &&
    !!contacts.data &&
    !contacts.error &&
    contacts.data.total > 0;
  return {
    preview,
    feature3,
    feature4,
    cases,
    stats,
    bard: bard.data,
    cdr: cdr.data,
    overlap: overlap.data,
    egfr: egfr.data?.results[0],
    bcl2: bcl2.data,
    myh9Absent: noAxes(myh9, myh9Contact),
    xrcc5Absent: noAxes(xrcc5, xrcc5Contact),
  };
}
