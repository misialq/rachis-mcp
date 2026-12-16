"""Collect independently versioned plugin snapshots, or publish collected results offline."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.error import HTTPError
from urllib.request import urlopen

from introspect_standalone_plugins import load_manifest, select_env_file

SCRIPTS = Path(__file__).resolve().parent
CATALOG = Path("src/schemas/standalone")
MANIFEST = Path(".github/standalone-plugins.json")


def command(*args):
    return subprocess.check_output(args, text=True).strip()


def latest_release(repo):
    slug = repo.removeprefix("https://github.com/").removesuffix(".git").strip("/")
    url = "https://api.github.com/repos/" + slug + "/releases/latest"
    try:
        with urlopen(url, timeout=30) as response:
            return json.load(response)["tag_name"]
    except HTTPError as error:
        if error.code != 404:
            raise
        return None


def resolve_revision(checkout, fallback, release=None):
    git = ("git", "-C", str(checkout))
    tags = command(*git, "tag", "--list").splitlines()
    stable = [tag for tag in tags if re.fullmatch(r"v?\d+(?:\.\d+)+", tag)]
    ref = max(stable, key=lambda t: (tuple(map(int, t.lstrip("v").split("."))), t)) if stable else fallback
    if release:
        ref = "refs/tags/" + release
    sha = command(*git, "rev-parse", "--verify", ref + "^{commit}")
    command(*git, "checkout", "--detach", sha)
    return sha, ref


def collect(entry, work):
    repo = work / "checkout"
    command("git", "clone", "--quiet", entry["repo"], str(repo))
    sha, ref = resolve_revision(repo, "origin/" + entry.get("ref", "main"), latest_release(entry["repo"]))
    env = select_env_file(repo / entry.get("env_dir", "environment-files"), selection="latest")
    if env is None:
        raise ValueError("No supported environment file at " + sha)
    prefix = str(work / "env")
    command("micromamba", "create", "-y", "-p", prefix, "-f", str(env.path))
    python = ("micromamba", "run", "-p", prefix, "python")
    command(*python, "-m", "pip", "install", "--force-reinstall", "--no-deps", "git+" + repo.as_uri() + "@" + sha)
    name = entry["name"]
    result = json.loads(command(*python, str(SCRIPTS / "introspect_plugins.py"),
                                "--only", name, "--verify-revision", sha))
    plugin = result[name]
    framework = plugin.pop("framework_version")
    version = plugin.pop("plugin_version")
    # Only a stable installed framework version supplies release-level evidence.
    matched = re.fullmatch(r"(\d{4})\.(\d+)(?:\.\d+)?", framework)
    compatibility = entry.get("compatibility", {}).get(sha, {}).copy()
    for release, record in compatibility.items():
        if record.get("status") not in {"declared", "incompatible"} or not record.get("evidence"):
            raise ValueError("Missing explicit upstream compatibility evidence for " + release)
    if matched:
        compatibility[".".join(matched.groups())] = {
            "status": "verified", "evidence": "Plugin loaded and introspected with framework " + framework}
    date = command("git", "-C", str(repo), "show", "-s", "--format=%ct", sha)
    return dict(name=name, revision=sha, ref=ref, source=entry["repo"], plugin_version=version,
                environment=str(env.path.relative_to(repo)), framework_version=framework,
                revision_date=datetime.fromtimestamp(int(date), timezone.utc).isoformat(),
                introspected_at=datetime.now(timezone.utc).isoformat(),
                compatibility=compatibility, plugin=plugin)


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def publish(entries, results, catalog):
    attempts_path = catalog / "attempts.json"
    attempts = json.loads(attempts_path.read_text())
    for entry in entries:
        name = entry["name"]
        path = results / (name + ".json")
        result = json.loads(path.read_text()) if path.exists() else {"detail": "Refresh produced no result"}
        if "detail" in result:
            attempts[name] = result
            continue
        sha = result["revision"]
        if not re.fullmatch("[a-f0-9]{40}", sha) or result["name"] != name or result["source"] != entry["repo"]:
            raise ValueError("Invalid snapshot identity for " + name)
        target = catalog / name / (sha + ".json")
        if not target.exists():
            write(target, result)
        attempts.pop(name, None)
    write(attempts_path, attempts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=["collect", "publish"])
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    entries = load_manifest(MANIFEST)
    if args.operation == "publish":
        publish(entries, args.results, CATALOG)
    else:
        for entry in entries:
            try:
                with tempfile.TemporaryDirectory() as directory:
                    result = collect(entry, Path(directory))
            except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
                result = {"detail": str(error), "attempted_at": datetime.now(timezone.utc).isoformat()}
            write(args.results / (entry["name"] + ".json"), result)
