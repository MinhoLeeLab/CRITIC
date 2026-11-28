"""Explicit public field paths, applied after internal release validation."""

import json
import re
from fastapi import HTTPException
from fastapi.responses import JSONResponse
from app.identifiers import LOCATION_ERROR
from app.responses import data_release, SOFTWARE_VERSION, public_network

# Exact paths only. Wildcards select records, not field-name substrings.
ROOT_INTERNAL = {
    'release_id', 'catalog_id', 'release_sha256', 'source_file_sha256',
    'row_sha256', 'raw_record', 'file_sha256', 'source_file_id',
}
ROW_INTERNAL = {
    'release_sha256', 'source_file_sha256', 'row_sha256', 'raw_record',
    'legacy_combination_count', 'selected_combination_count',
    'isoform_support_count', 'source_file_id',
}
ANNOTATION_INTERNAL = {
    'source_sha256', 'row_sha256', 'ordinal0', 'include_A', 'include_B',
    'inclusion_reason', 'source_key',
}
PUBLIC_DROP_PATHS = {(key,) for key in ROOT_INTERNAL}
PUBLIC_DROP_PATHS |= {('results', '*', key) for key in ROW_INTERNAL}
PUBLIC_DROP_PATHS |= {('filters', 'release_id'), ('filters', 'catalog_id')}
for prefix in [(), ('results', '*')]:
    PUBLIC_DROP_PATHS |= {
        prefix + ('mapping_status', '*', 'source_snapshot_sha256'),
        prefix + ('alias_provenance', '*', 'source_sha256'),
        prefix + ('alias_provenance', '*', 'source_key'),
        prefix + ('mapping_status', '*', 'source_snapshot_key'),
    }
    PUBLIC_DROP_PATHS |= {
        prefix + ('target_annotation', key) for key in ANNOTATION_INTERNAL
    }
PUBLIC_DROP_PATHS |= {('separate_literature_history', '*', 'revision_sha256')}
STATISTICS_DROP_PATHS = {
    (key,) for key in ('identity', 'checks', 'sources', 'content_sha256')
}
STATISTICS_DROP_PATHS |= {
    ('metrics', '*', key) for key in ('scope_release_id', 'source_selector')
}
STATISTICS_DROP_PATHS |= {
    ('display', 'run'),
    ('display', 'sources'),
    ('display', 'metrics', '*', 'source_selector'),
    ('display', 'ensembles', '*', '*', 'graph_hashes'),
}
PRIVATE_HEADERS = {b'x-release-id', b'x-critic-input-contract', b'x-critic-catalog-id'}
SAFE_INPUT_DETAILS = {
    LOCATION_ERROR,
    'Invalid canonical BSJ identifier',
    'Unknown species',
    'Unknown assay',
    'Unknown source',
    'Unknown evidence class',
    'Unknown candidate network',
    'Unknown network',
    'Unknown status',
    'Unknown contribution filter',
    'Invalid exact partner symbol',
    'Exact partner lookup requires a nonempty symbol of at most 100 characters without NUL.',
    'Restricted option conflicts with release_id',
    'This endpoint supports the configured default and restricted networks',
    'Profiling cannot select pairs under restricted',
    'BSJ-supported applies to the chimeric contact in convergence',
    'BSJ-supported requires protein-coding convergence',
    'Contact support requires convergence=true',
    'Conflicting numeric and explicit identifiers',
    'Only explicit unresolved mapping status can be selected',
    'Choose a circRNA ID to export interaction records.',
    'Choose a circRNA ID to export candidate axes.',
    'Choose an exact miRNA and target to export evidence records.',
}


def matches(path, pattern):
    return len(path) == len(pattern) and all(
        a == b or b == '*' for a, b in zip(path, pattern)
    )


def project(value, paths, path=()):
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            child = path + (key,)
            if any(matches(child, pattern) for pattern in paths):
                continue
            if key in ('PMID', 'pmid_norm', 'pub_pmid') and isinstance(item, str):
                item = re.sub(r'^(\d+)\.0$', r'\1', item)
            result[key] = project(item, paths, child)
        return result
    if isinstance(value, (list, tuple)):
        return [project(item, paths, path + ('*',)) for item in value]
    return value


