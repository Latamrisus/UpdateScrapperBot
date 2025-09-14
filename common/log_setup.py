import logging
import sys
from pathlib import Path
from types import FrameType
from typing import Optional, cast


class CustomFormatter(logging.Formatter):
    default_formats = {  # noqa: RUF012
        logging.DEBUG: "[%(asctime)s] %(name)s | %(levelname)-7s | %(filename)s:%(lineno)d | %(message)s",  # noqa: E501
        logging.INFO: "[%(asctime)s] %(name)s | %(levelname)-7s | %(message)s",
        logging.WARNING: "[%(asctime)s] %(name)s | %(levelname)-7s | %(filename)s:%(lineno)d | %(message)s",  # noqa: E501
        logging.ERROR: "[%(asctime)s] %(name)s | %(levelname)-7s | %(filename)s:%(lineno)d | %(message)s",  # noqa: E501
        logging.CRITICAL: "[%(asctime)s] %(name)s | %(levelname)-7s | %(filename)s:%(lineno)d | %(message)s",  # noqa: E501
    }

    def __init__(self, use_colors: bool = True) -> None:
        super().__init__()
        self.use_colors = use_colors

        self.COLOR_CODES = {
            logging.DEBUG: "\x1b[38;21m",
            logging.INFO: "\x1b[32;21m",
            logging.WARNING: "\x1b[33;21m",
            logging.ERROR: "\x1b[31;21m",
            logging.CRITICAL: "\x1b[31;1m",
        }
        self.RESET_CODE = "\x1b[0m"

    def format(self, record: logging.LogRecord) -> str:
        fmt = self.default_formats.get(record.levelno, self.default_formats[logging.INFO])

        if self.use_colors and record.levelno in self.COLOR_CODES:
            color = self.COLOR_CODES[record.levelno]
            reset = self.RESET_CODE
            fmt = color + fmt + reset

        self._style._fmt = fmt  # noqa: SLF001
        return super().format(record)


class InterceptHandler(logging.Handler):

    def __init__(self, target_logger: Optional[logging.Logger] = None) -> None:
        super().__init__()
        if target_logger is None:
            self.target_logger = logging.getLogger()
        else:
            self.target_logger = target_logger

    def emit(self, record: logging.LogRecord) -> None:  # pragma: no cover
        level = record.levelno

        frame = logging.currentframe()
        depth = 2
        logging_mod_dir = str(Path(logging.__file__).parent)
        while frame is not None and str(Path(frame.f_code.co_filename).resolve()).startswith(
            logging_mod_dir,
        ):
            frame = cast(FrameType, frame.f_back)
            depth += 1

        try:
            self.target_logger.log(
                level,
                record.getMessage(),
                exc_info=record.exc_info,
                stacklevel=depth,
            )
        except Exception:  # noqa: BLE001
            sys.stderr.write("Failed to log record in InterceptHandler\n")
            sys.stderr.flush()


def setup_logger(
    name: str = "",
    level: int = logging.INFO,
    use_colors: bool = True,
) -> logging.Logger:
    central_logger = logging.getLogger(name)
    central_logger.setLevel(level)

    if central_logger.hasHandlers():
        central_logger.handlers.clear()

    console_formatter = CustomFormatter(use_colors=use_colors)
    CustomFormatter(use_colors=False)

    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setLevel(level)
    stream_handler.setFormatter(console_formatter)
    central_logger.addHandler(stream_handler)

    root = logging.getLogger()
    if root.hasHandlers():
        root.handlers.clear()

    intercept = InterceptHandler(target_logger=central_logger)
    intercept.setLevel(level)
    root.addHandler(intercept)

    central_logger.propagate = False

    return central_logger
