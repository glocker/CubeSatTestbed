"""Command-line interface for the CubeSat Testbed."""

from __future__ import annotations

import argparse
import importlib
import io
import json
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any, cast

from cubesat_testbed.cases import CASE_NAMES, VARIANTS, CaseStudy, ExpectedSummary, get_case
from cubesat_testbed.cases.evidence import record_case_evidence
from cubesat_testbed.clock import Clock, RealTimeClock
from cubesat_testbed.config import (
    KissTransportConfig,
    NodeMode,
    SocketCanTransportConfig,
    TestbedConfig,
    ZmqTransportConfig,
    load_scenario,
    load_testbed_config,
)
from cubesat_testbed.examples import (
    DEFAULT_EXAMPLE_NAME,
    SCENARIO_FILENAME,
    SETUP_FILENAME,
    Example,
    available_examples,
    get_example,
)
from cubesat_testbed.layout_import import LayoutImportError, import_layout, render_packet_toml
from cubesat_testbed.modules import ObcPeerRule, obc_peer_rules_from_config
from cubesat_testbed.report import (
    RunRecorder,
    build_run_record,
    compare_run_records,
    load_run_record,
    source_hash,
    write_comparison,
    write_report,
    write_run_record,
)
from cubesat_testbed.scenario import (
    ScenarioRunResult,
    build_obc_rules_from_file,
    format_dropped_packet,
    format_junit_error_xml,
    format_junit_xml,
    run_scenario,
    run_scenario_files,
)
from cubesat_testbed.scenario.assertions import AssertionResult
from cubesat_testbed.transport import format_bus_fault

