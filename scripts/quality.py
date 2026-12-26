"""Run read-only Gradle checks and enforce per-target JUnit evidence."""

import os
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET


def lookup_failure(log):
    return ("Plugin [id:" in log and "Plugin Repositories (could not resolve plugin artifact" in log
            and not re.search(r"(?im)^\s*> Task |verification failed|dependency verification|"
                              r"checksum mismatch|compilation error|tests? failed", log))


def gradle(tasks):
    command = ["./gradlew", "--no-daemon", "--console=plain", "--init-script", "scripts/plugins.init.gradle"]
    path = Path("build/pipeline/gradle.log")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as log:
        for attempt in range(2):
            if attempt:
                print("::notice::Retrying plugin lookup once via repo1.maven.org", flush=True)
                command.extend(["--init-script", "scripts/central.init.gradle"])
            with subprocess.Popen(command + tasks, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, errors="replace") as process:
                for line in process.stdout:
                    print(line, end="", flush=True)
                    log.write(line)
            if not process.returncode:
                if attempt and (output := os.getenv("GITHUB_OUTPUT")):
                    with open(output, "a", encoding="utf-8") as stream:
                        print("alternate_central=true", file=stream)
                return
            log.flush()
            if attempt or not lookup_failure(path.read_text()) or any("publish" in t.lower() for t in tasks):
                raise SystemExit(process.returncode)


def directories(tasks, explicit):
    paths = [Path(p) for p in explicit.splitlines() if p.strip()]
    if not paths:
        for task in tasks:
            *project, name = task.strip(":").split(":")
            paths.append(Path(*project, "build", "test-results", name))
    for path in paths:
        if ("build", "test-results") != path.parts[-3:-1] or path.is_absolute() or ".." in path.parts:
            raise ValueError(f"Expected [module/]build/test-results/target, got {path}")
        if not path.resolve().is_relative_to(Path.cwd()):
            raise ValueError(f"Report path outside project: {path}")
    return paths


def verify(paths):
    for path in paths:
        executed = 0
        for report in path.glob("TEST-*.xml"):
            suite = ET.parse(report).getroot()
            if suite.tag != "testsuite" or any(int(suite.attrib[k]) for k in ("failures", "errors")):
                raise ValueError(f"Invalid or failed suite in {report}")
            tests, skipped = int(suite.attrib["tests"]), int(suite.get("skipped", "0"))
            if not 0 <= skipped <= tests:
                raise ValueError(f"Invalid test counts in {report}")
            executed += tests - skipped
        if not executed:
            raise ValueError(f"No executed tests in {path}")
        print(f"{path}: {executed} tests executed")


def main():
    tasks = os.environ["TASKS"].split()
    if not tasks:
        raise ValueError("No tasks configured")
    if sys.argv[1] == "fast":
        return gradle(tasks)
    paths = directories(tasks, os.environ.get("REPORTS", ""))
    for path in paths:
        for stale in path.glob("TEST-*.xml"):
            stale.unlink()
    gradle(tasks)
    verify(paths)


if __name__ == "__main__":
    main()
