"""Safe application mapping from repository failures to public tool errors."""

from nexus.domain.tool_contracts import ErrorCode, ToolError
from nexus.ports.errors import RepositoryExecutionError, RepositoryTimeoutError


def tool_error_for_repository_failure(error: Exception) -> ToolError:
    """Map classified repository failures without copying exception text."""
    if isinstance(error, RepositoryTimeoutError):
        return ToolError(ErrorCode.DB_TIMEOUT, retryable=True)
    if isinstance(error, RepositoryExecutionError):
        return ToolError(ErrorCode.DB_ERROR, retryable=True)
    raise TypeError("unsupported repository failure classification")
