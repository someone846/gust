#!/usr/bin/env python3
"""Record hardware, source revisions, and source fingerprints for this run."""

from hashlib import sha256
from pathlib import Path
import subprocess

from parameters import ROOT

REPO = ROOT.parent
WORKSPACE = REPO.parent
TARGET = ROOT / "logs/environment.txt"
REPOS = {
    "Gust": REPO,
    "local HyperFold paper": WORKSPACE / "6b0020e4c6df4164c6acadfd",
    "WHIR": WORKSPACE / "whir",
    "HyperFold": WORKSPACE / "hyperfold-latest",
    "FRI-Binius": WORKSPACE / "binius",
    "DeepFold/BaseFold candidate": WORKSPACE / "deepfold",
    "Plonkish BaseFold and vendored p3-flock": WORKSPACE / "plonkish_basefold",
    "ERA": WORKSPACE / "era",
}


def run(command, cwd=REPO):
    result = subprocess.run(command, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    return f"$ {' '.join(command)}\n{result.stdout.rstrip()}\n"


def main():
    if (ROOT / ".build/flock/.git").is_dir():
        REPOS["Flock Ligerito"] = ROOT / ".build/flock"
    output = []
    for command in (
        ["date", "-Iseconds"], ["uname", "-srmo"], ["lscpu"], ["lscpu", "-e=CPU,CORE,SOCKET,NODE"],
        ["numactl", "--hardware"], ["taskset", "-c", "64-95", "numactl", "--show"], ["free", "-h"],
        ["cat", "/proc/self/cgroup"], ["rustc", "-vV"], ["cargo", "-V"], ["rustup", "toolchain", "list"],
        ["df", "-h", "."],
    ):
        output.append(run(command))
    cgroup = Path("/proc/self/cgroup").read_text().strip().split(":")[-1].lstrip("/")
    cgroup_root = Path("/sys/fs/cgroup") / cgroup
    for folder in (cgroup_root, *cgroup_root.parents):
        if not folder.is_relative_to("/sys/fs/cgroup"):
            break
        for name in ("memory.max", "cpu.max", "cpuset.cpus.effective", "cpuset.mems.effective"):
            path = folder / name
            if path.is_file():
                output.append(f"{path} {path.read_text().strip()}\n")
    output.append("Build: locked release, Rust 1.95 stable for Gust, no additional RUSTFLAGS.\n"
                  "Gust thin LTO, 1 codegen unit, runtime IFMA52. Profile uses verify-profile.\n"
                  "Timing: CPUs 64-95 (one physical NUMA node), default first touch.\n")
    manifest = []
    for name, repo in REPOS.items():
        output.append(f"\n{name}\n")
        for command in (
            ["git", "log", "-1", "--format=%H %s"], ["git", "status", "--short", "--branch"],
        ):
            output.append(run(command, repo))
        result = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
                                cwd=repo, capture_output=True, check=True)
        for relative in sorted(set(result.stdout.decode().split("\0"))):
            path = repo / relative
            if (path.is_file() and path.suffix in {".rs", ".toml", ".lock", ".tex", ".py"}
                    and not (repo == REPO and path.is_relative_to(ROOT))):
                manifest.append(f"{sha256(path.read_bytes()).hexdigest()}  {path.relative_to(WORKSPACE)}")
    for path in sorted((ROOT / "scripts").iterdir()):
        if path.is_file():
            manifest.append(f"{sha256(path.read_bytes()).hexdigest()}  {path.relative_to(WORKSPACE)}")
    TARGET.write_text("\n".join(output))
    (ROOT / "logs/source.sha256").write_text("\n".join(manifest) + "\n")


if __name__ == "__main__":
    main()
