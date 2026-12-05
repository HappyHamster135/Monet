#!/usr/bin/env python3
"""Promote both qualified image digests, after installer and desktop VM checks.

Run `versions` before opening the complete release, then `rolling` afterwards.
Weekly rebuilds use only `rolling`, after the same installer/VM checks. Workflow
publication jobs share a concurrency group; candidate builds do not hold it.
Registry tags cannot be changed atomically across repositories. A rerun repairs
a partial copy using the same qualified digests and never overwrites a version.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("release_betas", ROOT / "tools/beta-release.py")
betas = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(betas)
REPOSITORIES = ("ghcr.io/jonathanwenell/monet", "ghcr.io/jonathanwenell/monet-amd")
DOWNLOADS = ("Setup.iso", "Installer.iso", "Make-USB-Stick.exe", "Linux.tar.gz", "Windows.zip")


def require_current_candidate(version):
    for tag in betas.published_releases():
        order = betas.release_order(tag[1:]) if tag.startswith("v") else None
        if order and order > betas.release_order(version):
            raise RuntimeError("A newer full release is already published; keeping its update channel")


def release_downloads(version, tag=None, *, prerelease=False, draft=False, run=subprocess.run):
    result = run(["gh", "release", "view", *([tag] if tag else []),
                  "--json", "tagName,isDraft,isPrerelease,assets"], capture_output=True, text=True, check=True)
    release = json.loads(result.stdout)
    if (release["tagName"] != (tag or "v" + version) or release["isDraft"] != draft
            or release["isPrerelease"] != prerelease):
        raise RuntimeError("The complete release is not in the expected publication state")
    assets = {asset["name"] for asset in release["assets"] if asset.get("size", 0) > 0}
    required = {f"Monet-{version}-{suffix}" for suffix in DOWNLOADS} | {"SHA256SUMS.txt"}
    if not required.issubset(assets):
        raise RuntimeError("The public release is missing downloads; keeping the update channel")


def current_release(version):
    """The latest public full release must be this version, including on retries."""
    release_downloads(version)


def publish_downloads(version, commit, folder, notes, *, beta=None, draft_only=False, run=subprocess.run):
    """Keep downloads in a draft until every upload has completed. Retry drafts only."""
    if (not betas.release_order(version) or not re.fullmatch(r"[0-9a-f]{40}", commit)
            or (beta is not None and (type(beta) is not int or not 1 <= beta <= 999999))):
        raise ValueError("Invalid release identity")
    folder = Path(folder)
    paths = [folder / f"Monet-{version}-{suffix}" for suffix in DOWNLOADS]
    for path in paths:
        if not path.is_file() or path.is_symlink() or path.stat().st_size == 0:
            raise RuntimeError(f"Missing or empty release download: {path.name}")
    checksums = folder / "SHA256SUMS.txt"
    if checksums.is_symlink():
        raise RuntimeError("The checksum destination must not be a symlink")
    lines = []
    for path in paths:
        with path.open('rb') as stream:
            lines.append(hashlib.file_digest(stream, 'sha256').hexdigest() + '  ' + path.name + '\n')
    checksums.write_text(''.join(lines))
    paths.append(checksums)
    tag = f"v{version}-beta.{beta}" if beta else "v" + version

    def gh(*args):
        return run(['gh', 'release', *map(str, args)], capture_output=True, text=True, check=True)

    releases = json.loads(gh('list', '--limit', '100', '--json', 'tagName,isDraft').stdout)
    existing = next((item for item in releases if item['tagName'] == tag), None)
    if existing:
        # targetCommitish is a release-view field, not a release-list field.
        existing = json.loads(gh('view', tag, '--json', 'tagName,isDraft,targetCommitish').stdout)
    if existing and existing['targetCommitish'] != commit:
        raise RuntimeError("An existing release points at different source; refusing to replace it")
    if existing and not existing['isDraft']:
        if draft_only:
            raise RuntimeError("This candidate is already public; it cannot be prepared as a draft")
        release_downloads(version, tag, prerelease=bool(beta), run=run)
        return
    if not existing:
        title = f"Monet {version} beta {beta}" if beta else f"Monet {version}"
        gh('create', tag, '--draft', '--target', commit, '--title', title, '--notes-file', notes,
           '--prerelease=' + str(bool(beta)).lower())
    # Replacing assets is only permitted while the release is still a draft of
    # this exact source. Public assets are never changed by an automatic retry.
    gh('upload', tag, *paths, '--clobber')
    release_downloads(version, tag, prerelease=bool(beta), draft=True, run=run)
    if draft_only:
        return
    gh('edit', tag, '--draft=false', '--prerelease=' + str(bool(beta)).lower(),
       '--latest=false' if beta else '--latest')
    release_downloads(version, tag, prerelease=bool(beta), run=run)


def promote(version, digests, mode, registry, release_check=current_release,
            candidate_check=require_current_candidate):
    if not betas.release_order(version) or mode not in ("versions", "rolling"):
        raise ValueError("Invalid release version or promotion mode")
    if len(digests) != 2 or any(not re.fullmatch(r"sha256:[a-f0-9]{64}", d) for d in digests):
        raise ValueError("Both qualified image digests are required")
    sources = list(zip(REPOSITORIES, digests))
    target_tag = version if mode == "versions" else "latest"

    def preflight():
        if mode == "rolling":
            release_check(version)
        else:
            candidate_check(version)
            for repository, digest in sources:
                if registry.digest(f"{repository}:{version}") not in (None, digest):
                    raise RuntimeError(f"Refusing to replace an existing version: {repository}:{version}")

    preflight()
    for repository, digest in sources:
        registry.verify(f"{repository}@{digest}")
    # Signature verification can take a while. Check the release/targets again
    # before the first write, even though our workflow writers are serialized.
    preflight()
    for repository, digest in sources:
        target = f"{repository}:{target_tag}"
        if registry.digest(target) != digest:
            registry.copy(f"{repository}@{digest}", target)
        if registry.digest(target) != digest:
            raise RuntimeError(f"Published manifest does not match: {target}")
        print(f"Verified {target}: {digest}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='mode', required=True)
    for mode in ('versions', 'rolling'):
        command = modes.add_parser(mode)
        command.add_argument('version')
        command.add_argument('nvidia_digest')
        command.add_argument('amd_digest')
    command = modes.add_parser('downloads')
    command.add_argument('version')
    command.add_argument('commit')
    command.add_argument('folder', type=Path)
    command.add_argument('notes', type=Path)
    command.add_argument('--beta', type=int)
    command.add_argument('--draft-only', action='store_true', help='Verify every download but leave the release unpublished')
    args = parser.parse_args()
    if args.mode == 'downloads':
        publish_downloads(args.version, args.commit, args.folder, args.notes, beta=args.beta, draft_only=args.draft_only)
        return
    with tempfile.TemporaryDirectory(prefix="monet-release-") as folder:
        promote(args.version, [args.nvidia_digest, args.amd_digest], args.mode, betas.Registry(folder))


if __name__ == "__main__":
    main()
