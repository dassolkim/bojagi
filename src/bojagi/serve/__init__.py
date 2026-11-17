"""Serve side. Public: Catalog and its result types. `bojagi.serve.mcp.build_server`, `bojagi.serve.http.build_app` and `bojagi.serve.chat.build_chat` are the adapter entries."""

from bojagi.serve._catalog import (
    AgentError,
    Catalog,
    DatasetDescription,
    DatasetHit,
    ProvenanceTrace,
    QueryRejected,
    QueryResult,
)
from bojagi.serve._intake import (
    IntakeBuilt,
    IntakeRecordResult,
    IntakeRequest,
    IntakeResponse,
    IntakeSkip,
)
from bojagi.serve._report import Report, build_report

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
