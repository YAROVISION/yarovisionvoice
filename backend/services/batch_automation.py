"""Batch Automation service: naming templates, presets, and JSON/CSV/HTML run reports."""
from __future__ import annotations

import csv
from datetime import datetime, timezone
import html
import io
import json
import os
from pathlib import Path
import re
import threading
import time
from typing import Any
import uuid

from core.config import DATA_DIR, OUTPUTS_DIR
from core.path_security import UnsafePath, resolve_within, safe_filename
from schemas.batch_automation import (
    BatchPreset,
    BatchPresetCreate,
    BatchReportFormat,
    BatchRunReport,
    BatchRunReportItem,
    BatchRunReportListItem,
    BatchRunReportRequest,
    BatchRunReportSummary,
    DEFAULT_NAMING_TEMPLATE,
)
from services.project_preflight import _load_server_batch_jobs

_TOKEN_RE = re.compile(r"\{([a-zA-Z0-9_]+)\}")
_PRESETS_LOCK = threading.RLock()
_REPORTS_LOCK = threading.RLock()


class BatchAutomationError(Exception):
    """Base error for batch automation."""


class BatchAutomationNotFoundError(BatchAutomationError):
    """Raised when a requested preset or report does not exist."""


def _presets_path() -> Path:
    root = Path(DATA_DIR).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root / "batch_presets.json"


