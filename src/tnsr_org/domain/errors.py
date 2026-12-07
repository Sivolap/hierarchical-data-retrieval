class SnapshotError(ValueError):
    """A snapshot is unreadable or violates the organization rules."""


class EmployeeNotFoundError(LookupError):
    """No employee with an office was found for the given ID."""


class InvalidEmployeeIdError(ValueError):
    """The employee ID is outside the supported range."""