_EXIT_SUCCESS = 0
_EXIT_ASSERTION_FAILURE = 1
_EXIT_EXECUTION_ERROR = 2
_EXIT_INTERRUPTED = 130


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cubesat-testbed",
        description="Run CubeSat Testbed deterministic simulation and hardware-in-the-loop scenarios.",
    )
    subcommands = parser.add_subparsers(dest="command", required=True)

    run_parser = subcommands.add_parser(
        "run",
        help="run a scenario against a setup config",
        description=(
            "Run a YAML scenario against a TOML setup config. The setup's transport decides "
            "what it runs on: the in-memory bus (the default, fully simulated), SocketCAN, a "
            "serial KISS line or a ZeroMQ hub for real peers. Add --realtime to pace virtual "
            "time against wall-clock time so a real peer has time to answer. Pass --example "
            "NAME instead to run one of the setups shipped with the package."
        ),
    )
    run_parser.add_argument(
        "-c",
        "--config",
        type=Path,
        metavar="PATH",
        help="path to the testbed setup TOML file; required unless --example is given",
    )
    run_parser.add_argument(
        "-s",
        "--scenario",
        type=Path,
        metavar="PATH",
        help="path to the scenario YAML file; required unless --example is given",
    )
    run_parser.add_argument(
        "--example",
        metavar="NAME",
        default=None,
        help=(
            "run a packaged example in place instead of --config/--scenario, so a fresh "
            f"install has something to run; one of: {_example_name_list()}"
        ),
    )
    run_parser.add_argument(
        "--module-import",
        action="append",
        metavar="MODULE",
        dest="module_imports",
        default=None,
        help=(
            "import a Python module before parsing the config, so the module types it "
            "registers can be used as module_type values; repeatable. The working "
            "directory is importable, so a plain my_modules.py next to the setup file works"
        ),
    )
    run_parser.add_argument(
        "--rules",
        type=Path,
        metavar="PATH",
        default=None,
        help=(
            "path to a standalone OBC Peer rules TOML file overriding a setup's "
            "inline [nodes.<node>.rules.*]"
        ),
    )
    run_parser.add_argument(
        "--realtime",
        action="store_true",
        help=(
            "pace virtual time against wall-clock time instead of jumping through it, "
            "so a real software/hardware peer gets time to respond; required for HIL runs"
        ),
    )
    run_parser.add_argument(
        "--trace",
        action="store_true",
        help=(
            "write a decoded per-frame wire trace to stderr: virtual timestamp, direction, "
            "CSP header fields, raw bytes and the decoded command/telemetry signal"
        ),
    )
    run_parser.add_argument(
        "--html",
        type=Path,
        metavar="PATH",
        help=(
            "write a self-contained HTML report of the run to PATH: assertions linked to the "
            "frames they were judged on, the decoded frame timeline with filters, signal "
            "plots over virtual time, dropped packets and the scenario steps. One offline "
            "file, written even when the run aborts; composes with --json and --quiet"
        ),
    )
    run_parser.add_argument(
        "--record",
        type=Path,
        metavar="PATH",
        help="write a stable machine-readable run record for later comparison",
    )
    run_parser.add_argument(
        "--quiet",
        action="store_true",
        help="suppress normal stdout output; stderr warnings/errors are still emitted",
    )
    run_parser.add_argument(
        "--json",
        action="store_true",
        help="emit a machine-readable JSON result to stdout; takes precedence over --quiet",
    )
    run_parser.add_argument(
        "--junit-xml",
        type=Path,
        metavar="PATH",
        default=None,
        help="write a JUnit XML report to PATH, one testcase per assertion",
    )
    run_parser.set_defaults(handler=_run_command)

    case_parser = subcommands.add_parser(
        "case", help="inspect and reproduce packaged investigations"
    )
    case_parser.set_defaults(handler=_case_command)
    cases = case_parser.add_subparsers(dest="case_command", required=True)
    cases.add_parser("list", help="list packaged cases")
    show = cases.add_parser("show", help="explain a case, its architecture and its sources")
    show.add_argument("name")
    show.add_argument(
        "--copy-to", type=Path, metavar="DIR", help="copy inputs into a new directory"
    )
    case_run = cases.add_parser(
        "run",
        help="reproduce all expected outcomes, or run a single variant",
        description="All variants: exit 0 if the expected PASS/FAIL/PASS is reproduced. "
        "One variant: use normal run exit codes (including 1 for the deliberate failure).",
    )
    case_run.add_argument("name")
    case_run.add_argument("--variant", choices=VARIANTS, help="run only this variant")
    case_run.add_argument(
        "--html-dir", type=Path, metavar="DIR", help="write one HTML report per run"
    )
    case_run.add_argument(
        "--record-dir", type=Path, metavar="DIR", help="write one JSON run record per variant"
    )
    case_run.add_argument("--trace", action="store_true", help="trace frames to stderr")
    case_run.add_argument("--json", action="store_true", help="emit one JSON document")
    case_run.add_argument("--quiet", action="store_true", help="suppress text output")

    compare_parser = subcommands.add_parser(
        "compare",
        help="compare two deterministic run records or two packaged case variants",
        description=(
            "Report pre-run input differences and the first observable runtime divergence. "
            "The result establishes chronology and recorder provenance, not causality."
        ),
    )
    compare_parser.add_argument("left", help="left record path, or case variant with --case")
    compare_parser.add_argument("right", help="right record path, or case variant with --case")
    compare_parser.add_argument(
        "--case", metavar="NAME", help="run and compare two packaged variants"
    )
    compare_parser.add_argument(
        "--html", type=Path, metavar="PATH", help="write self-contained HTML"
    )
    compare_parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    compare_parser.add_argument("--quiet", action="store_true", help="suppress text output")
    compare_parser.set_defaults(handler=_compare_command)

    init_parser = subcommands.add_parser(
        "init",
        help="copy a runnable example setup and scenario into a directory",
        description=(
            "Materialise a packaged example -- a setup TOML, a scenario YAML and a README "
            "explaining them -- into DIR, so an installed package has something to run "
            "and to edit without cloning the repository."
        ),
    )
    init_parser.add_argument(
        "directory",
        nargs="?",
        type=Path,
        default=Path(),
        metavar="DIR",
        help="directory to write the example into; created if missing, defaults to '.'",
    )
    init_parser.add_argument(
        "--example",
        metavar="NAME",
        default=DEFAULT_EXAMPLE_NAME,
        help=f"which example to copy; one of: {_example_name_list()} (default: %(default)s)",
    )
    init_parser.add_argument(
        "--force",
        action="store_true",
        help="overwrite existing files in DIR instead of refusing to clobber them",
    )
    init_parser.add_argument(
        "--list",
        action="store_true",
        dest="list_examples",
        help="list the available examples and exit without writing anything",
    )
    init_parser.set_defaults(handler=_init_command)

    import_parser = subcommands.add_parser(
        "import-layout",
        help="convert a Kaitai, ICD CSV or XTCE layout to setup TOML",
        description=(
            "Read one fixed telemetry layout and write an editable "
            "[nodes.<node>.packets.<packet>] TOML section. Unsupported source elements are "
            "reported individually and never omitted silently."
        ),
    )
    import_parser.add_argument("format", choices=("ksy", "csv", "xtce"))
    import_parser.add_argument("path", type=Path, metavar="PATH")
    import_parser.add_argument("--node", required=True, metavar="NAME")
    import_parser.add_argument("--packet", required=True, metavar="NAME")
    import_parser.add_argument("--source-port", required=True, type=int, metavar="PORT")
    import_parser.add_argument("--destination-port", required=True, type=int, metavar="PORT")
    import_parser.add_argument("--to", dest="destination_node", metavar="NODE")
    root_group = import_parser.add_mutually_exclusive_group()
    root_group.add_argument("--type", dest="kaitai_type", metavar="NAME")
    root_group.add_argument("--container", dest="xtce_container", metavar="NAME")
    import_parser.add_argument("-o", "--output", type=Path, metavar="PATH")
    import_parser.set_defaults(handler=_import_layout_command)

    return parser


