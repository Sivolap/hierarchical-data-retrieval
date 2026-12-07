import logging


def setup_logging(level: int = logging.WARNING) -> None:
    """Configure stderr logging and the application's log level."""
    logging.basicConfig(
        level=logging.WARNING, format="%(levelname)s: %(message)s"
    )
    logging.getLogger("tnsr_org").setLevel(level)
