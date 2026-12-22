"""Run recording and the self-contained HTML report built from it."""

from cubesat_testbed.report.comparison_html import render_comparison, write_comparison
from cubesat_testbed.report.html_report import render_report, write_report
from cubesat_testbed.report.recorder import (
    RecordedAssertion,
    RecordedDrop,
    RecordedEvent,
    RecordedFault,
    RecordedFrame,
    RecordedStep,
    RunRecorder,
    describe_step,
    format_virtual_time,
)
from cubesat_testbed.report.run_record import (
    build_run_record,
    compare_run_records,
    load_run_record,
    source_hash,
    write_run_record,
)

__all__ = [
    "RecordedAssertion",
    "RecordedDrop",
    "RecordedEvent",
    "RecordedFault",
    "RecordedFrame",
    "RecordedStep",
    "RunRecorder",
    "build_run_record",
    "compare_run_records",
    "describe_step",
    "format_virtual_time",
    "load_run_record",
    "render_comparison",
    "render_report",
    "source_hash",
    "write_comparison",
    "write_report",
    "write_run_record",
]
