"""Unpack a trusted results tar into a new directory with recorded file mtimes."""
import argparse
from decimal import Decimal
import os
from pathlib import Path, PurePosixPath
import shutil
import tarfile

from .run_experiment import queue_times


def unpack(archive, destination, snapshot=False, *, copy_internal_links=False):
    regular = set()
    destination.mkdir(mode=0o700)
    with tarfile.open(archive, 'r:*') as source:
        for member in source:
            name = PurePosixPath(member.name)
            # Only materialize prior regular members. Never create links or follow chains.
            alias = member.islnk() and copy_internal_links
            if name.is_absolute() or '..' in name.parts or not (member.isdir() or member.isfile() or alias):
                raise ValueError(f'Unsafe or non-regular archive entry: {member.name}')
            path = destination / name
            if member.isdir():
                path.mkdir(parents=True, exist_ok=True)
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            stamp = Decimal(str(member.pax_headers.get('mtime', member.mtime)))
            ns = int(stamp * 1_000_000_000)
            if alias:
                target = PurePosixPath(member.linkname)
                if target not in regular or member.size:
                    raise ValueError(f'Unresolved internal file: {name}')
                data = (destination / target).open('rb')
            else:
                data = source.extractfile(member)
                regular.add(name)
            with data, path.open('xb') as output:
                shutil.copyfileobj(data, output)
            os.utime(path, ns=(ns, ns))
            if path.stat().st_mtime_ns != ns:
                raise ValueError(f'Filesystem did not preserve mtime for {name}')
    if snapshot:
        for meta in destination.rglob('run_meta.json'):
            if not (meta.parent / 'queue_times.tsv').exists():
                print(f'B5 snapshot using archived mtimes: {meta.parent}')
                for warning in queue_times(meta.parent):
                    print(f'WARNING: {meta.parent}: {warning}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('destination', type=Path)
    parser.add_argument('--snapshot-queue-times', action='store_true',
                        help='Only in the new copy, create missing TSVs from preserved queue mtimes')
    parser.add_argument('--copy-internal-links', action='store_true',
                        help='For vetted tar files, copy earlier regular members referenced by hard links')
    args = parser.parse_args()
    try:
        unpack(args.archive, args.destination, args.snapshot_queue_times, copy_internal_links=args.copy_internal_links)
    except (ValueError, OSError, tarfile.TarError, ArithmeticError) as exc:
        parser.exit(1, f'Extraction failed. Do not analyze a partial extraction: {exc}\n')
