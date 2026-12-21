"""Read-only, bounded discovery of local queue history (no automatic execution)."""
from dataclasses import dataclass
from pathlib import Path
import json

MAX_REPORT_BYTES = 2 * 1024 * 1024
MAX_REPORTS = 250
MAX_JOBS = 1000
STATUSES = frozenset({'pending', 'running', 'completed', 'failed', 'cancelled'})

@dataclass(frozen=True)
class HistoryEntry:
    path: Path
    timestamp: float
    total: int
    completed: int
    failed: int
    cancelled: int
    unfinished: int
    status: str


def read_history_report(path):
    path = Path(path)
    if not path.is_file() or path.is_symlink() or path.stat().st_size > MAX_REPORT_BYTES:
        raise ValueError('Geçersiz veya çok büyük kuyruk raporu.')
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(data, dict) or data.get('schema_version') not in (1, 2):
        raise ValueError('Desteklenmeyen kuyruk raporu.')
    jobs = data.get('jobs')
    if not isinstance(jobs, list) or not 1 <= len(jobs) <= MAX_JOBS:
        raise ValueError('Geçersiz iş listesi.')
    counts = {s: 0 for s in STATUSES}
    for job in jobs:
        if not isinstance(job, dict) or job.get('status') not in STATUSES:
            raise ValueError('Geçersiz iş kaydı.')
        counts[job['status']] += 1
    unfinished = counts['pending'] + counts['running']
    if unfinished:
        status = 'unfinished'
    elif counts['failed']:
        status = 'failed'
    elif counts['cancelled']:
        status = 'cancelled'
    else:
        status = 'completed'
    return HistoryEntry(path, path.stat().st_mtime, len(jobs), counts['completed'],
                        counts['failed'], counts['cancelled'], unfinished, status)


def list_history(folder, status='all'):
    """Return newest readable queue reports from one explicit output directory.

    Invalid reports are ignored; never traverses subdirectories or symlinks.
    """
    if status not in {'all', 'completed', 'failed', 'cancelled', 'unfinished'}:
        raise ValueError('Geçersiz geçmiş filtresi.')
    folder = Path(folder)
    if not folder.is_dir():
        return []
    paths = sorted((p for p in folder.glob('kuyruk-*.json') if p.is_file() and not p.is_symlink()),
                   key=lambda p: p.stat().st_mtime, reverse=True)[:MAX_REPORTS]
    entries = []
    for path in paths:
        try:
            entry = read_history_report(path)
        except (OSError, ValueError, UnicodeError, json.JSONDecodeError):
            continue
        if status == 'all' or entry.status == status:
            entries.append(entry)
    return entries
