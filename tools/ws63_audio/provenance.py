"""Repository provenance shared by audio build and host-test evidence writers."""
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def repository_state():
    def git(*args):
        return subprocess.check_output(['git', '-C', str(ROOT), *args])

    status = git('status', '--porcelain=v1').decode()
    return {
        'recorded_at_utc': datetime.now(timezone.utc).isoformat(),
        'base_commit': git('rev-parse', 'HEAD').decode().strip(),
        'worktree_status': status,
        'tracked_diff_sha256': hashlib.sha256(git('diff', 'HEAD', '--binary')).hexdigest(),
        'note': 'Base commit alone does not identify a dirty build. Use retained source files and their hashes.',
    }
