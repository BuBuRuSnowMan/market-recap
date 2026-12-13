"""Shared HTTP helper: one place for timeouts, headers and error handling."""
import requests

from recap import config

_session = requests.Session()  # reuses connections: faster than a new one per call


def get(url: str, params: dict | None = None, headers: dict | None = None) -> requests.Response:
    resp = _session.get(url, params=params, headers=headers or {}, timeout=config.HTTP_TIMEOUT)
    resp.raise_for_status()  # turn HTTP 4xx/5xx into an exception instead of bad data
    return resp
