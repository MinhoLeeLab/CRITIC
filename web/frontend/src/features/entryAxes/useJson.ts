import { useEffect, useState } from "react";
import { api } from "../../api/client";
import { apiErrorMessage } from "../../api/errors";
// Share identical in-flight requests, including React StrictMode remounts.
// Bound this screen's concurrency without changing server or database settings.
let active = 0;
const waiting: Array<() => void> = [];
async function slot<T>(run: () => Promise<T>): Promise<T> {
  if (active >= 4) await new Promise<void>((resolve) => waiting.push(resolve));
  else active++;
  try {
    return await run();
  } finally {
    // Yield through the browser loadend event before handing off the slot.
    await new Promise<void>((resolve) => setTimeout(resolve, 0));
    const next = waiting.shift();
    if (next) next();
    else active--;
  }
}
type Flight = {
  controller: AbortController;
  promise: Promise<unknown>;
  users: number;
  timer?: ReturnType<typeof setTimeout>;
};
const flights = new Map<string, Flight>();
function subscribe(
  key: string,
  endpoint: string,
  query: Record<string, string | number>,
) {
  let flight = flights.get(key);
  if (!flight) {
    const controller = new AbortController();
    const created: Flight = {
      controller,
      users: 0,
      promise: Promise.resolve(),
    };
    created.promise = slot(async () => {
      if (controller.signal.aborted) throw new Error("Canceled before request");
      return (
        await api.get(endpoint, { params: query, signal: controller.signal })
      ).data;
    }).finally(() => {
      if (flights.get(key) === created) flights.delete(key);
    });
    flight = created;
    flights.set(key, flight);
  }
  flight.users++;
  if (flight.timer) clearTimeout(flight.timer);
  let released = false;
  return {
    promise: flight.promise,
    release: () => {
      if (released) return;
      released = true;
      flight!.users--;
      if (flight!.users === 0)
        flight!.timer = setTimeout(() => {
          if (flight!.users === 0) {
            flight!.controller.abort();
            if (flights.get(key) === flight) flights.delete(key);
          }
        }, 50);
    },
  };
}
export function useJson<T>(
  path: string | null,
  params: Record<string, string | number> = {},
) {
  const key = JSON.stringify([path, params]);
  const [state, setState] = useState<{
    key: string;
    data: T | null;
    error: string | null;
  }>({ key: "", data: null, error: null });
  useEffect(() => {
    const [endpoint, query] = JSON.parse(key);
    let current = true;
    setState({ key, data: null, error: null });
    const request = endpoint ? subscribe(key, endpoint, query) : null;
    request?.promise
      .then((data) => {
        if (current) setState({ key, data: data as T, error: null });
      })
      .catch((error) => {
        if (current)
          setState({
            key,
            data: null,
            error: apiErrorMessage(error, "Unable to retrieve these records."),
          });
      });
    return () => {
      current = false;
      request?.release();
    };
  }, [key]);
  return state.key === key ? state : { key, data: null, error: null };
}

export function sharedRequest(
  path: string,
  params: Record<string, string | number> = {},
) {
  return subscribe(JSON.stringify([path, params]), path, params);
}
