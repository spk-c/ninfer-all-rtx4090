"""Immutable, verified ccache artifact transfer between GitHub-hosted CUDA shards.

Each shard owns a disjoint set of Ninja object targets. The final job restores all
compiler-cache files, verifies the *whole* expected object set was covered, and
fails rather than silently performing an expensive cold CUDA rebuild.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import zipfile

SCHEMA = 1
FAMILY = "rtx4090-sm89-shard-cache"
TARGETS = ("ninfer", "ninfer-serve", "ninfer_bench", "ninfer-calibrate",
           "ninfer-perplexity", "ninfer-ngram-profile")


def hash_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def safe_name(name):
    part = PurePosixPath(name)
    if (not name or "\\" in name or ":" in name or part.is_absolute()
            or any(x in ("", ".", "..") for x in part.parts)
            or part.as_posix() != name):
        raise ValueError(f"Unsafe cache entry: {name!r}")
    return part


def build_objects(build, ci=False):
    # The standard Ninja compdb output lists every build edge; the selector
    # keeps only compiled .obj/.o records, including CTest's native targets.
    out = subprocess.check_output(
        ["ninja", "-C", str(build), "-t", "compdb"], text=True)
    spec = importlib.util.spec_from_file_location(
        "release_shard_selector", Path(__file__).with_name("build-object-shard.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if ci:
        from functools import partial
        return module.release_commands(build, ()), partial(
            module.select_objects, weights=module.platform_weights())
    return json.loads(out), module.select_objects


def pack(source, objects_json, output, sha, shard, count, ci=False):
    if count < 2 or not 0 <= shard < count or len(sha) != 40:
        raise ValueError("Invalid shard parameters")
    objects = json.loads(objects_json.read_text(encoding="utf-8"))
    if not isinstance(objects, list) or not objects or len(objects) != len(set(objects)):
        raise ValueError("Invalid compiled-object list")
    commands, selector = build_objects(objects_json.parent, True) if ci else build_objects(objects_json.parent)
    if objects != selector(commands, shard, count):
        raise ValueError("Shard objects do not match the configured build graph")
    if not source.is_dir():
        raise ValueError("ccache source directory missing")
    output.parent.mkdir(parents=True, exist_ok=True)
    files = []
    seen_bytes = 0
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as archive:
        for path in sorted(source.rglob("*")):
            if path.is_symlink():
                raise ValueError(f"Symlinks forbidden in compiler cache: {path}")
            if not path.is_file():
                continue
            relative = path.relative_to(source).as_posix()
            if (path.name in ("lock", "stats") or path.name.endswith((".lock", ".tmp"))
                    or any(part == "tmp" for part in path.relative_to(source).parts)):
                continue
            safe_name(relative)
            size = path.stat().st_size
            if size == 0:
                continue
            seen_bytes += size
            if seen_bytes > 2 * 1024 ** 3:
                raise ValueError("Shard cache exceeds 2 GiB: reduce CCACHE_MAXSIZE")
            files.append({"path": relative, "size": size, "sha256": hash_file(path)})
            archive.write(path, "cache/" + relative)
        if not files:
            raise ValueError("Refusing to export an empty compiler cache")
        manifest = {"schema": SCHEMA, "family": FAMILY + ("-ci" if ci else ""), "revision": sha,
                    "shard": shard, "count": count, "objects": objects, "files": files}
        archive.writestr("manifest.json", json.dumps(manifest, separators=(",", ":")))
    print(f"Shard {shard}/{count}: {len(objects)} objects, {len(files)} cache files,"
          f" {output.stat().st_size} archive bytes", flush=True)


def restore(input_root, destination, build, sha, count, ci=False):
    if count < 2 or len(sha) != 40:
        raise ValueError("Invalid restore parameters")
    commands, selector = build_objects(build, True) if ci else build_objects(build)
    expected = [selector(commands, i, count) for i in range(count)]
    all_objects = set()
    all_files = {}
    # If two independent workers produce different bytes for one cache key,
    # neither version is trusted. Both become normal cache misses at link time.
    conflicts = set()
    destination.mkdir(parents=True, exist_ok=True)
    for index in range(count):
        archive_file = input_root / f"rtx4090-objects-{index}" / "cache.zip"
        if not archive_file.is_file():
            raise ValueError(f"Missing shard artifact: {archive_file}")
        with zipfile.ZipFile(archive_file) as archive:
            metadata = json.loads(archive.read("manifest.json"))
            if any((metadata.get("schema") != SCHEMA,
                    metadata.get("family") != FAMILY + ("-ci" if ci else ""),
                    metadata.get("revision") != sha,
                    metadata.get("shard") != index,
                    metadata.get("count") != count)):
                raise ValueError(f"Wrong source/toolchain identity in shard {index}")
            if metadata.get("objects") != expected[index]:
                raise ValueError(f"Stale/different Ninja object graph in shard {index}")
            if all_objects.intersection(metadata["objects"]):
                raise ValueError("Object ownership overlaps between shards")
            all_objects.update(metadata["objects"])
            file_entries = metadata.get("files")
            if not isinstance(file_entries, list) or not file_entries:
                raise ValueError("Empty shard cache")
            permitted = {"manifest.json"}
            for item in file_entries:
                name = safe_name(item["path"]).as_posix()
                if len(item["sha256"]) != 64 or item["size"] < 1:
                    raise ValueError("Malformed cache manifest entry")
                member = "cache/" + name
                if member in permitted:
                    raise ValueError("Duplicate archive member")
                permitted.add(member)
                target = destination / Path(*PurePosixPath(name).parts)
                write_target = None
                if name not in conflicts:
                    if name in all_files:
                        if all_files[name] != item["sha256"]:
                            # Same key, different valid result: invalidate BOTH.
                            # Blindly choosing the first shard could serve
                            # incorrect cached compiler output.
                            conflicts.add(name)
                            del all_files[name]
                            target.unlink(missing_ok=True)
                    else:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        write_target = target

                # Verify ALL archive payloads, including duplicates and keys
                # discarded after a collision. Never accept unverified bytes.
                digest = hashlib.sha256()
                length = 0
                try:
                    with archive.open(member) as source:
                        if write_target is None:
                            for block in iter(lambda: source.read(1024 * 1024), b""):
                                length += len(block)
                                digest.update(block)
                        else:
                            with write_target.open("wb") as output:
                                for block in iter(lambda: source.read(1024 * 1024), b""):
                                    length += len(block)
                                    digest.update(block)
                                    output.write(block)
                    if length != item["size"] or digest.hexdigest() != item["sha256"]:
                        raise ValueError(f"Corrupted artifact: {name}")
                except Exception:
                    if write_target is not None:
                        write_target.unlink(missing_ok=True)
                    raise
                if write_target is not None:
                    all_files[name] = item["sha256"]
            members = archive.namelist()
            if set(members) != permitted:
                raise ValueError("Undeclared file in cache artifact")
            if len(members) != len(permitted):
                raise ValueError("Duplicate ZIP member in cache artifact")
        print(f"Validated shard {index + 1}/{count}: {len(expected[index])} Ninja objects", flush=True)
    wanted = set().union(*map(set, expected))
    if all_objects != wanted or not wanted:
        raise ValueError("Incomplete shard coverage")
    print(f"Validated {len(wanted)} unique compile outputs and "
          f"{len(all_files)} unambiguous compiler cache files; "
          f"discarded {len(conflicts)} conflicting cache keys", flush=True)
    if conflicts:
        print("Conflicting ccache keys (recompiled on cache miss): "
              + ", ".join(sorted(conflicts)[:10]), flush=True)


def check_hits(minimum, min_ratio=0.6):
    sys.path.insert(0, str(Path(__file__).parent))
    from build_telemetry import cache_stats
    stats = cache_stats()
    hits = stats.get("direct_cache_hit", 0) + stats.get("preprocessed_cache_hit", 0)
    misses = stats.get("cache_miss", 0)
    print(f"Final compilation: {hits} cache hits, {misses} cache misses", flush=True)
    ratio = hits / (hits + misses) if hits + misses else 0
    print(f"Compiler-cache hit ratio: {ratio:.1%} (required {min_ratio:.1%})", flush=True)
    if hits < minimum or ratio < min_ratio:
        raise ValueError("Shard cache reuse below safe minimum; refusing cold CUDA rebuild")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action", required=True)
    p = sub.add_parser("pack")
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--objects", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--revision", required=True)
    p.add_argument("--shard", type=int, required=True)
    p.add_argument("--count", type=int, required=True)
    p.add_argument("--ci", action="store_true")
    r = sub.add_parser("restore")
    r.add_argument("--input", type=Path, required=True)
    r.add_argument("--dest", type=Path, required=True)
    r.add_argument("--build", type=Path, required=True)
    r.add_argument("--revision", required=True)
    r.add_argument("--count", type=int, required=True)
    r.add_argument("--ci", action="store_true")
    q = sub.add_parser("check-hits")
    q.add_argument("--minimum", type=int, default=40)
    q.add_argument("--min-ratio", type=float, default=0.6)
    args = parser.parse_args()
    if args.action == "pack":
        pack(args.source, args.objects, args.output, args.revision, args.shard, args.count, args.ci)
    elif args.action == "restore":
        restore(args.input, args.dest, args.build, args.revision, args.count, args.ci)
    else:
        check_hits(args.minimum, args.min_ratio)


if __name__ == "__main__":
    main()
