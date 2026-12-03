#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "huggingface_hub>=0.27.0",
# ]
# ///
"""Upload the staged audit dataset bundle in ``dist/huggingface/`` to Hugging Face Hub.

Reads credentials strictly from environment variables (in priority order):
  HF_TOKEN -> HUGGINGFACE_ACCESS_TOKEN -> HF_API_KEY

Examples:
  # Verify credentials, org write permissions, and exact staged file counts/sizes:
  uv run scripts/upload_to_huggingface.py --dry-run

  # Upload the full staged bundle (21 Parquet configs + 100 COA PDFs + 2 SQLite DBs + manifests):
  uv run scripts/upload_to_huggingface.py

  # Upload only the Parquet layer, manifests, and Dataset Card:
  uv run scripts/upload_to_huggingface.py --parquet-only
"""

from __future__ import annotations

import argparse
import fnmatch
import os
import sys
from collections import defaultdict
from pathlib import Path

from huggingface_hub import HfApi
from huggingface_hub.utils import HfHubHTTPError

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REPO_ID = "bettergovph/coa-audits"
DEFAULT_STAGING_DIR = ROOT / "dist" / "huggingface"


def resolve_token() -> str:
    """Resolve Hugging Face token from environment without exposing it."""
    for env_var in ("HF_TOKEN", "HUGGINGFACE_ACCESS_TOKEN", "HF_API_KEY"):
        val = os.environ.get(env_var, "").strip()
        if val:
            return val
    return ""


def fmt_size(num_bytes: int) -> str:
    """Format byte size cleanly."""
    if num_bytes >= 1024 * 1024 * 1024:
        return f"{num_bytes / (1024 ** 3):.2f} GB"
    if num_bytes >= 1024 * 1024:
        return f"{num_bytes / (1024 ** 2):.2f} MB"
    if num_bytes >= 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes} B"


def build_filters(parquet_only: bool, skip_pdfs: bool, skip_sqlite: bool) -> tuple[list[str] | None, list[str]]:
    """Build allow/ignore patterns matching selected upload subsets."""
    ignore_patterns = ["*.part", "**/.DS_Store", "**/__pycache__/**"]
    if parquet_only:
        allow_patterns = ["README.md", "manifest.json", "data/**", "manifests/**"]
        return allow_patterns, ignore_patterns

    if skip_pdfs:
        ignore_patterns.append("pdfs/**")
    if skip_sqlite:
        ignore_patterns.append("sqlite/**")
    return None, ignore_patterns


def matches_pattern(rel_posix: str, pattern: str) -> bool:
    """Match relative path against Hugging Face glob patterns."""
    if pattern.endswith("/**"):
        prefix = pattern[:-3]
        return rel_posix == prefix or rel_posix.startswith(prefix + "/")
    return fnmatch.fnmatch(rel_posix, pattern)


