import { useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { CircRNA } from "../../api/client";
import { canonicalDestination, looksLikeIdentifier } from "./model";
import { sharedRequest } from "../entryAxes/useJson";
import { apiErrorMessage } from "../../api/errors";
export function useSearchSubmit() {
  const navigate = useNavigate(),
    location = useLocation(),
    sequence = useRef(0),
    pending = useRef<{ release: () => void } | null>(null);
  const [message, setMessage] = useState("");
  useEffect(
    () => () => {
      sequence.current++;
      pending.current?.release();
    },
    [location.key],
  );
  const submit = async (q: string, species: string) => {
    const value = q.trim(),
      ticket = ++sequence.current;
    pending.current?.release();
    setMessage("");
    const u = new URLSearchParams();
    if (value) u.set("q", value);
    if (species) u.set("species", species);
    if (looksLikeIdentifier(value)) {
      const request = sharedRequest(
        `/api/circrna/${encodeURIComponent(value)}`,
        species ? { species } : {},
      );
      pending.current = request;
      try {
        const circ = (await request.promise) as CircRNA;
        if (ticket !== sequence.current) return;
        if (circ.coordinate_status !== "unresolved") {
          navigate(canonicalDestination(circ, value));
          return;
        }
        navigate("/search?" + u, {
          state: {
            resolution: {
              message:
                "This identifier has an explicit unresolved mapping status. Automatic navigation is withheld.",
              status: "unresolved",
            },
          },
        });
        return;
      } catch (error: any) {
        if (ticket !== sequence.current) return;
        if (error.response?.status === 409) {
          navigate("/search?" + u, {
            state: {
              resolution: {
                message:
                  "This identifier maps to multiple BSJs. Choose a candidate.",
                candidates: error.response.data.detail.candidates,
              },
            },
          });
          return;
        }
        if (error.response?.status === 404) {
          navigate("/search?" + u, {
            state: {
              resolution: {
                message:
                  "No BSJ is resolved by this exact identifier. No synthetic entry is included in the result count.",
              },
            },
          });
          return;
        }
        setMessage(apiErrorMessage(error, "Identifier lookup failed."));
        return;
      } finally {
        request.release();
        if (pending.current === request) pending.current = null;
      }
    }
    navigate("/search?" + u);
  };
  return { submit, message };
}
