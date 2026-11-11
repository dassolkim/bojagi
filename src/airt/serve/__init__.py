"""Serve side. Public: Catalog and its result types. `airt.serve.mcp.build_server`, `airt.serve.http.build_app` and `airt.serve.chat.build_chat` are the adapter entries."""

from airt.serve._catalog import (
    AgentError,
    Catalog,
    DatasetDescription,
    DatasetHit,
    ProvenanceTrace,
    QueryRejected,
    QueryResult,
)
from airt.serve._intake import (
    IntakeBuilt,
    IntakeRecordResult,
    IntakeRequest,
    IntakeResponse,
    IntakeSkip,
)
from airt.serve._report import Report, build_report

__all__ = [
    "AgentError",
    "Catalog",
    "DatasetDescription",
    "DatasetHit",
    "IntakeBuilt",
    "IntakeRecordResult",
    "IntakeRequest",
    "IntakeResponse",
    "IntakeSkip",
    "ProvenanceTrace",
    "QueryRejected",
    "QueryResult",
    "Report",
    "build_report",
]