def collect_selected_files(
    staging_dir: Path,
    allow_patterns: list[str] | None,
    ignore_patterns: list[str],
) -> list[tuple[str, int]]:
    """Collect relative paths and byte sizes of staged files matching filters."""
    selected: list[tuple[str, int]] = []
    for path in sorted(staging_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(staging_dir).as_posix()
        if allow_patterns is not None and not any(matches_pattern(rel, pat) for pat in allow_patterns):
            continue
        if any(matches_pattern(rel, pat) for pat in ignore_patterns):
            continue
        selected.append((rel, path.stat().st_size))
    return selected


def has_namespace_write_access(who: dict, namespace: str) -> tuple[bool, str]:
    """Check whether authenticated account/token appears authorized for target namespace."""
    username = who.get("name") or ""
    orgs = {o.get("name"): o.get("roleInOrg") for o in who.get("orgs", [])}

    fine = (who.get("auth") or {}).get("accessToken", {}).get("fineGrained", {})
    scoped = fine.get("scoped") or []
    if scoped:
        for entry in scoped:
            ent_name = (entry.get("entity") or {}).get("name")
            perms = set(entry.get("permissions") or [])
            if ent_name == namespace:
                ok = "repo.write" in perms or "repo.contribute.write" in perms
                return ok, f"fine-grained scope on '{namespace}': {sorted(perms)}"
        return False, f"token has fine-grained scope, but not for namespace '{namespace}'"

    role = (who.get("auth") or {}).get("accessToken", {}).get("role")
    if namespace == username:
        return role == "write", f"personal namespace role='{role}'"
    if namespace in orgs:
        org_role = orgs[namespace]
        return org_role in ("admin", "write") and role == "write", f"org role='{org_role}', token role='{role}'"
    return False, f"authenticated user '{username}' is not a member of '{namespace}'"


def main() -> None:
    parser = argparse.ArgumentParser(description="Upload staged audit dataset bundle to Hugging Face Hub.")
    parser.add_argument("--repo-id", default=DEFAULT_REPO_ID, help=f"Target HF dataset repo ID (default: {DEFAULT_REPO_ID})")
    parser.add_argument("--staging-dir", type=Path, default=DEFAULT_STAGING_DIR, help=f"Staging directory (default: {DEFAULT_STAGING_DIR})")
    parser.add_argument("--private", action="store_true", help="Create the Hugging Face repository as private")
    parser.add_argument("--parquet-only", action="store_true", help="Upload only README.md, manifest.json, data/**, and manifests/**")
    parser.add_argument("--skip-pdfs", action="store_true", help="Exclude pdfs/** from upload")
    parser.add_argument("--skip-sqlite", action="store_true", help="Exclude sqlite/** from upload")
    parser.add_argument("--workers", type=int, default=8, help="Concurrent upload workers (default: 8)")
    parser.add_argument("--dry-run", action="store_true", help="Validate credentials and summarize staged files without uploading")
    args = parser.parse_args()

    staging_dir = args.staging_dir.resolve()
    readme_path = staging_dir / "README.md"
    manifest_path = staging_dir / "manifest.json"
    if not readme_path.exists() or not manifest_path.exists():
        print(
            f"ERROR: Missing staged artifacts in {staging_dir} (expected README.md and manifest.json). Run scripts/prepare_huggingface.py first.",
            file=sys.stderr,
        )
        sys.exit(1)

    token = resolve_token()
    if not token:
        print(
            "ERROR: No Hugging Face token found. Set HF_TOKEN, HUGGINGFACE_ACCESS_TOKEN, or HF_API_KEY.",
            file=sys.stderr,
        )
        sys.exit(1)

    allow_patterns, ignore_patterns = build_filters(args.parquet_only, args.skip_pdfs, args.skip_sqlite)
    selected = collect_selected_files(staging_dir, allow_patterns, ignore_patterns)
    if not selected:
        print("ERROR: Filter matched zero files to upload.", file=sys.stderr)
        sys.exit(1)

    by_dir: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    total_bytes = 0
    for rel, size in selected:
        top = rel.split("/", 1)[0] if "/" in rel else "(root)"
        by_dir[top][0] += 1
        by_dir[top][1] += size
        total_bytes += size

    api = HfApi(token=token)
    try:
        who = api.whoami()
    except HfHubHTTPError as exc:
        print(f"ERROR: Hugging Face authentication failed: {exc}", file=sys.stderr)
        sys.exit(1)

    namespace = args.repo_id.split("/", 1)[0]
    can_write, perm_detail = has_namespace_write_access(who, namespace)

    try:
        repo_exists = api.repo_exists(repo_id=args.repo_id, repo_type="dataset")
    except HfHubHTTPError:
        repo_exists = False

    print(f"Authenticated HF user : {who.get('name')} ({who.get('fullname')})")
    print(f"Target dataset repo   : {args.repo_id} ({'exists' if repo_exists else 'will be created'}, {'private' if args.private else 'public'})")
    print(f"Permission check      : {'OK' if can_write else 'INSUFFICIENT'} ({perm_detail})")
    print(f"Staging directory     : {staging_dir}")
    print("Staged payload summary:")
    for group in sorted(by_dir):
        cnt, b = by_dir[group]
        print(f"  - {group:10s}: {cnt:4d} file(s), {fmt_size(b)}")
    print(f"  - TOTAL     : {len(selected):4d} file(s), {fmt_size(total_bytes)}")

    if not can_write:
        print("ERROR: Token lacks write permissions for target namespace.", file=sys.stderr)
        sys.exit(1)

    if args.dry_run:
        print("\nDry run successful. No changes made on Hugging Face Hub.")
        return

    print(f"\nCreating/verifying dataset repo {args.repo_id} and uploading {len(selected)} files ({fmt_size(total_bytes)})...")
    api.create_repo(
        repo_id=args.repo_id,
        repo_type="dataset",
        private=args.private,
        exist_ok=True,
    )
    api.upload_folder(
        folder_path=staging_dir,
        repo_id=args.repo_id,
        repo_type="dataset",
        allow_patterns=allow_patterns,
        ignore_patterns=ignore_patterns,
        commit_message=f"Upload COA NGA & LGU audit dataset ({len(selected)} files, {fmt_size(total_bytes)})",
    )
    print(f"\nUpload complete: https://huggingface.co/datasets/{args.repo_id}")


if __name__ == "__main__":
    main()