def _example_name_list() -> str:
    return ", ".join(example.name for example in available_examples())


def _import_layout_command(args: argparse.Namespace) -> int:
    root = args.kaitai_type if args.format == "ksy" else args.xtce_container
    try:
        layout = import_layout(args.path, source_format=args.format, root=root)
        rendered = render_packet_toml(
            layout,
            node=args.node,
            packet=args.packet,
            source_port=args.source_port,
            destination_port=args.destination_port,
            destination_node=args.destination_node,
        )
        if args.output is None:
            print(rendered, end="")
        else:
            args.output.write_text(rendered, encoding="utf-8")
    except (LayoutImportError, OSError, ValueError) as exc:
        _print_error(
            str(exc),
            json_output=False,
            exit_code=_EXIT_EXECUTION_ERROR,
            kind="execution_error",
        )
        return _EXIT_EXECUTION_ERROR
    return _EXIT_SUCCESS


def _case_command(args: argparse.Namespace) -> int:
    try:
        if args.case_command == "list":
            for name in CASE_NAMES:
                case = get_case(name)
                print(f"{name}  [{case.manifest.provenance.claim_level}] {case.manifest.summary}")
            return _EXIT_SUCCESS
        case = get_case(args.name)
        if args.case_command == "show":
            if args.copy_to is not None:
                case.copy_to(args.copy_to)
            print(case.describe())
            return _EXIT_SUCCESS
        return _run_case(case, args)
    except (OSError, ValueError, RuntimeError) as exc:
        _print_error(
            str(exc),
            json_output=getattr(args, "json", False),
            exit_code=_EXIT_EXECUTION_ERROR,
            kind="execution_error",
        )
        return _EXIT_EXECUTION_ERROR


