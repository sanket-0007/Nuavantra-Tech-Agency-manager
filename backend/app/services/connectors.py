"""Pluggable metric connectors (brief §17.2 — interface only, no paid APIs).

Phase 3 ships the interface + a manual/CSV implementation; any future source
(GA4 export, Search Console, Meta reporting) plugs in by implementing
`MetricConnector` and registering it — routers stay unchanged.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class MetricConnector(Protocol):
    """A source of metric rows.

    Implementations must be read-only with respect to the agency's data and
    return rows already shaped like CSV-mapped rows (date/platform/counters).
    """

    #: stable slug used in API payloads, e.g. "ga4", "meta_ads"
    key: str
    #: human label for the UI picker
    label: str

    def fetch(
        self,
        *,
        agency_id: str,
        client_id: str,
        date_from: str,
        date_to: str,
    ) -> list[dict[str, Any]]:
        """Return metric rows for the window. Raise ConnectorError on failure."""
        ...


class ConnectorError(RuntimeError):
    """A connector failed to fetch (network, auth, upstream limit)."""


class ManualConnector:
    """The built-in 'connector': rows come from manual entry or CSV import.

    Exists so the connector registry is never empty and API consumers can list
    sources without special-casing.
    """

    key = "manual"
    label = "Manual entry / CSV"

    def fetch(self, *, agency_id: str, client_id: str, date_from: str,
              date_to: str) -> list[dict[str, Any]]:
        return []


_registry: dict[str, MetricConnector] = {}


def register_connector(connector: MetricConnector) -> None:
    _registry[connector.key] = connector


def get_connector(key: str) -> MetricConnector:
    connector = _registry.get(key)
    if connector is None:
        raise ConnectorError(f"Unknown connector {key!r}.")
    return connector


def list_connectors() -> list[dict[str, str]]:
    return [
        {"key": c.key, "label": c.label}
        for c in sorted(_registry.values(), key=lambda c: c.key)
    ]


# Built-ins registered at import time.
register_connector(ManualConnector())
