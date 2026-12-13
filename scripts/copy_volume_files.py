"""Copy a folder of files between Unity Catalog volumes, and prove each copy by its SHA-256 (v2 switch-over).

Used by docs/switchover_v2.md: archive the v1 raw files to v1_gold.raw (stage 1), then copy the v2 raw files
from v2_bronze.raw to bronze.raw (stage 2). Files stream through this machine. A file already at the target
with the same SHA-256 is skipped, so a rerun after a break only copies what is missing or different.

Usage:
    python scripts/copy_volume_files.py --source /Volumes/workspace/bronze/raw/urban \
        --target /Volumes/workspace/v1_gold/raw/urban [--dry-run]
"""

from __future__ import annotations

import argparse
import hashlib
import io
import os
import sys

VOLUME_PREFIX = "/Volumes/"


def check_volume_path(path: str) -> str:
    """Only /Volumes/<catalog>/<schema>/<volume>/... paths, without '..' or a trailing slash."""
    parts = path.rstrip("/").split("/")
    if not path.startswith(VOLUME_PREFIX) or len(parts) < 5 or ".." in parts or "" in parts[1:]:
        raise argparse.ArgumentTypeError(f"not a volume folder: {path!r}")
    return path.rstrip("/")


def relative_paths(client, root: str) -> dict[str, int]:
    """{path under root: size} for every file below root."""
    found = {}
    pending = [root]
    while pending:
        folder = pending.pop()
        for entry in client.files.list_directory_contents(folder):
            if entry.is_directory:
                pending.append(entry.path.rstrip("/"))
            else:
                found[entry.path[len(root) + 1 :]] = entry.file_size or 0
    return dict(sorted(found.items()))


def sha256_of(client, path: str) -> tuple[str, bytes]:
    data = client.files.download(path).contents.read()
    return hashlib.sha256(data).hexdigest(), data


def plan(source: dict[str, int], target: dict[str, int]) -> tuple[list[str], list[str]]:
    """(files to compare by checksum, files to copy outright). Pure: unit-tested."""
    both = [p for p in source if p in target and target[p] == source[p]]
    copy = [p for p in source if p not in both]
    return both, copy


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Copy volume files and verify each by SHA-256.")
    parser.add_argument("--source", type=check_volume_path, required=True)
    parser.add_argument("--target", type=check_volume_path, required=True)
    parser.add_argument("--profile", default=os.environ.get("DATABRICKS_CONFIG_PROFILE"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if args.target == args.source or args.target.startswith(args.source + "/"):
        print("FAILED: the target must not be the source or inside it", file=sys.stderr)
        return 1

    from databricks.sdk import WorkspaceClient

    client = WorkspaceClient(profile=args.profile) if args.profile else WorkspaceClient()
    source = relative_paths(client, args.source)
    try:
        target = relative_paths(client, args.target)
    except Exception:  # noqa: BLE001 - the target folder does not exist yet
        target = {}
    same_size, to_copy = plan(source, target)
    print(
        f"{len(source)} files ({sum(source.values()):,} bytes) in {args.source}; {len(target)} at the target"
    )
    copied = skipped = 0
    for path in same_size + to_copy:
        digest, data = sha256_of(client, f"{args.source}/{path}")
        if path in same_size and sha256_of(client, f"{args.target}/{path}")[0] == digest:
            skipped += 1
            continue
        if args.dry_run:
            print(f"  would copy {path} ({len(data):,} bytes)")
            continue
        client.files.upload(f"{args.target}/{path}", io.BytesIO(data), overwrite=True)
        check, _ = sha256_of(client, f"{args.target}/{path}")
        if check != digest:
            print(f"FAILED: {path} differs after copying", file=sys.stderr)
            return 1
        copied += 1
        print(f"  copied {path} ({len(data):,} bytes, sha256 {digest[:12]})")
    print(f"done: {copied} copied, {skipped} already identical" + (" (dry run)" if args.dry_run else ""))
    return 0


if __name__ == "__main__":
    exit_code = main()
    if exit_code:
        sys.exit(exit_code)