def _run_case(case: CaseStudy, args: argparse.Namespace) -> int:
    names = (args.variant,) if args.variant else VARIANTS
    verbose = not (args.json or args.quiet)
    if verbose:
        print(case.manifest.provenance.render_text())
    if args.html_dir is not None:
        args.html_dir.mkdir(parents=True, exist_ok=True)
    if args.record_dir is not None:
        args.record_dir.mkdir(parents=True, exist_ok=True)
    runs = {}
    records: dict[str, dict[str, object]] = {}
    baseline: RunRecorder | None = None
    reproduced = True
    exit_code = _EXIT_SUCCESS
    for name in names:
        variant = case.manifest.variants[name]
        if verbose:
            print(f"CASE {case.name} / {name}")
        if args.trace:
            print(f"CASE {case.name} / {name}", file=sys.stderr)
        recorder = RunRecorder()
        recorder.case_provenance = case.manifest.provenance.model_dump(mode="json")
        rules = build_obc_rules_from_file(case.directory / variant.rules) if variant.rules else None
        result = run_scenario(
            load_scenario(case.directory / variant.scenario, setup=case.setup),
            case.setup,
            output=None if verbose else io.StringIO(),
            obc_rules=rules,
            trace=sys.stderr if args.trace else None,
            recorder=recorder,
        )
        record_case_evidence(case.name, recorder, result, baseline, rules)
        if name == "baseline":
            baseline = recorder
        record = build_run_record(
            recorder,
            result,
            exit_code=_exit_code_for_result(result),
            effective_rules=_effective_obc_rules(case.setup, rules),
            source_hashes=_case_source_hashes(case, variant),
        )
        records[name] = record
        if args.record_dir is not None:
            write_run_record(args.record_dir / f"{name}.run.json", record)
        if args.html_dir is not None:
            recorder.related_reports = {
                other: case.manifest.variants[other].report for other in names if other != name
            }
            if set(names) == set(VARIANTS):
                if name in {"baseline", "failure"}:
                    recorder.related_reports["baseline → failure comparison"] = (
                        "baseline-vs-failure.html"
                    )
                if name in {"failure", "fixed"}:
                    recorder.related_reports["failure → fixed comparison"] = "failure-vs-fixed.html"
            write_report(args.html_dir / variant.report, recorder, result)
        actual = ExpectedSummary.from_result(result)
        matches = actual == variant.expected
        reproduced = reproduced and matches
        run_code = _exit_code_for_result(result)
        if args.variant:
            exit_code = run_code
        elif not matches:
            exit_code = _EXIT_ASSERTION_FAILURE
        if args.json:
            runs[name] = {
                **_result_payload(result, exit_code=run_code),
                "evidence": {key: asdict(point) for key, point in recorder.evidence.items()},
                "expected": variant.expected.model_dump(),
                "matches_expected": matches,
            }
        elif verbose:
            for point in recorder.evidence.values():
                print(f"EVIDENCE frame #{point.frame_id} {point.describe()}")
            _print_run_summary(result)
            if not matches:
                print(f"MISMATCH expected {variant.expected}; got {actual}")
    if args.html_dir is not None and set(names) == set(VARIANTS):
        write_comparison(
            args.html_dir / "baseline-vs-failure.html",
            compare_run_records(records["baseline"], records["failure"]),
        )
        write_comparison(
            args.html_dir / "failure-vs-fixed.html",
            compare_run_records(records["failure"], records["fixed"]),
        )
    if args.json:
        _print_json(
            {
                "case": case.name,
                "provenance": case.manifest.provenance.model_dump(mode="json"),
                "reproduced": reproduced,
                "exit_code": exit_code,
                "runs": runs,
            }
        )
    elif verbose:
        print(f"CASE {case.name}: {'REPRODUCED' if reproduced else 'MISMATCH'}")
    return exit_code


def _case_source_hashes(case: CaseStudy, variant: object) -> dict[str, str]:
    scenario = cast("Any", variant).scenario
    rules = cast("Any", variant).rules
    paths = {
        "case_manifest": case.directory / "case.toml",
        "setup": case.directory / "setup.toml",
        "scenario": case.directory / scenario,
    }
    if rules is not None:
        paths["rules"] = case.directory / rules
    return {name: source_hash(path) for name, path in paths.items()}


def _compare_command(args: argparse.Namespace) -> int:
    try:
        if args.case is None:
            left = load_run_record(Path(args.left))
            right = load_run_record(Path(args.right))
        else:
            case = get_case(args.case)
            left = _case_variant_record(case, args.left)
            right = _case_variant_record(case, args.right)
        comparison = compare_run_records(left, right)
        if args.html is not None:
            write_comparison(args.html, comparison)
        exit_code = _EXIT_SUCCESS if comparison["identical"] else _EXIT_ASSERTION_FAILURE
        if args.json:
            _print_json(comparison)
        elif not args.quiet:
            _print_comparison(comparison)
        return exit_code
    except (OSError, ValueError, RuntimeError) as exc:
        _print_error(
            str(exc), json_output=args.json, exit_code=_EXIT_EXECUTION_ERROR, kind="execution_error"
        )
        return _EXIT_EXECUTION_ERROR


