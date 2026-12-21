"""Failures a caller can report without a traceback."""


class ChaosError(Exception):
    def __init__(self, message: str, code: int = 2) -> None:
        super().__init__(message)
        self.code = code
