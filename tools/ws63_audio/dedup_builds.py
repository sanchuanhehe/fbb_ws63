#!/usr/bin/env python3
"""Share identical completed build extents using Linux FIDEDUPERANGE.

No unlink, hardlink, replacement, truncation or data write. Default is read-only.
Only manifest-listed regular files in explicitly selected build-* outputs.
"""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import sys
from verify_evidence import ROOT,verify

# Installed linux/fs.h: _IOWR(0x94,54,struct file_dedupe_range),24-byte header.
HEADER=struct.Struct('=QQHHI')
INFO=struct.Struct('=qQQiI')
FIDEDUPERANGE=(3<<30)|(HEADER.size<<16)|(0x94<<8)|54
BLOCK=4096


def digest_fd(fd):
    sha=hashlib.sha256();offset=0
    while True:
        data=os.pread(fd,1024*1024,offset)
        if not data:return sha.hexdigest()
        sha.update(data);offset+=len(data)


def identity(st):
    return {key:getattr(st,'st_'+key) for key in ('dev','ino','size','mode','uid','gid','mtime_ns')}


def candidates(root,prefixes,minimum):
    base=root/'artifacts/ws63-audio';groups={};manifests={}
    for prefix in prefixes:
        if not re.fullmatch(r'build-[a-z0-9-]+-',prefix):raise ValueError('explicit concrete build-* prefix ending in - required')
        for manifest in sorted(base.glob(prefix+'*/manifest.json')):
            if manifest.parent.is_symlink() or not manifest.resolve().is_relative_to(base.resolve()):raise ValueError('nonlocal build directory')
            if str(manifest.relative_to(root)) in manifests:continue
            checked=verify(manifest,'build',root)
            if not checked['pass']:raise ValueError('build manifest failed: '+str(manifest))
            manifests[str(manifest.relative_to(root))]=checked['input_sha256']
            data=json.loads(manifest.read_text())
            for name,value in data['files'].items():
                path=manifest.parent/name
                parents=[manifest.parent.joinpath(*Path(name).parts[:i+1]) for i in range(len(Path(name).parts))]
                if any(p.is_symlink() for p in parents) or not path.resolve().is_relative_to(manifest.parent.resolve()):raise ValueError('nonlocal build file')
                st=path.stat()
                if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid():raise ValueError('nonregular/unowned build file')
                if st.st_size<minimum:continue
                record=dict(path=str(path.relative_to(root)),manifest=str(manifest.relative_to(root)),sha256=value['sha256'],stat=identity(st))
                groups.setdefault((st.st_size,value['sha256']),{})[(st.st_dev,st.st_ino)]=record
    return manifests,[list(group.values()) for group in groups.values() if len(group)>1]


def share(root,source,target):
    """Kernel compares equal bytes atomically; mutable file changes fail closed."""
    src=os.open(root/source['path'],os.O_RDONLY|os.O_NOFOLLOW)
    try:
        dst=os.open(root/target['path'],os.O_RDWR|os.O_NOFOLLOW)
        try:
            for fd,record in ((src,source),(dst,target)):
                if identity(os.fstat(fd))!=record['stat'] or digest_fd(fd)!=record['sha256']:raise ValueError('file changed before dedupe')
            if source['stat']['dev']!=target['stat']['dev']:raise ValueError('different filesystems')
            length=source['stat']['size']//BLOCK*BLOCK;offset=0;chunks=[]
            while offset<length:
                count=min(16*1024*1024,length-offset)
                buffer=bytearray(HEADER.pack(offset,count,1,0,0)+INFO.pack(dst,offset,0,0,0))
                fcntl.ioctl(src,FIDEDUPERANGE,buffer,True)
                _,_,done,status,_=INFO.unpack_from(buffer,HEADER.size)
                chunks.append(dict(offset=offset,requested=count,shared=done,status=status))
                if status or not 0<done<=count:raise ValueError('kernel dedupe rejected/partial error: '+str(chunks[-1]))
                offset+=done
            os.fsync(dst)
            for fd,record in ((src,source),(dst,target)):
                if identity(os.fstat(fd))!=record['stat'] or digest_fd(fd)!=record['sha256']:raise ValueError('file changed after dedupe')
            return dict(source=source['path'],target=target['path'],kernel_shared_bytes=offset,chunks=chunks,bytes_and_identity_unchanged=True)
        finally:os.close(dst)
    finally:os.close(src)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('name');parser.add_argument('--prefix',action='append',required=True)
    parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    if Path(args.name).name!=args.name or args.name in ('.','..'):parser.error('new artifact directory name required')
    out=ROOT/'artifacts/ws63-audio'/args.name;out.mkdir(exist_ok=False)
    tool=Path(__file__).read_bytes();(out/'tool.py').write_bytes(tool)
    report=dict(scope=__doc__,command=[sys.executable,*sys.argv],tool_sha256=hashlib.sha256(tool).hexdigest(),
                prefixes=args.prefix,applied=args.apply,operations=[],finished=False,full_acceptance=False)
    save=lambda:(out/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    try:
        available=lambda:os.statvfs(ROOT).f_bavail*os.statvfs(ROOT).f_frsize
        report['available_before']=available();manifests,groups=candidates(ROOT,args.prefix,65536)
        report.update(manifests=manifests,groups=groups,duplicate_files=sum(len(g)-1 for g in groups),logical_duplicate_bytes=sum(g[0]['stat']['size']*(len(g)-1) for g in groups));save()
        if args.apply:
            with (out/'operations.jsonl').open('x') as journal:
                for group in groups:
                    for target in group[1:]:
                        for record in (group[0],target):
                            manifest=ROOT/record['manifest']
                            if hashlib.sha256(manifest.read_bytes()).hexdigest()!=manifests[record['manifest']]:raise ValueError('manifest changed')
                        operation=share(ROOT,group[0],target);report['operations'].append(operation)
                        journal.write(json.dumps(operation)+'\n');journal.flush()
            for manifest in manifests:
                if not verify(ROOT/manifest,'build')['pass']:raise ValueError('post-dedupe build verification failed')
        report.update(available_after=available(),finished=True,pass_=True);save()
        print(json.dumps({k:report[k] for k in ('applied','duplicate_files','logical_duplicate_bytes','available_before','available_after','finished','pass_')},indent=2));return 0
    except (OSError,ValueError) as error:
        report.update(error=str(error),finished=True,pass_=False);save();print(str(error));return 1


if __name__=='__main__':raise SystemExit(main())