def _case_variant_record(case: CaseStudy, name: str) -> dict[str, object]:
    try:
        variant = case.manifest.variants[name]
    except KeyError:
        raise ValueError(
            f"unknown variant {name!r}; available variants: {', '.join(VARIANTS)}"
        ) from None
    rules = build_obc_rules_from_file(case.directory / variant.rules) if variant.rules else None
    recorder = RunRecorder()
    recorder.case_provenance = case.manifest.provenance.model_dump(mode="json")
    result = run_scenario(
        load_scenario(case.directory / variant.scenario, setup=case.setup),
        case.setup,
        output=io.StringIO(),
        obc_rules=rules,
        recorder=recorder,
    )
    return build_run_record(
        recorder,
        result,
        exit_code=_exit_code_for_result(result),
        effective_rules=_effective_obc_rules(case.setup, rules),
        source_hashes=_case_source_hashes(case, variant),
    )


def _print_comparison(comparison: dict[str, object]) -> None:
    print("IDENTICAL" if comparison["identical"] else "DIFFERENT")
    for difference in cast("list[dict[str, object]]", comparison["input_differences"]):
        print(f"INPUT {difference['path']}: {difference['change']}")
    overall = cast("dict[str, object] | None", comparison["first_divergence"])
    if overall is not None and overall["kind"] == "input":
        difference = cast("dict[str, object]", overall["difference"])
        print(f"FIRST DIVERGENCE pre-run input {difference['path']}")
    first = cast("dict[str, object] | None", comparison["first_observable_divergence"])
    if first is None:
        print("FIRST RUNTIME DIVERGENCE none")
    else:
        left = cast("dict[str, object] | None", first.get("left"))
        right = cast("dict[str, object] | None", first.get("right"))
        event = right or left or {}
        print(
            f"FIRST RUNTIME DIVERGENCE {first['change']} "
            f"t={event.get('time_us')} kind={event.get('kind')} alignment={first['alignment']}"
        )
    summary = cast("dict[str, int]", comparison["summary"])
    if summary:
        print("LATER DIFFERENCES " + " ".join(f"{key}={value}" for key, value in summary.items()))
    print(str(comparison["causality_note"]))


def _effective_obc_rules(
    setup: TestbedConfig,
    overrides: dict[str, tuple[ObcPeerRule, ...]] | None,
) -> dict[str, tuple[ObcPeerRule, ...]]:
    effective = {
        name: obc_peer_rules_from_config(node.rules)
        for name, node in setup.nodes.items()
        if node.rules
    }
    if overrides is not None:
        effective.update(overrides)
    return effective


