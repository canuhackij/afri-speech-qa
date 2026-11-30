#!/usr/bin/env python3
"""Validate JSONL speech transcription annotations using only Python's stdlib."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable

LANGUAGE_TAG = re.compile(r"^[a-z]{2,3}(?:-[A-Z0-9]{2,8})*$")


@dataclass(frozen=True)
class Issue:
    line: int
    code: str
    severity: str
    message: str
    segment: int | None = None


def _number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and (not isinstance(value, float) or math.isfinite(value))
    )


def validate_record(record: Any, line: int, overlap_tolerance: float = 0.08) -> list[Issue]:
    """Return actionable schema and timing issues for one JSONL record."""
    issues: list[Issue] = []
    if not isinstance(record, dict):
        return [Issue(line, "record.type", "error", "Each JSONL line must contain a JSON object.")]

    audio_id = record.get("audio_id")
    if not isinstance(audio_id, str) or not audio_id.strip():
        issues.append(Issue(line, "audio_id.required", "error", "audio_id must be a non-empty string."))

    language = record.get("language")
    if not isinstance(language, str) or not LANGUAGE_TAG.fullmatch(language):
        issues.append(Issue(line, "language.invalid", "error", "language must be a language tag such as en-NG, ha-NG, yo-NG, or ig-NG."))

    duration = record.get("duration_seconds")
    valid_duration = _number(duration) and duration > 0
    if not valid_duration:
        issues.append(Issue(line, "duration.invalid", "error", "duration_seconds must be a finite number greater than zero."))

    segments = record.get("segments")
    if not isinstance(segments, list):
        issues.append(Issue(line, "segments.type", "error", "segments must be an array."))
        return issues
    if not segments:
        issues.append(Issue(line, "segments.empty", "warning", "No segments were provided."))
        return issues

    previous_start: float | None = None
    previous_end: float | None = None
    for index, segment in enumerate(segments, start=1):
        if not isinstance(segment, dict):
            issues.append(Issue(line, "segment.type", "error", "Each segment must be an object.", index))
            continue
        start, end = segment.get("start"), segment.get("end")
        valid_start, valid_end = _number(start), _number(end)
        if not valid_start or not valid_end:
            issues.append(Issue(line, "segment.time_type", "error", "start and end must be finite numbers.", index))
            continue
        if start < 0:
            issues.append(Issue(line, "segment.start_negative", "error", "start cannot be negative.", index))
        if end <= start:
            issues.append(Issue(line, "segment.order", "error", "end must be greater than start.", index))
        if valid_duration and end > duration + overlap_tolerance:
            issues.append(Issue(line, "segment.after_audio", "error", "Segment ends after the audio duration.", index))
        if previous_start is not None and start < previous_start:
            issues.append(Issue(line, "segment.unsorted", "warning", "Segments are not ordered by start time.", index))
        if previous_end is not None and start < previous_end - overlap_tolerance:
            issues.append(Issue(line, "segment.overlap", "warning", "Segment overlaps the previous segment beyond the configured tolerance.", index))
        text = segment.get("text")
        if not isinstance(text, str) or not text.strip():
            issues.append(Issue(line, "segment.text_empty", "error", "text must be a non-empty string.", index))
        speaker = segment.get("speaker_id")
        if speaker is not None and (not isinstance(speaker, str) or not speaker.strip()):
            issues.append(Issue(line, "segment.speaker_invalid", "error", "speaker_id must be a non-empty string when provided.", index))
        previous_start = start
        previous_end = end if previous_end is None else max(previous_end, end)
    return issues


def audit_lines(lines: Iterable[str], overlap_tolerance: float = 0.08) -> dict[str, Any]:
    """Audit JSONL content and return stable, machine-readable results."""
    issues: list[Issue] = []
    seen_audio: dict[str, int] = {}
    records = 0
    for line_number, raw in enumerate(lines, start=1):
        if not raw.strip():
            continue
        records += 1
        try:
            record = json.loads(raw)
        except json.JSONDecodeError as exc:
            issues.append(Issue(line_number, "json.invalid", "error", f"Invalid JSON at column {exc.colno}: {exc.msg}."))
            continue
        record_issues = validate_record(record, line_number, overlap_tolerance)
        issues.extend(record_issues)
        if isinstance(record, dict):
            audio_id = record.get("audio_id")
            if isinstance(audio_id, str) and audio_id:
                if audio_id in seen_audio:
                    issues.append(Issue(line_number, "audio_id.duplicate", "warning", f"audio_id duplicates line {seen_audio[audio_id]}."))
                else:
                    seen_audio[audio_id] = line_number

    errors = sum(issue.severity == "error" for issue in issues)
    warnings = sum(issue.severity == "warning" for issue in issues)
    return {
        "schema_version": "1.0",
        "records_checked": records,
        "error_count": errors,
        "warning_count": warnings,
        "passed": errors == 0,
        "issues": [asdict(issue) for issue in issues],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit JSONL speech annotation files for schema and timestamp problems.")
    parser.add_argument("input", type=Path, help="Path to a UTF-8 JSONL annotation file, or - to read stdin")
    parser.add_argument("--overlap-tolerance", type=float, default=0.08, help="Allowed adjacent segment overlap in seconds (default: 0.08)")
    parser.add_argument("--json", action="store_true", help="Print a machine-readable JSON report")
    args = parser.parse_args(argv)
    if not _number(args.overlap_tolerance) or args.overlap_tolerance < 0:
        parser.error("--overlap-tolerance must be a finite non-negative number")
    try:
        if str(args.input) == "-":
            result = audit_lines(sys.stdin, args.overlap_tolerance)
        else:
            with args.input.open("r", encoding="utf-8") as source:
                result = audit_lines(source, args.overlap_tolerance)
    except OSError as exc:
        print(f"speech-qa: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        status = "PASS" if result["passed"] else "FAIL"
        print(f"{status}  {result['records_checked']} records · {result['error_count']} errors · {result['warning_count']} warnings")
        for issue in result["issues"]:
            segment = f" segment {issue['segment']}" if issue["segment"] is not None else ""
            print(f"{issue['severity'].upper():7} line {issue['line']}{segment} [{issue['code']}] {issue['message']}")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

