#!/usr/bin/env python3
"""Save selected project sources to an independent Git history."""
import argparse
import fcntl
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / ".checkpoints"
REPO = STORE / "history.git"
REF = "refs/heads/checkpoints"
RENDERER = ROOT.parent / "remotion-project"
LIMIT = 2 * 1024 * 1024

ROOT_FILES = (
    "AGENTS.md", "PROJECT_CONTEXT.md", "DEVELOPMENT_PROGRESS.md", "ROADMAP.md",
    "PROJECT_STATE.md", "Launch Video Factory.command", "audio.py", "images.py",
    "batch-images.sh", "export.sh", "produce.sh",
)
RENDERER_FILES = (
    "package.json", "package-lock.json", "tsconfig.json", "remotion.config.ts",
    "eslint.config.mjs", ".prettierrc", ".gitignore", "README.md", "AGENTS.md",
)
SUFFIXES = {".c", ".py", ".sh", ".command", ".html", ".css", ".js", ".ts", ".tsx", ".json", ".md", ".plist"}
EXCLUDE = {"backups", "__pycache__", "cache", "jobs", "models", "node_modules"}


def git(*args, tree=None, capture=False, check=True):
    # Ignore Git environment variables inherited from IDEs or a caller's worktree.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_AUTHOR_NAME="Video Factory Checkpoints", GIT_COMMITTER_NAME="Video Factory Checkpoints",
               GIT_AUTHOR_EMAIL="checkpoint@local.invalid", GIT_COMMITTER_EMAIL="checkpoint@local.invalid")
    command = ["/usr/bin/git", "--git-dir", str(REPO)]
    if tree:
        command.extend(("--work-tree", str(tree)))
    return subprocess.run([*command, *args], cwd=tree or ROOT, check=check,
                          stdout=subprocess.PIPE if capture else None, env=env)


def tree_files(root):
    if not root.is_dir() or root.is_symlink():
        return
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in EXCLUDE and not d.startswith(".")
                   and not (Path(base) / d).is_symlink()]
        for name in files:
            if name.startswith(".") or name.endswith(".bak"):
                continue
            path = Path(base) / name
            if path.suffix in SUFFIXES:
                yield path


def sources():
    for name in ROOT_FILES:
        yield ROOT / name, Path("short-studio") / name
    for name in ("tools", "animation", "factory/static", "factory/physics_studio", "simulations/ring-v6", "simulations/ring-v8", "simulations/ring-v12", "simulations/ring-v13", "simulations/ring-v14"):
        for path in tree_files(ROOT / name):
            yield path, Path("short-studio") / path.relative_to(ROOT)
    for name in (
        "server.py", "worker.py", "intelligence.py", "research_web.py", "research_rank.py", "research_engine.py", "creative_story.py", "scene_director.py", "scenegraph_job.py", "compact_scene.py", "cloud_policy.py", "motion_bridge.py", "entertainment_story.py", "hybrid_story.py", "cloud_intelligence.py", "research_nli.py", "research_tavily.py", "evidence.py", "editorial.py", "emotion.py",
        "narration.py", "narration_guard.py", "tts_mlx.py", "transcribe.swift", "test_narration.py",
    ):
        yield ROOT / "factory" / name, Path("short-studio/factory") / name
    for episode in (ROOT / "episodes").glob("*"):
        if episode.is_dir() and not episode.is_symlink():
            for name in ("episode.json", "motion.json", "script-and-references.md",
                         "prepare-layer.py"):
                path = episode / name
                yield path, Path("short-studio") / path.relative_to(ROOT)
    # Small shared sources that the production commands import or execute.
    for name in ("blackhole-short/watch.py", "black-hole-shot/render.py"):
        yield ROOT.parent / name, Path(name)
    for name in RENDERER_FILES:
        yield RENDERER / name, Path("remotion-project") / name
    for path in tree_files(RENDERER / "src"):
        yield path, Path("remotion-project") / path.relative_to(RENDERER)


def save(message):
    if not (RENDERER / "src").is_dir():
        raise RuntimeError(f"Renderer checkout unavailable: {RENDERER}")
    if not (REPO / "HEAD").exists():
        git("init", "--bare", "--initial-branch=checkpoints")
    with tempfile.TemporaryDirectory(prefix="video-factory-checkpoint-") as tmp:
        tree = Path(tmp)
        for source, relative in sources():
            if not source.is_file() or source.is_symlink():
                continue
            if any(parent.is_symlink() for parent in source.parents if parent != ROOT.parent):
                continue
            if source.stat().st_size > LIMIT:
                raise RuntimeError(f"Checkpoint file exceeds the 2 MiB source limit: {source}")
            target = tree / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        git("-c", "core.bare=false", "add", "--force", "--all", tree=tree)
        snapshot = git("write-tree", capture=True).stdout.decode().strip()
        head = git("rev-list", "-1", REF, capture=True, check=False) if has_head() else None
        parent = head.stdout.decode().strip() if head else ""
        if parent:
            old_tree = git("rev-parse", f"{parent}^{{tree}}", capture=True).stdout.decode().strip()
            if old_tree == snapshot:
                print(f"No source changes. Latest checkpoint {parent[:12]}")
                return
        commit_args = ["-c", "commit.gpgsign=false", "commit-tree", snapshot, "-m", message]
        if parent:
            commit_args.extend(("-p", parent))
        commit = git(*commit_args, capture=True).stdout.decode().strip()
        git("update-ref", REF, commit, parent or "0" * 40)
        print(f"Saved checkpoint {commit[:12]}: {message}")


def has_head():
    return git("show-ref", "--verify", "--quiet", REF, check=False).returncode == 0


def extract(revision, destination):
    import io
    import tarfile
    destination = destination.expanduser().absolute()
    if destination.exists() or destination.is_symlink():
        raise ValueError("Recovery destination must be a new directory")
    if not revision or revision.startswith("-"):
        raise ValueError("Use a checkpoint hash or the checkpoints branch")
    commit = git("rev-parse", "--verify", revision + "^{commit}", capture=True).stdout.decode().strip()
    archive = git("archive", commit, capture=True).stdout
    with tarfile.open(fileobj=io.BytesIO(archive)) as contents:
        for member in contents.getmembers():
            path = PurePosixPath(member.name)
            if path.is_absolute() or ".." in path.parts or not (member.isfile() or member.isdir()):
                raise ValueError(f"Unexpected recovery archive entry: {member.name}")
        destination.mkdir(mode=0o700)
        contents.extractall(destination, filter="data")
    print(f"Recovered {commit[:12]} into {destination}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    snap = commands.add_parser("save")
    snap.add_argument("message")
    log = commands.add_parser("log")
    log.add_argument("--count", type=int, default=10)
    recover = commands.add_parser("recover")
    recover.add_argument("revision")
    recover.add_argument("destination", type=Path)
    args = parser.parse_args()
    STORE.mkdir(mode=0o700, exist_ok=True)
    with (STORE / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if args.action == "save":
            save(args.message)
        elif args.action == "log":
            git("--no-pager", "log", f"-{max(1, args.count)}", "--date=iso-strict",
                "--format=%h %ad %s", REF)
        else:
            extract(args.revision, args.destination)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Checkpoint failed: {exc}") from exc