def _run_command(args: argparse.Namespace) -> int:
    suppress_assertion_output = bool(args.quiet or args.json)
    output = io.StringIO() if suppress_assertion_output else None
    clock: Clock | None = RealTimeClock() if args.realtime else None
    recorder = RunRecorder() if args.html is not None or args.record is not None else None

    started = time.perf_counter()
    try:
        # Before the config is read: a module type only exists once the package
        # defining it has been imported, and module_type is validated at parse time.
        _import_module_packages(args.module_imports)
        config_path, scenario_path = _resolve_run_inputs(args)
        # The setup is loaded here as well as inside run_scenario_files, because the
        # transport/--realtime mismatch is a CLI-level warning and has to be raised
        # before the run starts. Both loads fail the same way, so a bad config still
        # reports one concise error and exit code 2.
        setup = load_testbed_config(config_path)
        _warn_on_unpaced_transport(setup, realtime=args.realtime)
        _warn_on_self_addressed_telemetry(setup)
        obc_rules = build_obc_rules_from_file(args.rules) if args.rules is not None else None
        result = run_scenario_files(
            config_path,
            scenario_path,
            output=output,
            obc_rules=obc_rules,
            clock=clock,
            # The trace goes to stderr precisely so it stays out of the way of
            # --json/--quiet stdout, which is why it ignores both flags.
            trace=sys.stderr if args.trace else None,
            recorder=recorder,
        )
    except Exception as exc:  # noqa: BLE001
        # CLI contract: execution errors map to 2; assertion failures map to 1 via result.passed.
        if recorder is not None and args.html is not None:
            # A run that aborts is when the report is most wanted; it shows what was
            # recorded up to the error. Failing to write it must not hide the real error.
            try:
                write_report(args.html, recorder, None, error=str(exc))
            except OSError as write_error:
                print(f"warning: could not write the HTML report: {write_error}", file=sys.stderr)
        if args.junit_xml is not None:
            try:
                _write_junit_error_xml(
                    args.junit_xml, str(exc), kind="execution_error", started=started
                )
            except OSError as write_error:
                _warn_junit_write_failed(args.junit_xml, write_error)
        _print_error(
            str(exc),
            json_output=args.json,
            exit_code=_EXIT_EXECUTION_ERROR,
            kind="execution_error",
        )
        return _EXIT_EXECUTION_ERROR

    if args.junit_xml is not None:
        elapsed = time.perf_counter() - started
        try:
            args.junit_xml.write_text(
                format_junit_xml(result, wall_time_seconds=elapsed), encoding="utf-8"
            )
        except OSError as exc:
            _print_error(
                f"could not write the JUnit XML report to {args.junit_xml}: {exc}",
                json_output=args.json,
                exit_code=_EXIT_EXECUTION_ERROR,
                kind="report_error",
            )
            return _EXIT_EXECUTION_ERROR

    if recorder is not None and args.record is not None:
        try:
            record = build_run_record(
                recorder,
                result,
                exit_code=_exit_code_for_result(result),
                effective_rules=_effective_obc_rules(setup, obc_rules),
                source_hashes={
                    "setup": source_hash(config_path),
                    "scenario": source_hash(scenario_path),
                    **({"rules": source_hash(args.rules)} if args.rules is not None else {}),
                },
            )
            write_run_record(args.record, record)
        except (OSError, ValueError, TypeError) as exc:
            _print_error(
                f"could not write run record to {args.record}: {exc}",
                json_output=args.json,
                exit_code=_EXIT_EXECUTION_ERROR,
                kind="report_error",
            )
            return _EXIT_EXECUTION_ERROR
        if not args.quiet:
            print(f"run record written to {args.record}", file=sys.stderr)

    if recorder is not None and args.html is not None:
        try:
            write_report(args.html, recorder, result)
        except OSError as exc:
            _print_error(
                f"could not write the HTML report to {args.html}: {exc}",
                json_output=args.json,
                exit_code=_EXIT_EXECUTION_ERROR,
                kind="report_error",
            )
            return _EXIT_EXECUTION_ERROR
        if not args.quiet:
            print(f"html report written to {args.html}", file=sys.stderr)

    if not result.assertions:
        print("warning: 0 assertions in scenario", file=sys.stderr)

    exit_code = _exit_code_for_result(result)
    if args.json:
        _print_json(_result_payload(result, exit_code=exit_code))
    elif not args.quiet:
        _print_run_summary(result)
    return exit_code


def _import_module_packages(module_names: Sequence[str] | None) -> None:
    """Import each ``--module-import`` target so its module types register.

    The working directory is prepended to ``sys.path`` first. A console script
    puts its own ``bin`` directory there instead of the caller's, so without
    this a ``my_modules.py`` sitting next to the setup file -- the layout
    ``init`` produces and the natural one for a project's own subsystem model
    -- would not be importable, and only installed packages would work.

    An import failure is raised as a ``ValueError`` so the CLI reports it like
    any other execution error (exit code 2, ``--json`` honoured) rather than
    dumping a traceback.
    """

    if not module_names:
        return

    working_directory = str(Path.cwd())
    if working_directory not in sys.path:
        sys.path.insert(0, working_directory)

    for module_name in module_names:
        try:
            importlib.import_module(module_name)
        except ImportError as exc:
            raise ValueError(
                f"--module-import {module_name!r} could not be imported: {exc}"
            ) from exc


def _resolve_run_inputs(args: argparse.Namespace) -> tuple[Path, Path]:
    """Return the setup and scenario paths the run was asked for.

    Raises ``ValueError`` for every bad combination, so a missing flag reports
    the same concise error and exit code 2 as an unreadable config -- including
    in ``--json`` mode, which is why this is not an ``argparse`` requirement.
    """

    if args.example is not None:
        if args.config is not None or args.scenario is not None:
            raise ValueError("--example cannot be combined with --config/--scenario")
        example = get_example(args.example)
        return example.setup_path, example.scenario_path
    if args.config is None or args.scenario is None:
        raise ValueError(
            "either --example NAME, or both --config and --scenario, must be given "
            f"(available examples: {_example_name_list()})"
        )
    return cast("Path", args.config), cast("Path", args.scenario)


