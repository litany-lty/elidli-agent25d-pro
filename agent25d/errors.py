"""Typed errors and deterministic CLI exit codes for Agent25D Pro."""

from __future__ import annotations

EXIT_OK = 0
EXIT_RUNTIME = 1
EXIT_VALIDATION = 2
EXIT_ENVIRONMENT = 3
EXIT_MANUAL_REQUIRED = 4
EXIT_RENDER_QC = 5


class Agent25DError(Exception):
    """Base structured error with machine-readable code and exit status."""

    exit_code: int = EXIT_RUNTIME
    error_code: str = "runtime_error"

    def __init__(self, message: str, *, details: dict | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}

    def to_dict(self) -> dict:
        return {
            "ok": False,
            "error": self.error_code,
            "exit_code": self.exit_code,
            "message": self.message,
            "details": self.details,
        }


class ValidationError(Agent25DError):
    exit_code = EXIT_VALIDATION
    error_code = "validation_error"


class PathSecurityError(Agent25DError):
    exit_code = EXIT_VALIDATION
    error_code = "path_security_error"


class EnvironmentError(Agent25DError):
    exit_code = EXIT_ENVIRONMENT
    error_code = "environment_error"


class ManualRequiredError(Agent25DError):
    exit_code = EXIT_MANUAL_REQUIRED
    error_code = "manual_required"


class RenderQCError(Agent25DError):
    exit_code = EXIT_RENDER_QC
    error_code = "render_qc_failed"
