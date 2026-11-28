"""Reject misspelled or unsupported query parameters instead of dropping filters."""

from fastapi import HTTPException, Request
from fastapi.routing import APIRoute


class StrictQueryRoute(APIRoute):

    def get_route_handler(self):
        handler = super().get_route_handler()
        allowed = {p.alias for p in self.dependant.query_params}

        async def checked(request: Request):
            unknown = set(request.query_params) - allowed
            if unknown:
                raise HTTPException(
                    422, "Unknown query parameter: " + ", ".join(sorted(unknown))
                )
            return await handler(request)

        return checked


"""Close synchronous database generators when a response ends or disconnects."""
import anyio
from starlette.responses import StreamingResponse as BaseStreamingResponse
from starlette.concurrency import run_in_threadpool


class StreamingResponse(BaseStreamingResponse):

    def __init__(self, content, *args, **kwargs):
        self.source_iterator = content
        super().__init__(content, *args, **kwargs)

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            close = getattr(self.source_iterator, "close", None)
            if close:
                with anyio.CancelScope(shield=True):
                    await run_in_threadpool(close)


"""Human-readable TSV comments; data rows and release identities stay intact."""
import re

MULTI = {"assay", "source", "evidence_classes"}
INTERNAL = {"release_id", "catalog_id", "identity_resolved", "resolved_bsj_id", "restricted"}


def safe(value):
    return re.sub(r"[\t\r\n]+", " ", str(value)).strip()


def effective_filters(values):
    result = {}
    for key, value in values.items():
        if key in INTERNAL or value is None or value == "":
            continue
        if key in {"has_interaction", "convergence", "bsj_supported"} and value is False:
            continue
        if key == "contribution" and value == "all":
            continue
        if key in MULTI:
            value = ",".join(sorted(set(value.split(","))))
        if isinstance(value, bool):
            value = str(value).lower()
        result[key] = safe(value)
    return "; ".join(safe(key) + "=" + result[key] for key in sorted(result)) or "none"


def comments(metadata, unit, filters):
    return [
        f"CRITIC {SOFTWARE_VERSION} · data release {data_release(metadata)}",
        "Counting unit: " + safe(unit),
        "Filters: " + effective_filters(filters),
    ]


def header(metadata, unit, filters):
    return "".join("# " + line + "\n" for line in comments(metadata, unit, filters))


def release_context(metadata, release_id):
    """Do not label a historical evidence export with the current catalog revision."""
    releases = metadata.get("main_restricted_releases", {})
    for key, network in [("main", "default"), ("restricted", "restricted")]:
        if releases.get(key) == release_id:
            return metadata, network
    return dict(metadata, candidate_revision=None), None


SOFTWARE_VERSION = "1.0.0"

def public_network(release_id):
    import os
    if release_id is None:
        return None
    return {os.environ["CRITIC_MAIN_RELEASE"]: "default",
            os.environ["CRITIC_RESTRICTED_RELEASE"]: "restricted"}.get(release_id)

def resolve_release_selector(value):
    import os
    return {"default": os.environ["CRITIC_MAIN_RELEASE"],
            "restricted": os.environ["CRITIC_RESTRICTED_RELEASE"]}.get(value, value)

def data_release(metadata):
    """Use only an explicit alias bound to the validated catalog/network tuple."""
    import os, json
    raw = os.environ.get("CRITIC_PUBLIC_RELEASE_MAPPING")
    if not raw:
        return "unavailable"
    try:
        mapping = json.loads(raw)
        required = {"catalog", "main", "restricted", "label"}
        if not isinstance(mapping, dict) or set(mapping) != required:
            raise ValueError()
        if not all(isinstance(v, str) and v for v in mapping.values()):
            raise ValueError()
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", mapping["label"]):
            raise ValueError()
        if re.fullmatch(r"[0-9a-fA-F]{64}", mapping["label"]):
            raise ValueError()
        releases = metadata["main_restricted_releases"]
        actual = (metadata["catalog_data_release"], releases["main"], releases["restricted"])
        expected = (mapping["catalog"], mapping["main"], mapping["restricted"])
        if actual != expected:
            raise ValueError()
    except (ValueError, TypeError, KeyError):
        raise HTTPException(503, "Public data release mapping is unavailable or mismatched") from None
    return mapping["label"]