def _init_command(args: argparse.Namespace) -> int:
    if args.list_examples:
        _print_example_list()
        return _EXIT_SUCCESS

    try:
        example = get_example(args.example)
        written = example.copy_to(args.directory, force=args.force)
    except (OSError, ValueError) as exc:
        _print_error(
            str(exc),
            json_output=False,
            exit_code=_EXIT_EXECUTION_ERROR,
            kind="execution_error",
        )
        return _EXIT_EXECUTION_ERROR

    for path in written:
        print(f"wrote {path}")
    print(f"\nnext: {_example_run_command(example, args.directory)}")
    return _EXIT_SUCCESS


def _print_example_list() -> None:
    examples = available_examples()
    width = max(len(example.name) for example in examples)
    for example in examples:
        print(f"{example.name:<{width}}  {example.summary}")


def _example_run_command(example: Example, directory: Path) -> str:
    flags = "".join(f"{flag} " for flag in example.run_flags)
    return (
        f"cubesat-testbed run {flags}"
        f"--config {directory / SETUP_FILENAME} "
        f"--scenario {directory / SCENARIO_FILENAME}"
    )


def _warn_on_unpaced_transport(setup: TestbedConfig, *, realtime: bool) -> None:
    """Warn when a real bus or line is configured but virtual time is not paced against it.

    Without ``--realtime`` the run uses the default ``VirtualClock``, which jumps
    straight to the next scheduled virtual instant and so never gives a real
    ``software``/``hardware`` peer wall-clock time to answer. That is almost
    always a mistake on a SocketCAN, KISS or ZMQ transport -- but not an error: a
    setup on one of them whose nodes are all ``simulated`` still runs correctly
    unpaced, and so does a run deliberately kept fast while a peer is not
    connected yet.
    """

    if realtime:
        return
    if isinstance(setup.transport, SocketCanTransportConfig):
        print(
            f"warning: transport.type='socketcan' (interface {setup.transport.interface!r}) "
            "without --realtime; virtual time is not paced against wall-clock time, so a "
            "real peer gets no time to respond",
            file=sys.stderr,
        )
    elif isinstance(setup.transport, ZmqTransportConfig):
        print(
            f"warning: transport.type='zmq' (hub {setup.transport.publish_endpoint!r}) "
            "without --realtime; virtual time is not paced against wall-clock time, so a "
            "real peer gets no time to respond",
            file=sys.stderr,
        )
    elif isinstance(setup.transport, KissTransportConfig):
        print(
            f"warning: transport.type='kiss' (device {setup.transport.device!r}) "
            "without --realtime; virtual time is not paced against wall-clock time, so a "
            "real peer gets no time to respond",
            file=sys.stderr,
        )


def _warn_on_self_addressed_telemetry(setup: TestbedConfig) -> None:
    """Warn when simulated telemetry cannot reach a peer on a real transport."""

    if not isinstance(
        setup.transport,
        (SocketCanTransportConfig, KissTransportConfig, ZmqTransportConfig),
    ):
        return

    for node_name, node in setup.nodes.items():
        if node.mode is not NodeMode.SIMULATED:
            continue
        for packet in node.telemetry_packets(node_name):
            if packet.to is None:
                print(
                    f"warning: simulated telemetry {packet.label!r} has no 'to' on "
                    f"transport.type={setup.transport.type!r}; it is addressed to its sender "
                    f"(node {node.address}), so a real peer will not receive it",
                    file=sys.stderr,
                )


def _write_junit_error_xml(path: Path, message: str, *, kind: str, started: float) -> None:
    elapsed = time.perf_counter() - started
    path.write_text(
        format_junit_error_xml(message, kind=kind, wall_time_seconds=elapsed),
        encoding="utf-8",
    )


def _warn_junit_write_failed(path: Path, error: OSError) -> None:
    print(f"warning: could not write the JUnit XML report to {path}: {error}", file=sys.stderr)


def _exit_code_for_result(result: ScenarioRunResult) -> int:
    if result.passed:
        return _EXIT_SUCCESS
    return _EXIT_ASSERTION_FAILURE


