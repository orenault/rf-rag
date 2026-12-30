"""Shared direct connection to the configured RF-RAG API."""
from contextlib import contextmanager
from http.client import HTTPConnection, HTTPException
import json

import click

from rf_rag.cli.i18n import tr
from rf_rag.config.settings import settings


def decode(data: bytes) -> dict:
    try:
        payload = json.loads(data)
    except ValueError as exc:
        raise click.ClickException(tr("invalid_response")) from exc
    if not isinstance(payload, dict):
        raise click.ClickException(tr("invalid_response"))
    return payload


@contextmanager
def request(path, *, port=None, body=None, connection_class=None, timeout=15):
    host = settings.api_host
    port = settings.api_port if port is None else port
    connection = (connection_class or HTTPConnection)(host, port, timeout=timeout)
    try:
        if body is None:
            connection.request("GET", path)
        else:
            connection.request("POST", path, json.dumps(body).encode(),
                               {"Content-Type": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            detail = decode(response.read()).get("detail", tr("invalid_response"))
            raise click.ClickException(f"HTTP {response.status}: {detail}")
        yield response
    except (OSError, HTTPException) as exc:
        raise click.ClickException(tr("unreachable", host=host, port=port)) from exc
    finally:
        connection.close()


def get(path: str, *, port=None, timeout=15) -> dict:
    with request(path, port=port, timeout=timeout) as response:
        return decode(response.read())
