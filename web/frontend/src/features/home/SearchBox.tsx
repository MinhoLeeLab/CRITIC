import { useEffect, useState } from "react";
import { useJson } from "../entryAxes/useJson";
import { Suggestion } from "../search/model";
import { useSearchSubmit } from "../search/useSearchSubmit";
import s from "./SearchBox.module.css";
export default function SearchBox({ compact = false }: { compact?: boolean }) {
  const { submit, message } = useSearchSubmit();
  const [draft, setDraft] = useState(""),
    [debounced, setDebounced] = useState(""),
    [open, setOpen] = useState(false),
    [active, setActive] = useState(-1);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(draft), 150);
    setActive(-1);
    return () => clearTimeout(timer);
  }, [draft]);
  const suggestions = useJson<{ results: Suggestion[] }>(
    open &&
      (debounced.match(/[\p{L}\p{N}]/gu) || []).length >= 2 &&
      draft === debounced
      ? "/api/search/suggestions"
      : null,
    { q: debounced },
  );
  const choices = suggestions.data?.results || [];
  const run = (value = draft, species = "") => {
    setOpen(false);
    void submit(value, species);
  };
  return (
    <>
      <form
        className={`${s.form} ${compact ? s.compact : ""}`}
        role="search"
        aria-label={compact ? "Header search" : "Search CRITIC"}
        onSubmit={(e) => {
          e.preventDefault();
          run();
        }}
      >
        <div className={s.input}>
          <svg
            width="20"
            height="20"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            aria-hidden="true"
          >
            <circle cx="11" cy="11" r="7" />
            <path d="M20 20l-3.5-3.5" />
          </svg>
          <input
            role="combobox"
            aria-label={
              compact
                ? "Search ID, gene, location"
                : "Search by circRNA ID, gene symbol or genomic location"
            }
            aria-expanded={open}
            aria-controls="hero-suggestions"
            aria-autocomplete="list"
            aria-activedescendant={
              open && active >= 0 ? `hero-option-${active}` : undefined
            }
            placeholder={
              compact
                ? "Search ID, gene, location"
                : "circRNA ID, circBase ID, gene symbol or chr:position"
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
                    ? (i + (e.key === "ArrowDown" ? 1 : -1) + choices.length) %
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
        {!compact && <button type="submit">Search</button>}
        {open && (draft.match(/[\p{L}\p{N}]/gu) || []).length >= 2 && (
          <div
            className={s.suggestions}
            id="hero-suggestions"
            role="listbox"
            aria-label="Suggestions"
          >
            {choices.map((item, i) => (
              <button
                type="button"
                role="option"
                id={`hero-option-${i}`}
                aria-selected={i === active}
                key={`${item.kind}/${item.symbol}/${item.species}`}
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => run(item.symbol, item.species)}
              >
                <strong>{item.kind}</strong>
                <code>{item.symbol}</code>
                <span>
                  {item.species === "Homo sapiens" ? "Human" : "Mouse"}
                </span>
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
      </form>
      {message && <p role="alert">{message}</p>}
      {!compact && (
        <div className={s.examples}>
          <span>Examples</span>
          <a href="/circrna/hsa_circ_0001946?tab=isoforms">ciRS-7</a>
          {["hsa_circ_0001946", "hsa-BARD1_0004", "BARD1", "chr2:2147"].map(
            (value) => (
              <button key={value} onClick={() => run(value)}>
                {value}
              </button>
            ),
          )}
        </div>
      )}
    </>
  );
}