def _print_run_summary(result: ScenarioRunResult) -> None:
    for dropped in result.dropped_packets:
        print(format_dropped_packet(dropped))
    for fault in result.bus_faults:
        print(format_bus_fault(fault))
    total = len(result.assertions)
    passed = sum(1 for assertion in result.assertions if assertion.passed)
    failed = total - passed
    print(
        f"SUMMARY scenario={result.scenario_name!r} "
        f"assertions={total} passed={passed} failed={failed} "
        f"started_at={result.started_at} finished_at={result.finished_at}"
        + (f" dropped_packets={len(result.dropped_packets)}" if result.dropped_packets else "")
        + (
            f" bus_faults={len(result.bus_faults)} bus_fault_seed={result.bus_fault_seed}"
            if result.bus_fault_seed is not None
            else ""
        )
    )


def _result_payload(result: ScenarioRunResult, *, exit_code: int) -> dict[str, object]:
    total = len(result.assertions)
    passed = sum(1 for assertion in result.assertions if assertion.passed)
    failed = total - passed
    return {
        "scenario": result.scenario_name,
        "passed": result.passed,
        "exit_code": exit_code,
        "started_at": result.started_at,
        "finished_at": result.finished_at,
        "assertions": {
            "total": total,
            "passed": passed,
            "failed": failed,
            "results": [_assertion_payload(assertion) for assertion in result.assertions],
        },
        "dropped_packets": [
            {
                "time": dropped.time,
                "node": dropped.destination,
                "sender": dropped.sender,
                "reason": dropped.reason,
                "detail": dropped.detail,
                "limit": dropped.limit,
            }
            for dropped in result.dropped_packets
        ],
        "bus_fault_seed": result.bus_fault_seed,
        "bus_faults": [
            {
                "time": fault.time,
                "rule": fault.rule,
                "type": fault.type,
                "direction": fault.direction,
                "match": fault.match,
                "can_id": fault.can_id,
                "data": fault.data.hex(),
                "source": fault.source,
                "destination": fault.destination,
                "destination_port": fault.destination_port,
                "source_port": fault.source_port,
                "detail": fault.detail,
            }
            for fault in result.bus_faults
        ],
    }


def _assertion_payload(assertion: AssertionResult) -> dict[str, object]:
    return {
        "name": assertion.name,
        "signal": assertion.signal,
        "operator": assertion.operator.value,
        "expected": assertion.expected,
        "actual": assertion.actual,
        "passed": assertion.passed,
        "evaluated_at": assertion.evaluated_at,
        "detail": assertion.detail,
    }


def _error_payload(message: str, *, exit_code: int, kind: str) -> dict[str, object]:
    return {
        "passed": False,
        "exit_code": exit_code,
        "error": {
            "kind": kind,
            "message": message,
        },
    }


def _print_json(payload: dict[str, object]) -> None:
    print(json.dumps(payload, default=str, sort_keys=True))


def _print_error(message: str, *, json_output: bool, exit_code: int, kind: str) -> None:
    if json_output:
        _print_json(_error_payload(message, exit_code=exit_code, kind=kind))
    else:
        print(f"error: {message}", file=sys.stderr)


def _argv_requests_json(argv: Sequence[str] | None) -> bool:
    arguments = sys.argv[1:] if argv is None else argv
    return "--json" in arguments


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    json_output = _argv_requests_json(argv)
    args: argparse.Namespace | None = None
    started = time.perf_counter()
    try:
        args = parser.parse_args(argv)
        json_output = bool(getattr(args, "json", json_output))
        handler = cast("Callable[[argparse.Namespace], int]", args.handler)
        return handler(args)
    except KeyboardInterrupt:
        junit_xml = getattr(args, "junit_xml", None)
        if junit_xml is not None:
            try:
                _write_junit_error_xml(
                    junit_xml, "interrupted", kind="interrupted", started=started
                )
            except OSError as write_error:
                _warn_junit_write_failed(junit_xml, write_error)
        if json_output:
            _print_json(
                _error_payload(
                    "interrupted",
                    exit_code=_EXIT_INTERRUPTED,
                    kind="interrupted",
                )
            )
        else:
            print("interrupted", file=sys.stderr)
        return _EXIT_INTERRUPTED


if __name__ == "__main__":
    raise SystemExit(main())