def response_kind(path):
    if path == '/health':
        return 'health'
    if re.fullmatch(r'/api/circrna/[^/]+/interactions', path):
        return 'entry_interactions'
    return None


def public_value(value, response_kind=None):
    paths = set(PUBLIC_DROP_PATHS)
    # Preserve the stored tri-state only for cached Entry JSON consumers.
    # No inferred value, root-level exception, or TSV/Preview exception is allowed.
    if response_kind == 'entry_interactions':
        paths.discard(('results', '*', 'target_annotation', 'include_B'))
    if isinstance(value, dict):
        if value.get('schema_version') == 'verified-statistics-v1':
            paths |= STATISTICS_DROP_PATHS
        if 'verified_statistics' in value:
            paths |= {
                ('verified_statistics',) + path for path in STATISTICS_DROP_PATHS
            }
        if response_kind == 'health':
            paths |= {('database',), ('active_release',), ('releases',)}
        if 'candidate_metadata' in value:
            label = data_release(value['candidate_metadata'])
            paths.add(('candidate_metadata',))
            value = dict(value, data_release=label, software_version=SOFTWARE_VERSION)
    result = project(value, paths)
    if isinstance(value, dict) and isinstance(result, dict):
        network = public_network(value.get('release_id'))
        if network:
            result['release_id'] = network
    return result


def error_payload(status, payload):
    messages = {
        404: 'Resource not found.',
        409: 'Ambiguous identifier; specify species or a canonical BSJ identifier.',
        422: 'Invalid request parameters.',
        503: 'Requested data are unavailable or failed validation.',
    }
    detail = messages.get(
        status,
        'Internal server error.' if status >= 500 else 'Request could not be processed.',
    )
    original = payload.get('detail') if isinstance(payload, dict) else None
    if status == 422 and isinstance(original, str) and original in SAFE_INPUT_DETAILS:
        detail = original
    if status == 409 and isinstance(original, dict):
        detail = {
            'message': detail,
            **{k: v for k, v in original.items() if k in ('candidates', 'canonical_ids')},
        }
    return {'detail': detail}


def public_cell(value, column):
    # Other structured biological values do not carry catalog mapping provenance.
    if column == 'mapping_status':
        return project(
            value, {('*', 'source_snapshot_sha256'), ('*', 'source_snapshot_key')}
        )
    return value


class PublicJSONResponse(JSONResponse):
    # Kept for direct callers; the HTTP boundary covers explicit responses too.
    pass


class PublicOutputMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        start = None
        parts = []
        is_json = False

        async def filtered(message):
            nonlocal start, is_json
            if message['type'] == 'http.response.start':
                start = dict(message)
                start['headers'] = [
                    (key, value)
                    for key, value in message.get('headers', [])
                    if key.lower() not in PRIVATE_HEADERS
                ]
                is_json = any(
                    key.lower() == b'content-type' and b'application/json' in value
                    for key, value in start['headers']
                )
                if not is_json:
                    await send(start)
            elif message['type'] == 'http.response.body' and is_json:
                parts.append(message.get('body', b''))
                if not message.get('more_body', False):
                    payload = json.loads(b''.join(parts))
                    try:
                        payload = (
                            error_payload(start['status'], payload)
                            if start['status'] >= 400
                            else public_value(payload, response_kind(scope.get('path', '')))
                        )
                    except HTTPException:
                        start['status'] = 503
                        payload = {'detail': 'Requested data are unavailable or failed validation.'}
                    body = json.dumps(
                        payload, ensure_ascii=False, allow_nan=False, separators=(',', ':')
                    ).encode()
                    start['headers'] = [
                        (key, value)
                        for key, value in start['headers']
                        if key.lower() != b'content-length'
                    ] + [(b'content-length', str(len(body)).encode())]
                    await send(start)
                    await send({'type': 'http.response.body', 'body': body})
            else:
                await send(message)

        await self.app(scope, receive, filtered)
