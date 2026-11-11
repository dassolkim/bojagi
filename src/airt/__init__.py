"""airt: raw domain data -> Agent-ready Data Products. Public surface: Workspace and Catalog."""

from airt.serve import Catalog
from airt.workspace import OnboardResult, Outcome, Workspace

__version__ = "0.0.1"
__all__ = ["Catalog", "OnboardResult", "Outcome", "Workspace", "__version__"]
