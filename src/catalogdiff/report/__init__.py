from catalogdiff.report.core import build_report, compute_exit_code
from catalogdiff.report.models import EXIT_ERROR, EXIT_GATE_FAILED, EXIT_OK, REPORT_SCHEMA_VERSION, Report
from catalogdiff.report.severity_order import DISPLAY_ORDER, SEVERITY_RANK

__all__ = [
    "DISPLAY_ORDER",
    "EXIT_ERROR",
    "EXIT_GATE_FAILED",
    "EXIT_OK",
    "REPORT_SCHEMA_VERSION",
    "Report",
    "SEVERITY_RANK",
    "build_report",
    "compute_exit_code",
]
