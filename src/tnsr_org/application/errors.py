class StorageError(RuntimeError):
    """A storage operation failed."""


class ConfigurationError(RuntimeError):
    """An application setting is missing or invalid."""


class DatabaseConfigurationError(ConfigurationError):
    """Database connection settings are missing."""


class DatabaseConnectionError(StorageError):
    """A database connection could not be opened or maintained."""


class SchemaNotInitializedError(StorageError):
    """The selected database is missing the organization schema."""
