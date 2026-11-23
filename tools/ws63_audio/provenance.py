"""Repository provenance shared by audio build and host-test evidence writers."""
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def archive_members(path):
    """Ordered GNU ar member payload identities; ignore timestamps/index only.

    Preserve duplicate member names and ordering. Container SHA must still be
    recorded separately; matching payloads are not firmware/hardware proof.
    """
    data=Path(path).read_bytes()
    if data[:8]!=b'!<arch>\n':raise ValueError('GNU ar archive required')
    at=8;raw=[];longnames=b''
    while at<len(data):
        header=data[at:at+60]
        if len(header)!=60 or header[-2:]!=b'`\n':raise ValueError('truncated ar member header')
        size=int(header[48:58]);name=header[:16].decode('ascii').strip()
        if size<0 or at+60+size+(size%2)>len(data):raise ValueError('truncated ar payload')
        payload=data[at+60:at+60+size];raw.append((name,payload))
        if name=='//':longnames=payload
        at+=60+size+(size%2)
    result=[]
    for name,payload in raw:
        if name in ('/','//','/SYM64/'):continue
        if name.startswith('/'):
            if not name[1:].isdigit() or int(name[1:])>=len(longnames):raise ValueError('invalid ar long name')
            tail=longnames[int(name[1:]):]
            if b'/\n' not in tail:raise ValueError('unterminated ar long name')
            name=tail.split(b'/\n',1)[0].decode('ascii')
        else:name=name.rstrip('/')
        if not name or name.startswith('#1/'):raise ValueError('unsupported ar member name')
        result.append((name,len(payload),hashlib.sha256(payload).hexdigest()))
    return result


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