def _reports_root() -> Path:
    root = (Path(OUTPUTS_DIR) / "batch_reports").resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _sanitize_token_value(raw: str | None, fallback: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", (raw or "").strip()).strip("._-")
    return cleaned[:48] or fallback


def resolve_output_filename(
    template: str | None,
    *,
    project: str | None = None,
    speaker: str | None = None,
    lang: str | None = None,
    index: int = 1,
    stem: str | None = None,
    ext: str = ".mp4",
    used: set[str] | None = None,
) -> str:
    """Expand a naming template safely and deduplicate against ``used``."""
    tpl = (template or "").strip() or DEFAULT_NAMING_TEMPLATE
    date_str = datetime.now(timezone.utc).strftime("%Y%m%d")
    tokens = {
        "project": _sanitize_token_value(project, "batch"),
        "speaker": _sanitize_token_value(speaker, "default"),
        "lang": _sanitize_token_value(lang, "auto"),
        "index": str(max(1, index)).zfill(3),
        "stem": _sanitize_token_value(stem, "item"),
        "date": date_str,
    }

    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        return tokens.get(key, "")

    rendered = _TOKEN_RE.sub(_replace, tpl)
    rendered = re.sub(r"[\\/]+", "_", rendered)
    rendered = re.sub(r"_+", "_", rendered).strip("._- ")
    if not rendered:
        rendered = f"{tokens['project']}_{tokens['index']}"

    normalized_ext = ext if ext.startswith(".") else f".{ext}"
    if not rendered.lower().endswith(normalized_ext.lower()):
        rendered = f"{rendered}{normalized_ext}"

    safe = safe_filename(rendered) or f"output{normalized_ext}"
    if used is None:
        return safe

    base_stem = Path(safe).stem or "output"
    suffix = Path(safe).suffix or normalized_ext
    candidate = safe
    counter = 2
    while candidate in used:
        candidate = safe_filename(f"{base_stem}_{counter}{suffix}") or f"{base_stem}_{counter}{suffix}"
        counter += 1
    used.add(candidate)
    return candidate


def _read_presets_unlocked() -> list[dict[str, Any]]:
    path = _presets_path()
    if not path.is_file() or path.is_symlink():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def _write_presets_unlocked(rows: list[dict[str, Any]]) -> None:
    path = _presets_path()
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    tmp.replace(path)


def list_presets() -> list[BatchPreset]:
    """List saved batch presets sorted newest-updated first."""
    with _PRESETS_LOCK:
        rows = _read_presets_unlocked()
        presets: list[BatchPreset] = []
        for row in rows:
            try:
                presets.append(BatchPreset.model_validate(row))
            except Exception:
                continue
        presets.sort(key=lambda item: item.updated_at, reverse=True)
        return presets


def get_preset(preset_id: str) -> BatchPreset | None:
    """Return a single batch preset by ID, or None."""
    with _PRESETS_LOCK:
        for preset in list_presets():
            if preset.id == preset_id:
                return preset
        return None


def save_preset(payload: BatchPresetCreate) -> BatchPreset:
    """Create or update a batch preset."""
    now = time.time()
    name = payload.name.strip()
    if not name:
        raise BatchAutomationError("Preset name is required")
    with _PRESETS_LOCK:
        rows = _read_presets_unlocked()
        target_id = (payload.id or "").strip() or str(uuid.uuid4())[:12]
        created_at = now
        updated_rows: list[dict[str, Any]] = []
        for row in rows:
            if row.get("id") == target_id:
                created_at = float(row.get("created_at") or now)
            else:
                updated_rows.append(row)

        preset = BatchPreset(
            id=target_id,
            name=name,
            description=payload.description.strip() if payload.description else None,
            project_name=payload.project_name.strip() if payload.project_name else None,
            target_langs=[lang.strip() for lang in payload.target_langs if lang.strip()] or ["es"],
            voice_id=payload.voice_id.strip() if payload.voice_id else None,
            naming_template=(payload.naming_template or "").strip() or DEFAULT_NAMING_TEMPLATE,
            separate_background=payload.separate_background,
            watch_rule=payload.watch_rule,
            created_at=created_at,
            updated_at=now,
        )
        updated_rows.append(preset.model_dump())
        _write_presets_unlocked(updated_rows)
        return preset


def delete_preset(preset_id: str) -> bool:
    """Delete a preset by ID; returns True if removed."""
    with _PRESETS_LOCK:
        rows = _read_presets_unlocked()
        filtered = [row for row in rows if row.get("id") != preset_id]
        if len(filtered) == len(rows):
            return False
        _write_presets_unlocked(filtered)
        return True


def _csv_safe_cell(value: object) -> str:
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def render_report_csv(report: BatchRunReport) -> str:
    """Render a BatchRunReport as RFC 4180 CSV with formula-injection protection."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "job_id",
            "input_name",
            "output_name",
            "status",
            "target_langs",
            "voice_id",
            "duration_s",
            "error_summary",
        ]
    )
    for item in report.items:
        writer.writerow(
            [
                _csv_safe_cell(item.job_id),
                _csv_safe_cell(item.input_name),
                _csv_safe_cell(item.output_name),
                _csv_safe_cell(item.status),
                _csv_safe_cell(",".join(item.target_langs)),
                _csv_safe_cell(item.voice_id or ""),
                _csv_safe_cell("" if item.duration_s is None else f"{item.duration_s:.2f}"),
                _csv_safe_cell(item.error_summary or ""),
            ]
        )
    return buf.getvalue()


def render_report_html(report: BatchRunReport) -> str:
    """Render a standalone escaped HTML summary report."""
    created_str = datetime.fromtimestamp(report.created_at, tz=timezone.utc).strftime(
        "%Y-%m-%d %H:%M:%S UTC"
    )
    rows_html: list[str] = []
    for item in report.items:
        rows_html.append(
            "<tr>"
            f"<td><code>{html.escape(item.job_id)}</code></td>"
            f"<td>{html.escape(item.input_name)}</td>"
            f"<td><code>{html.escape(item.output_name)}</code></td>"
            f"<td>{html.escape(item.status)}</td>"
            f"<td>{html.escape(', '.join(item.target_langs))}</td>"
            f"<td>{html.escape(item.voice_id or '-')}</td>"
            f"<td>{'' if item.duration_s is None else f'{item.duration_s:.2f}s'}</td>"
            f"<td>{html.escape(item.error_summary or '')}</td>"
            "</tr>"
        )
    body_rows = "\n".join(rows_html)
    return (
        "<!doctype html>\n"
        "<html lang=\"en\">\n"
        "<head>\n"
        "<meta charset=\"utf-8\" />\n"
        f"<title>Batch Report - {html.escape(report.project_name)}</title>\n"
        "<style>"
        "body{font-family:system-ui,sans-serif;margin:2rem;color:#111;background:#fafafa;}"
        "table{border-collapse:collapse;width:100%;margin-top:1rem;background:#fff;}"
        "th,td{border:1px solid #ddd;padding:8px 10px;text-align:left;font-size:14px;}"
        "th{background:#f3f4f6;}"
        "</style>\n"
        "</head>\n"
        "<body>\n"
        f"<h1>Batch Run Report: {html.escape(report.project_name)}</h1>\n"
        f"<p><strong>Created:</strong> {html.escape(created_str)} | "
        f"<strong>Template:</strong> <code>{html.escape(report.naming_template)}</code> | "
        f"<strong>Total:</strong> {report.summary.total} "
        f"(Done: {report.summary.done}, Failed: {report.summary.failed})</p>\n"
        "<table>\n"
        "<thead><tr><th>Job ID</th><th>Input</th><th>Output</th><th>Status</th>"
        "<th>Languages</th><th>Voice</th><th>Duration</th><th>Error</th></tr></thead>\n"
        f"<tbody>\n{body_rows}\n</tbody>\n"
        "</table>\n"
        "</body>\n"
        "</html>\n"
    )


def build_batch_report(request: BatchRunReportRequest) -> BatchRunReport:
    """Aggregate batch jobs and write JSON, CSV, and HTML reports."""
    preset = get_preset(request.preset_id) if request.preset_id else None
    naming_template = (
        (request.naming_template or "").strip()
        or (preset.naming_template if preset else "")
        or DEFAULT_NAMING_TEMPLATE
    )
    project_name = (
        (request.project_name or "").strip()
        or (preset.project_name if preset and preset.project_name else "")
        or (preset.name if preset else "")
        or "batch"
    )

    jobs = _load_server_batch_jobs(request.job_ids)
    used_names: set[str] = set()
    items: list[BatchRunReportItem] = []

    done_count = failed_count = cancelled_count = running_count = pending_count = 0
    total_duration_s = 0.0

    for idx, job in enumerate(jobs, start=1):
        jid = str(job.get("id") or "")
        raw_filename = str(job.get("filename") or jid or "item")
        input_name = safe_filename(os.path.basename(raw_filename)) or "item"
        stem = Path(input_name).stem or "item"
        langs = [str(l) for l in (job.get("langs") or []) if isinstance(l, str) and l.strip()]
        voice_id = str(job.get("voice_id")) if job.get("voice_id") else None
        status = str(job.get("status") or "unknown")
        template = str(job.get("naming_template") or "").strip() or naming_template

        output_name = resolve_output_filename(
            template,
            project=project_name,
            speaker=voice_id or "default",
            lang=langs[0] if langs else "auto",
            index=idx,
            stem=stem,
            ext=".mp4",
            used=used_names,
        )

        started = job.get("started_at")
        finished = job.get("finished_at")
        duration_s: float | None = None
        if isinstance(started, (int, float)) and isinstance(finished, (int, float)) and finished >= started:
            duration_s = round(float(finished - started), 3)
            total_duration_s += duration_s

        if status == "done":
            done_count += 1
        elif status == "failed":
            failed_count += 1
        elif status == "cancelled":
            cancelled_count += 1
        elif status == "running":
            running_count += 1
        else:
            pending_count += 1

        raw_err = job.get("error")
        err_summary = str(raw_err)[:240] if raw_err else None

        items.append(
            BatchRunReportItem(
                job_id=jid,
                input_name=input_name,
                output_name=output_name,
                status=status,
                target_langs=langs,
                voice_id=voice_id,
                duration_s=duration_s,
                error_summary=err_summary,
            )
        )

    report_id = str(uuid.uuid4())
    created_at = time.time()
    download_urls = {
        "json": f"/batch/reports/{report_id}/download?format=json",
        "csv": f"/batch/reports/{report_id}/download?format=csv",
        "html": f"/batch/reports/{report_id}/download?format=html",
    }
    report = BatchRunReport(
        report_id=report_id,
        created_at=created_at,
        project_name=project_name,
        preset_name=preset.name if preset else None,
        naming_template=naming_template,
        summary=BatchRunReportSummary(
            total=len(items),
            done=done_count,
            failed=failed_count,
            cancelled=cancelled_count,
            running=running_count,
            pending=pending_count,
            total_duration_s=round(total_duration_s, 3),
        ),
        items=items,
        download_urls=download_urls,
    )

    with _REPORTS_LOCK:
        report_dir = _reports_root() / report_id
        report_dir.mkdir(parents=True, exist_ok=True)
        (report_dir / "report.json").write_text(report.model_dump_json(indent=2), encoding="utf-8")
        (report_dir / "report.csv").write_text(render_report_csv(report), encoding="utf-8")
        (report_dir / "report.html").write_text(render_report_html(report), encoding="utf-8")

    return report


def list_batch_reports() -> list[BatchRunReportListItem]:
    """List retained batch run reports sorted newest-first."""
    with _REPORTS_LOCK:
        items: list[BatchRunReportListItem] = []
        for entry in _reports_root().iterdir():
            if not entry.is_dir() or entry.is_symlink():
                continue
            json_path = entry / "report.json"
            if not json_path.is_file() or json_path.is_symlink():
                continue
            try:
                data = json.loads(json_path.read_text(encoding="utf-8"))
                summary = data.get("summary") or {}
                items.append(
                    BatchRunReportListItem(
                        report_id=str(data["report_id"]),
                        created_at=float(data["created_at"]),
                        project_name=str(data.get("project_name") or "batch"),
                        total=int(summary.get("total", 0)),
                        done=int(summary.get("done", 0)),
                        failed=int(summary.get("failed", 0)),
                        download_urls=dict(data.get("download_urls") or {}),
                    )
                )
            except (OSError, ValueError, KeyError, TypeError):
                continue
        items.sort(key=lambda r: r.created_at, reverse=True)
        return items


def resolve_report_file(report_id: str, fmt: BatchReportFormat) -> tuple[Path, str, str]:
    """Resolve the saved report file path, download filename, and media type."""
    try:
        if str(uuid.UUID(report_id)) != report_id:
            raise ValueError()
        report_dir = resolve_within(_reports_root(), report_id)
    except (ValueError, UnsafePath) as exc:
        raise BatchAutomationNotFoundError("Invalid batch report id") from exc

    ext_map = {
        "json": ("report.json", "application/json"),
        "csv": ("report.csv", "text/csv; charset=utf-8"),
        "html": ("report.html", "text/html; charset=utf-8"),
    }
    filename, media_type = ext_map[fmt]
    try:
        file_path = resolve_within(report_dir, filename)
    except UnsafePath as exc:
        raise BatchAutomationNotFoundError("Batch report not found") from exc

    if not file_path.is_file() or file_path.is_symlink():
        raise BatchAutomationNotFoundError("Batch report not found")
    return file_path, f"batch_report_{report_id[:8]}.{fmt}", media_type
