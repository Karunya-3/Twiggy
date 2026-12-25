"""Structured logging setup for Twiggy Genie backend."""

import logging
import sys


def setup_logging(environment: str = "development") -> None:
    """Configure root and uvicorn loggers with consistent formatting."""
    level = logging.DEBUG if environment.lower() == "development" else logging.INFO
    log_format = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"

    logging.basicConfig(
        level=level,
        format=log_format,
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[logging.StreamHandler(sys.stdout)],
        force=True,
    )
    # Reduce noisy third-party driver logs in normal operation
    logging.getLogger("pymongo").setLevel(logging.WARNING)
