"""Import external telemetry layouts into CubeSatTestbed packet TOML."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal, cast
from xml.etree import ElementTree

import yaml

DataType = Literal["uint", "int", "float"]
Endian = Literal["big", "little"]


@dataclass(frozen=True)
class LayoutField:
    """One field in an imported fixed telemetry layout."""

    name: str
    offset: int
    data_type: DataType
    length: int | None = None
    endian: Endian | None = None
    bit_offset: int | None = None
    bit_length: int | None = None
    count: int = 1
    units: str | None = None
    scale: float = 1.0
    offset_value: float = 0.0
    minimum: float | int | None = None
    maximum: float | int | None = None
    enum: tuple[tuple[int, str], ...] = ()

    @property
    def end_bit(self) -> int:
        if self.bit_length is not None:
            return self.offset * 8 + (self.bit_offset or 0) + self.bit_length * self.count
        assert self.length is not None
        return (self.offset + self.length * self.count) * 8


@dataclass(frozen=True)
class ImportedLayout:
    """A fixed layout imported from one external source."""

    fields: tuple[LayoutField, ...]


@dataclass(frozen=True)
class ImportIssue:
    """An unsupported or invalid source element."""

    field: str
    message: str


class LayoutImportError(ValueError):
    """Raised when a source cannot be imported without silently dropping information."""

    def __init__(self, issues: list[ImportIssue] | tuple[ImportIssue, ...]) -> None:
        self.issues = tuple(issues)
        detail = "\n".join(f"- {issue.field}: {issue.message}" for issue in self.issues)
        super().__init__(f"layout cannot be imported:\n{detail}")


def import_layout(path: Path, *, source_format: str, root: str | None = None) -> ImportedLayout:
    """Read ``path`` as one of the supported external layout formats."""

    if source_format == "csv":
        if root is not None:
            raise LayoutImportError([ImportIssue("--type/--container", "is not valid for CSV")])
        return import_icd_csv(path)
    if source_format == "ksy":
        if root is None:
            raise LayoutImportError([ImportIssue("--type", "is required for Kaitai layouts")])
        return import_kaitai(path, type_name=root)
    if source_format == "xtce":
        if root is None:
            raise LayoutImportError([ImportIssue("--container", "is required for XTCE layouts")])
        return import_xtce(path, container_name=root)
    raise LayoutImportError([ImportIssue("format", f"unsupported format {source_format!r}")])


def render_packet_toml(
    layout: ImportedLayout,
    *,
    node: str,
    packet: str,
    source_port: int,
    destination_port: int,
    destination_node: str | None = None,
) -> str:
    """Render an imported layout as an ordinary editable setup TOML section."""

    for kind, value in (("node", node), ("packet", packet)):
        if _identifier(value) != value:
            raise ValueError(
                f"{kind} name must start with a letter and contain only letters, digits, '_' or '-'"
            )
    if destination_node is not None and _identifier(destination_node) != destination_node:
        raise ValueError(
            "destination node must start with a letter and contain only letters, digits, '_' or '-'"
        )
    if not 0 <= source_port <= 63 or not 0 <= destination_port <= 63:
        raise ValueError("source and destination ports must be between 0 and 63")

    prefix = f"nodes.{_toml_key(node)}.packets.{_toml_key(packet)}"
    lines = [
        f"[{prefix}]",
        f"source_port = {source_port}",
        f"destination_port = {destination_port}",
    ]
    if destination_node is not None:
        lines.append(f"to = {_toml_string(destination_node)}")
    for field in layout.fields:
        lines.extend(("", f"[{prefix}.fields.{_toml_key(field.name)}]"))
        lines.append(f"offset = {field.offset}")
        if field.bit_length is not None:
            lines.append(f"bit_offset = {field.bit_offset or 0}")
            lines.append(f"bit_length = {field.bit_length}")
        else:
            assert field.length is not None
            lines.append(f"length = {field.length}")
            if field.endian is not None:
                lines.append(f'endian = "{field.endian}"')
        lines.append(f'type = "{field.data_type}"')
        if field.count != 1:
            lines.append(f"count = {field.count}")
        if field.units is not None:
            lines.append(f"units = {_toml_string(field.units)}")
        if field.scale != 1.0:
            lines.append(f"scale = {_number(field.scale)}")
        if field.offset_value != 0.0:
            lines.append(f"offset_value = {_number(field.offset_value)}")
        if field.minimum is not None:
            lines.append(f"min = {_number(field.minimum)}")
        if field.maximum is not None:
            lines.append(f"max = {_number(field.maximum)}")
        if field.enum:
            enum_text = ", ".join(
                f"{_toml_string(str(raw))} = {_toml_string(label)}" for raw, label in field.enum
            )
            lines.append(f"enum = {{ {enum_text} }}")
    return "\n".join(lines) + "\n"


# ICD CSV --------------------------------------------------------------------------------------

_ICD_COLUMNS = {
    "name",
    "byte_offset",
    "type",
    "byte_length",
    "endian",
    "bit_offset",
    "bit_length",
    "count",
    "units",
    "scale",
    "offset",
    "min",
    "max",
    "enum",
}


def import_icd_csv(path: Path) -> ImportedLayout:
    """Import the documented CubeSatTestbed ICD CSV column contract."""

    try:
        with path.open(newline="", encoding="utf-8-sig") as stream:
            reader = csv.DictReader(stream)
            if reader.fieldnames is None:
                raise LayoutImportError([ImportIssue("header", "CSV has no header row")])
            unknown = sorted(set(reader.fieldnames) - _ICD_COLUMNS)
            missing = sorted({"name", "byte_offset", "type"} - set(reader.fieldnames))
            issues = [ImportIssue("header", f"unknown column {name!r}") for name in unknown]
            issues.extend(
                ImportIssue("header", f"missing required column {name!r}") for name in missing
            )
            if issues:
                raise LayoutImportError(issues)
            rows = list(reader)
    except OSError as exc:
        raise LayoutImportError([ImportIssue(str(path), str(exc))]) from exc

    fields: list[LayoutField] = []
    issues = []
    for row_number, row in enumerate(rows, start=2):
        label = row.get("name", "") or f"row {row_number}"
        try:
            fields.append(_icd_field(row, row_number=row_number))
        except ValueError as exc:
            issues.append(ImportIssue(label, str(exc)))
    if not rows:
        issues.append(ImportIssue("CSV", "contains no fields"))
    if issues:
        raise LayoutImportError(issues)
    return _validated_layout(fields)


def _icd_field(row: dict[str, str | None], *, row_number: int) -> LayoutField:
    name = _required(row, "name", row_number)
    data_type = _data_type(_required(row, "type", row_number))
    count = _optional_int(row.get("count"), "count")
    if count is not None and count < 1:
        raise ValueError("count must be a positive integer")
    byte_length = _optional_int(row.get("byte_length"), "byte_length")
    bit_offset = _optional_int(row.get("bit_offset"), "bit_offset")
    bit_length = _optional_int(row.get("bit_length"), "bit_length")
    if (byte_length is None) == (bit_length is None):
        raise ValueError("give exactly one of byte_length or bit_length")
    if bit_length is not None and bit_offset is None:
        raise ValueError("bit_offset is required with bit_length")
    endian_text = (row.get("endian") or "big").strip().lower()
    endian = _endian(endian_text) if bit_length is None else None
    if bit_length is not None and (row.get("endian") or "").strip():
        raise ValueError("endian does not apply to a bit field")
    return LayoutField(
        name=name,
        offset=_int(_required(row, "byte_offset", row_number), "byte_offset"),
        data_type=data_type,
        length=byte_length,
        endian=endian,
        bit_offset=bit_offset,
        bit_length=bit_length,
        count=1 if count is None else count,
        units=_optional_text(row.get("units")),
        scale=_optional_float(row.get("scale"), "scale", 1.0),
        offset_value=_optional_float(row.get("offset"), "offset", 0.0),
        minimum=_optional_number(row.get("min"), "min"),
        maximum=_optional_number(row.get("max"), "max"),
        enum=_parse_enum(row.get("enum")),
    )


# Kaitai Struct --------------------------------------------------------------------------------

_KAITAI_PRIMITIVE = re.compile(r"(?P<kind>[usf])(?P<size>[1248])(?P<endian>le|be)?$")
_KAITAI_BITS = re.compile(r"b(?P<bits>[1-9]|[1-5][0-9]|6[0-4])$")


def import_kaitai(path: Path, *, type_name: str) -> ImportedLayout:
    """Import one fixed Kaitai ``type`` and recursively flatten nested fixed types."""

    try:
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise LayoutImportError([ImportIssue(str(path), str(exc))]) from exc
    if not isinstance(document, dict):
        raise LayoutImportError([ImportIssue("document", "expected a YAML mapping")])
    types = document.get("types")
    if not isinstance(types, dict):
        raise LayoutImportError([ImportIssue("types", "missing Kaitai types mapping")])
    meta = document.get("meta", {})
    default_endian = _kaitai_endian(meta.get("endian") if isinstance(meta, dict) else None)
    fields, end_bit, issues = _walk_kaitai_type(
        type_name,
        types=cast(dict[str, object], types),
        default_endian=default_endian,
        bit_endian=meta.get("bit-endian", "be") if isinstance(meta, dict) else "be",
        start_bit=0,
        prefix="",
        stack=(),
    )
    if end_bit == 0 and not fields and not issues:
        issues.append(ImportIssue(type_name, "type contains no fields"))
    if issues:
        raise LayoutImportError(issues)
    return _validated_layout(fields)


def _walk_kaitai_type(
    type_name: str,
    *,
    types: dict[str, object],
    default_endian: Endian | None,
    bit_endian: object,
    start_bit: int,
    prefix: str,
    stack: tuple[str, ...],
) -> tuple[list[LayoutField], int, list[ImportIssue]]:
    if type_name in stack:
        return [], start_bit, [ImportIssue(prefix or type_name, "recursive type is not fixed-size")]
    definition = types.get(type_name)
    if not isinstance(definition, dict):
        return [], start_bit, [ImportIssue(prefix or type_name, f"unknown type {type_name!r}")]
    issues: list[ImportIssue] = []
    instances = definition.get("instances")
    if isinstance(instances, dict):
        issues.extend(
            ImportIssue(
                f"{prefix}_{name}" if prefix else str(name),
                "computed instances do not describe fixed wire fields",
            )
            for name in instances
        )
    sequence = definition.get("seq")
    if not isinstance(sequence, list):
        return [], start_bit, [ImportIssue(prefix or type_name, "type has no fixed seq list")]

    cursor = start_bit
    fields: list[LayoutField] = []
    local_endian = _kaitai_endian(definition.get("endian"), fallback=default_endian)
    meta = definition.get("meta")
    if isinstance(meta, dict):
        bit_endian = meta.get("bit-endian", bit_endian)
    for index, raw in enumerate(sequence):
        if not isinstance(raw, dict):
            issues.append(ImportIssue(f"{prefix or type_name}[{index}]", "field is not a mapping"))
            continue
        field_id = raw.get("id")
        label = str(field_id) if isinstance(field_id, str) else f"field_{index}"
        path_name = f"{prefix}_{label}" if prefix else label
        if not isinstance(field_id, str):
            issues.append(ImportIssue(path_name, "id is required"))
            continue
        if any(key in raw for key in ("if", "size-eos", "process", "contents", "enum", "valid")):
            issues.append(
                ImportIssue(
                    path_name,
                    "conditional, open-ended, processed, enum or validated fields are unsupported",
                )
            )
            continue
        raw_type = raw.get("type")
        if not isinstance(raw_type, str):
            issues.append(ImportIssue(path_name, "switch-on and missing types are unsupported"))
            continue
        count, count_issue = _kaitai_count(raw)
        if count_issue is not None:
            issues.append(ImportIssue(path_name, count_issue))
            continue
        primitive = _KAITAI_PRIMITIVE.fullmatch(raw_type)
        bits = _KAITAI_BITS.fullmatch(raw_type)
        if primitive:
            if cursor % 8:
                issues.append(
                    ImportIssue(
                        path_name, "byte field starts before preceding bits reach a byte boundary"
                    )
                )
                continue
            size = int(primitive.group("size"))
            kind = primitive.group("kind")
            endian_suffix = primitive.group("endian")
            endian = _kaitai_endian(endian_suffix, fallback=local_endian)
            if size > 1 and endian is None:
                issues.append(
                    ImportIssue(
                        path_name,
                        "multi-byte field has no endian suffix or inherited endian",
                    )
                )
                continue
            fields.append(
                LayoutField(
                    name=path_name,
                    offset=cursor // 8,
                    data_type={"u": "uint", "s": "int", "f": "float"}[kind],  # type: ignore[arg-type]
                    length=size,
                    endian=endian or "big",
                    count=count,
                    units=_units(raw.get("doc")),
                )
            )
            cursor += size * count * 8
        elif bits:
            bit_length = int(bits.group("bits"))
            if bit_endian != "be":
                issues.append(
                    ImportIssue(path_name, f"unsupported bit-endian {bit_endian!r}; expected 'be'")
                )
                cursor += bit_length * count
                continue
            fields.append(
                LayoutField(
                    name=path_name,
                    offset=cursor // 8,
                    bit_offset=cursor % 8,
                    bit_length=bit_length,
                    data_type="uint",
                    count=count,
                    units=_units(raw.get("doc")),
                )
            )
            cursor += bit_length * count
        elif raw_type in types:
            declared_size = raw.get("size")
            for item_index in range(count):
                nested_start = cursor
                item_name = path_name if count == 1 else f"{path_name}_{item_index}"
                nested, nested_end, nested_issues = _walk_kaitai_type(
                    raw_type,
                    types=types,
                    default_endian=local_endian,
                    bit_endian=bit_endian,
                    start_bit=nested_start,
                    prefix=item_name,
                    stack=(*stack, type_name),
                )
                fields.extend(nested)
                issues.extend(nested_issues)
                cursor = nested_end
                if isinstance(declared_size, int):
                    if nested_end > nested_start + declared_size * 8:
                        issues.append(
                            ImportIssue(item_name, "nested type exceeds its declared size")
                        )
                    cursor = max(nested_end, nested_start + declared_size * 8)
        else:
            issues.append(ImportIssue(path_name, f"unsupported type {raw_type!r}"))
    return fields, cursor, issues


def _kaitai_count(field: dict[object, object]) -> tuple[int, str | None]:
    repeat = field.get("repeat")
    if repeat is None:
        return 1, None
    if repeat != "expr":
        return 1, f"repeat mode {repeat!r} is unsupported; use repeat: expr with a constant"
    value = field.get("repeat-expr")
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        return 1, "repeat-expr must be a positive integer constant"
    return value, None


# XTCE -----------------------------------------------------------------------------------------


def import_xtce(path: Path, *, container_name: str) -> ImportedLayout:
    """Import fixed parameter entries from one XTCE sequence container."""

    try:
        root = ElementTree.parse(path).getroot()
    except (OSError, ElementTree.ParseError) as exc:
        raise LayoutImportError([ImportIssue(str(path), str(exc))]) from exc

    elements = list(root.iter())
    parameter_types = {
        element.get("name", ""): element
        for element in elements
        if _local(element.tag).endswith("ParameterType") and element.get("name")
    }
    parameters = {
        element.get("name", ""): element.get("parameterTypeRef", "")
        for element in elements
        if _local(element.tag) == "Parameter" and element.get("name")
    }
    containers = [
        element
        for element in elements
        if _local(element.tag) == "SequenceContainer" and element.get("name") == container_name
    ]
    if not containers:
        raise LayoutImportError(
            [ImportIssue(container_name, "XTCE SequenceContainer was not found")]
        )
    if len(containers) > 1:
        raise LayoutImportError(
            [ImportIssue(container_name, "XTCE SequenceContainer name is ambiguous")]
        )
    container = containers[0]
    if any(
        _local(child.tag) in {"BaseContainer", "RestrictionCriteria"} for child in container.iter()
    ):
        raise LayoutImportError(
            [ImportIssue(container_name, "base containers and restrictions are unsupported")]
        )

    entry_list = next((child for child in container if _local(child.tag) == "EntryList"), None)
    if entry_list is None:
        raise LayoutImportError([ImportIssue(container_name, "container has no EntryList")])
    fields: list[LayoutField] = []
    issues: list[ImportIssue] = []
    cursor = 0
    for index, entry in enumerate(entry_list):
        kind = _local(entry.tag)
        label = entry.get("parameterRef", f"entry_{index}")
        if kind != "ParameterRefEntry":
            issues.append(ImportIssue(label, f"unsupported XTCE entry {kind}"))
            continue
        reference = entry.get("parameterRef")
        if not reference:
            issues.append(ImportIssue(label, "parameterRef is required"))
            continue
        parameter_name = reference.rsplit("/", 1)[-1]
        modifiers = [
            _local(child.tag)
            for child in entry
            if _local(child.tag) in {"RepeatEntry", "IncludeCondition"}
        ]
        if modifiers:
            issues.append(ImportIssue(parameter_name, f"unsupported XTCE {', '.join(modifiers)}"))
            continue
        type_ref = parameters.get(parameter_name)
        if not type_ref:
            issues.append(ImportIssue(parameter_name, "referenced Parameter was not found"))
            continue
        type_element = parameter_types.get(type_ref.rsplit("/", 1)[-1])
        if type_element is None:
            issues.append(ImportIssue(parameter_name, f"parameter type {type_ref!r} was not found"))
            continue
        location_element = next(
            (child for child in entry if _local(child.tag) == "LocationInContainerInBits"),
            None,
        )
        location = entry.get("locationInContainerInBits")
        if location_element is not None:
            reference_location = location_element.get("referenceLocation", "previousEntry")
            if reference_location == "containerStart":
                cursor = 0
            elif reference_location != "previousEntry":
                issues.append(
                    ImportIssue(
                        parameter_name,
                        f"unsupported location reference {reference_location!r}",
                    )
                )
                continue
            fixed_value = next(
                (element for element in location_element if _local(element.tag) == "FixedValue"),
                None,
            )
            location = (
                (fixed_value.text or "").strip()
                if fixed_value is not None
                else (location_element.text or "").strip()
            )
        if location is not None:
            try:
                cursor += int(location)
            except ValueError:
                issues.append(
                    ImportIssue(parameter_name, "locationInContainerInBits must be an integer")
                )
                continue
        try:
            field = _xtce_field(
                parameter_name,
                type_element,
                parameter_types=parameter_types,
                start_bit=cursor,
            )
        except ValueError as exc:
            issues.append(ImportIssue(parameter_name, str(exc)))
            continue
        fields.append(field)
        cursor = field.end_bit
    if issues:
        raise LayoutImportError(issues)
    return _validated_layout(fields)


def _xtce_field(
    name: str,
    parameter_type: ElementTree.Element,
    *,
    parameter_types: dict[str, ElementTree.Element],
    start_bit: int,
) -> LayoutField:
    type_kind = _local(parameter_type.tag)
    if type_kind == "ArrayParameterType":
        base_ref = parameter_type.get("arrayTypeRef")
        if not base_ref:
            raise ValueError("ArrayParameterType requires arrayTypeRef")
        base_type = parameter_types.get(base_ref.rsplit("/", 1)[-1])
        if base_type is None:
            raise ValueError(f"array element type {base_ref!r} was not found")
        count = _xtce_array_count(parameter_type)
        base = _xtce_field(
            name,
            base_type,
            parameter_types=parameter_types,
            start_bit=start_bit,
        )
        return replace(base, count=count)

    encoding = next(
        (
            element
            for element in parameter_type.iter()
            if _local(element.tag).endswith("DataEncoding")
        ),
        None,
    )
    if encoding is None:
        raise ValueError("parameter type has no fixed DataEncoding")
    try:
        bits = int(encoding.get("sizeInBits", parameter_type.get("sizeInBits", "")))
    except ValueError as exc:
        raise ValueError("sizeInBits must be an integer") from exc
    if bits < 1 or bits > 64:
        raise ValueError("sizeInBits must be between 1 and 64")
    encoding_kind = _local(encoding.tag)
    default_encoding = "IEEE754_1985" if encoding_kind == "FloatDataEncoding" else "unsigned"
    encoding_name = encoding.get("encoding", default_encoding).lower()
    if encoding_kind == "FloatDataEncoding":
        if encoding_name not in {"ieee754_1985", "ieee-754"}:
            raise ValueError(f"unsupported float encoding {encoding_name!r}")
        if bits not in (32, 64) or start_bit % 8:
            raise ValueError("float fields must be byte-aligned IEEE-754 values of 32 or 64 bits")
        data_type: DataType = "float"
    elif encoding_kind == "IntegerDataEncoding" and type_kind in {
        "FloatParameterType",
        "IntegerParameterType",
        "EnumeratedParameterType",
    }:
        if encoding_name not in {"unsigned", "twoscomplement", "twos_complement"}:
            raise ValueError(f"unsupported integer encoding {encoding_name!r}")
        data_type = "int" if encoding_name in {"twoscomplement", "twos_complement"} else "uint"
    else:
        raise ValueError(f"unsupported parameter/data encoding {type_kind}/{encoding_kind}")
    byte_order = encoding.get("byteOrder", "mostSignificantByteFirst")
    if byte_order not in {"mostSignificantByteFirst", "leastSignificantByteFirst"}:
        raise ValueError(f"unsupported byteOrder {byte_order!r}")
    endian: Endian = "little" if byte_order == "leastSignificantByteFirst" else "big"
    if (
        bits % 8
        and encoding.get("bitOrder", "mostSignificantBitFirst") != "mostSignificantBitFirst"
    ):
        raise ValueError("only mostSignificantBitFirst bit fields are supported")
    units = _xtce_units(parameter_type)
    scale, offset_value = _xtce_calibration(parameter_type)
    minimum, maximum = _xtce_range(parameter_type)
    enum = _xtce_enum(parameter_type)
    if bits % 8 or start_bit % 8:
        if data_type == "float":
            raise ValueError("float bit fields are unsupported")
        return LayoutField(
            name=name,
            offset=start_bit // 8,
            bit_offset=start_bit % 8,
            bit_length=bits,
            data_type=data_type,
            units=units,
            scale=scale,
            offset_value=offset_value,
            minimum=minimum,
            maximum=maximum,
            enum=enum,
        )
    return LayoutField(
        name=name,
        offset=start_bit // 8,
        length=bits // 8,
        data_type=data_type,
        endian=endian,
        units=units,
        scale=scale,
        offset_value=offset_value,
        minimum=minimum,
        maximum=maximum,
        enum=enum,
    )


def _xtce_array_count(parameter_type: ElementTree.Element) -> int:
    dimensions = [
        element for element in parameter_type.iter() if _local(element.tag) == "Dimension"
    ]
    if len(dimensions) != 1:
        raise ValueError("only one-dimensional fixed XTCE arrays are supported")
    dimension = dimensions[0]
    bounds: dict[str, int] = {}
    for bound_name in ("StartingIndex", "EndingIndex"):
        bound = next(
            (element for element in dimension if _local(element.tag) == bound_name),
            None,
        )
        if bound is None:
            raise ValueError(f"array dimension requires {bound_name}")
        value_element = next(
            (element for element in bound.iter() if _local(element.tag) == "FixedValue"),
            None,
        )
        text = value_element.text if value_element is not None else bound.text
        try:
            bounds[bound_name] = int((text or "").strip())
        except ValueError as exc:
            raise ValueError(f"{bound_name} must be a fixed integer") from exc
    count = bounds["EndingIndex"] - bounds["StartingIndex"] + 1
    if count < 1:
        raise ValueError("array EndingIndex must not precede StartingIndex")
    return count


def _xtce_units(parameter_type: ElementTree.Element) -> str | None:
    for element in parameter_type.iter():
        if _local(element.tag) == "Unit" and element.text and element.text.strip():
            return element.text.strip()
    return None


def _xtce_calibration(parameter_type: ElementTree.Element) -> tuple[float, float]:
    unsupported = [
        _local(element.tag)
        for element in parameter_type.iter()
        if _local(element.tag).endswith("Calibrator")
        and _local(element.tag) not in {"DefaultCalibrator", "PolynomialCalibrator"}
    ]
    if unsupported:
        raise ValueError(f"unsupported XTCE calibrator {unsupported[0]}")
    terms: dict[int, float] = {}
    for element in parameter_type.iter():
        if _local(element.tag) != "Term":
            continue
        try:
            exponent = int(element.get("exponent", ""))
            coefficient = float(element.get("coefficient", ""))
        except ValueError as exc:
            raise ValueError(
                "polynomial calibration terms must have numeric exponent/coefficient"
            ) from exc
        terms[exponent] = coefficient
    if not terms:
        return 1.0, 0.0
    if set(terms) - {0, 1}:
        raise ValueError("only linear XTCE polynomial calibration (exponents 0 and 1) is supported")
    return terms.get(1, 0.0), terms.get(0, 0.0)


def _xtce_range(
    parameter_type: ElementTree.Element,
) -> tuple[float | int | None, float | int | None]:
    valid_range = next(
        (element for element in parameter_type if _local(element.tag) == "ValidRange"),
        None,
    )
    if valid_range is None:
        return None, None
    return (
        _xml_number(valid_range.get("minInclusive"), "ValidRange minInclusive"),
        _xml_number(valid_range.get("maxInclusive"), "ValidRange maxInclusive"),
    )


def _xtce_enum(parameter_type: ElementTree.Element) -> tuple[tuple[int, str], ...]:
    values: list[tuple[int, str]] = []
    for element in parameter_type.iter():
        if _local(element.tag) != "Enumeration":
            continue
        try:
            raw = int(element.get("value", ""))
        except ValueError as exc:
            raise ValueError("enumeration values must be integers") from exc
        label = element.get("label")
        if not label:
            raise ValueError("enumeration label is required")
        values.append((raw, label))
    return tuple(values)


# Shared validation/helpers --------------------------------------------------------------------


def _validated_layout(fields: list[LayoutField]) -> ImportedLayout:
    issues: list[ImportIssue] = []
    names: set[str] = set()
    occupied: list[tuple[int, int, str]] = []
    normalized: list[LayoutField] = []
    for field in fields:
        name = _identifier(field.name)
        field = replace(field, name=name)
        if name in names:
            issues.append(ImportIssue(name, "duplicate field name after flattening"))
        names.add(name)
        if field.offset < 0 or field.count < 1:
            issues.append(ImportIssue(name, "offset must be non-negative and count positive"))
        if field.bit_length is not None:
            if field.bit_offset is None or not 0 <= field.bit_offset <= 7:
                issues.append(ImportIssue(name, "bit_offset must be between 0 and 7"))
            if not 1 <= field.bit_length <= 64:
                issues.append(ImportIssue(name, "bit_length must be between 1 and 64"))
            start = field.offset * 8 + (field.bit_offset or 0)
        else:
            if field.length not in {1, 2, 4, 8}:
                issues.append(ImportIssue(name, "byte_length must be 1, 2, 4 or 8"))
            if field.data_type == "float" and field.length not in {4, 8}:
                issues.append(ImportIssue(name, "float byte_length must be 4 or 8"))
            start = field.offset * 8
        end = field.end_bit
        for other_start, other_end, other_name in occupied:
            if start < other_end and other_start < end:
                issues.append(ImportIssue(name, f"overlaps field {other_name!r}"))
        occupied.append((start, end, name))
        normalized.append(field)
    if not normalized:
        issues.append(ImportIssue("layout", "contains no fields"))
    if issues:
        raise LayoutImportError(issues)
    return ImportedLayout(tuple(normalized))


def _identifier(value: str) -> str:
    normalized = re.sub(r"[^A-Za-z0-9_-]+", "_", value).strip("_")
    if not normalized or not normalized[0].isalpha():
        normalized = f"field_{normalized}" if normalized else "field"
    return normalized


def _required(row: dict[str, str | None], name: str, row_number: int) -> str:
    value = (row.get(name) or "").strip()
    if not value:
        raise ValueError(f"row {row_number}: {name} is required")
    return value


def _data_type(value: str) -> DataType:
    if value not in {"uint", "int", "float"}:
        raise ValueError("type must be uint, int or float")
    return cast(DataType, value)


def _endian(value: str) -> Endian:
    aliases = {"big": "big", "be": "big", "little": "little", "le": "little"}
    try:
        return cast(Endian, aliases[value])
    except KeyError:
        raise ValueError("endian must be big/be or little/le") from None


def _kaitai_endian(
    value: object,
    *,
    fallback: Endian | None = None,
) -> Endian | None:
    if value is None:
        return fallback
    if not isinstance(value, str):
        raise TypeError("Kaitai endian must be le/little or be/big")
    return _endian(value)


def _int(value: str, name: str) -> int:
    try:
        return int(value, 0)
    except ValueError:
        raise ValueError(f"{name} must be an integer") from None


def _optional_int(value: str | None, name: str) -> int | None:
    text = (value or "").strip()
    return _int(text, name) if text else None


def _optional_float(value: str | None, name: str, default: float) -> float:
    text = (value or "").strip()
    if not text:
        return default
    try:
        return float(text)
    except ValueError:
        raise ValueError(f"{name} must be numeric") from None


def _optional_number(value: str | None, name: str) -> float | int | None:
    text = (value or "").strip()
    if not text:
        return None
    try:
        number = float(text)
    except ValueError:
        raise ValueError(f"{name} must be numeric") from None
    return int(number) if number.is_integer() else number


def _optional_text(value: str | None) -> str | None:
    text = (value or "").strip()
    return text or None


def _parse_enum(value: str | None) -> tuple[tuple[int, str], ...]:
    text = (value or "").strip()
    if not text:
        return ()
    result: list[tuple[int, str]] = []
    for item in text.split("|"):
        raw, separator, label = item.partition(":")
        if not separator or not label.strip():
            raise ValueError("enum must use raw:label|raw:label syntax")
        result.append((_int(raw.strip(), "enum raw value"), label.strip()))
    return tuple(result)


def _units(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r"\s*\[([^]]+)]\s*", value)
    return match.group(1) if match else None


def _xml_number(value: str | None, name: str) -> float | int | None:
    if value is None:
        return None
    try:
        number = float(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be numeric") from exc
    return int(number) if number.is_integer() else number


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _toml_key(value: str) -> str:
    return value if re.fullmatch(r"[A-Za-z0-9_-]+", value) else _toml_string(value)


def _toml_string(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def _number(value: float) -> str:
    return str(value).lower()
