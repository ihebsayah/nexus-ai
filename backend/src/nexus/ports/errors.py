"""Framework-independent failures raised at repository port boundaries."""


class RepositoryError(Exception):
    """Base for safe repository classifications; carries no driver detail."""

    def __init__(self) -> None:
        super().__init__("Repository operation failed")


class RepositoryTimeoutError(RepositoryError):
    """A repository operation exceeded its configured deadline."""

    def __init__(self) -> None:
        Exception.__init__(self, "Repository operation timed out")


class RepositoryExecutionError(RepositoryError):
    """A database operation failed for a reason other than its deadline."""

    def __init__(self) -> None:
        Exception.__init__(self, "Repository operation failed")
