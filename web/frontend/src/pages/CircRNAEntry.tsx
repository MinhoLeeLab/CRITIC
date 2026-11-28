import { useEffect } from "react";
import { useSearchParams } from "react-router-dom";
import EntryIsoforms from "../features/entryIsoforms/EntryIsoforms";
import EntryAxes from "../features/entryAxes/EntryAxes";
export default function CircRNAEntry() {
  const [params, setParams] = useSearchParams();
  useEffect(() => {
    if (["overview", "downloads"].includes(params.get("tab") || "")) {
      const next = new URLSearchParams(params);
      next.set("tab", "isoforms");
      setParams(next, { replace: true });
    }
  }, [params, setParams]);
  return ["axes", "triplets"].includes(params.get("tab") || "") ? (
    <EntryAxes />
  ) : (
    <EntryIsoforms />
  );
}
