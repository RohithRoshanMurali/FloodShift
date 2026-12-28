"""Synthetic only. No transport, file I/O, external identifiers or diagnostics."""
from datetime import datetime
import hashlib
import json
import re

CODES = tuple(f"SIM{i:03d}" for i in range(1, 7))
KEYS = tuple((c, i) for c, n in zip(CODES, (1, 3, 1, 1, 10, 1))
             for i in range(1, n+1))


def encode(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':')).encode('ascii')


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def require(ok):
    if not ok:
        raise ValueError


def unique(pairs):
    d = dict(pairs)
    require(len(d) == len(pairs))
    return d


def reject(_):
    raise ValueError


def project(raw, expected):
    """Mock upstream only. A single response must be complete. No error echo."""
    try:
        require(type(raw) is bytes and 0 < len(raw) <= 8192)
        require(type(expected) is str and sha(raw) == expected)
        page = json.loads(raw.decode('ascii'), object_pairs_hook=unique,
                          parse_constant=reject, parse_float=reject)
        require(type(page) is dict and set(page) == {'count','next','previous','results'})
        rows = page['results']
        require(type(rows) is list and type(page['count']) is int
                and page['count'] == len(rows) <= 6)
        require(page['next'] is None and page['previous'] is None)
        seen = {}
        for row in rows:
            require(type(row) is dict and set(row) in (
                {'code','eventTime','gdacsId'}, {'code','eventTime','gdacsId','closed'}))
            require(type(row.get('closed', False)) is bool)
            code, t, link = row['code'], row['eventTime'], row['gdacsId']
            require(code in CODES and code not in seen)
            if t is not None:
                require(type(t) is str and re.fullmatch(
                    r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z?', t))
                datetime.fromisoformat(t.removesuffix('Z'))
            require(link is None or (type(link) is str and re.fullmatch(r'FL[0-9]{7}',link)))
            seen[code] = (t, link)
        clean = []
        for code in CODES:
            t, link = seen.get(code, (None,None))
            clean.append(dict(code=code, eventTime=t, gdacsId=link,
                              status='absent' if code not in seen else
                              'null_link' if link is None else 'candidate',
                              zone='unknown' if not t or not t.endswith('Z') else 'UTC'))
        return encode(dict(rows=clean, authority='SIM', locator='FIX01',
                           version='v1', date='2026-12-28', review='pending'))
    except Exception:
        return None


def areas(rows):
    """Separate toy one-to-many ledger. No inheritance from activation."""
    try:
        require(type(rows) is list and 17 <= len(rows) <= 68)
        groups = {}
        for r in rows:
            require(type(r) is dict and set(r) == {'code','area','incident','source'})
            key = r['code'], r['area']
            require(type(key[1]) is int and key in KEYS)
            require(r['source'] in ('FIX01','FIX02'))
            value = r['incident']
            require(value in (None,'MOCK1','MOCK2'))
            groups.setdefault(key, []).append((value, r['source']))
        require(set(groups) == set(KEYS))
        for entries in groups.values():
            require(len(entries) == len(set(entries)))
            require(len(entries) == 1 or all(v is not None for v, _ in entries))
        return encode(sorted(rows, key=lambda r: (r['code'], r['area'], r['source'], r['incident'])))
    except Exception:
        return None
