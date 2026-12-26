import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import quality


class QualityTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(scratch.name)

    def test_gradle_retry(self):
        wrapper = Path("gradlew")
        lookup = "Plugin [id: 'kotlin'] was not found\n- Plugin Repositories (could not resolve plugin artifact 'x')"
        for prefix in ["", "> Task :compileKotlin FAILED", "Dependency verification failed", "Tests failed"]:
            wrapper.write_text(f'#!/bin/sh\necho "$@" >> calls\ncat <<EOF\n{prefix}\n{lookup}\nEOF\nexit 7\n')
            wrapper.chmod(0o755)
            with self.assertRaises(SystemExit) as error:
                quality.gradle(["jvmTest"])
            self.assertEqual(error.exception.code, 7)
            calls = Path("calls").read_text().splitlines()
            Path("calls").unlink()
            self.assertEqual(len(calls), 1 if prefix else 2)
            if not prefix:
                self.assertEqual(calls[1].replace(" --init-script scripts/central.init.gradle", ""), calls[0])

    @patch.dict(os.environ, GITHUB_OUTPUT="outputs")
    def test_successful_fallback_selects_same_endpoint_for_staging(self):
        wrapper = Path("gradlew")
        wrapper.write_text("""#!/bin/sh
case "$*" in
    *central.init.gradle*) exit 0 ;;
esac
echo "Plugin [id: 'kotlin'] was not found"
echo "Plugin Repositories (could not resolve plugin artifact 'x')"
exit 1
""")
        wrapper.chmod(0o755)
        quality.gradle(["jsNodeTest"])
        self.assertEqual(Path("outputs").read_text(), "alternate_central=true\n")

    def test_target_evidence(self):
        paths = quality.directories(["jvmTest", "jsNodeTest"], "")
        self.assertEqual(paths, quality.directories(["allTests"], "\n".join(map(str, paths))))
        for path in paths:
            path.mkdir(parents=True)
        good = '<testsuite tests="1" failures="0" errors="0" skipped="0"/>'
        (paths[0] / "TEST-case.xml").write_text(good)
        with self.assertRaisesRegex(ValueError, "jsNodeTest"):
            quality.verify(paths)
        js = paths[1] / "TEST-case.xml"
        for attr in ("skipped", "failures", "errors"):
            js.write_text(good.replace(f'{attr}="0"', f'{attr}="1"'))
            with self.assertRaises(ValueError):
                quality.verify(paths)
        js.write_text(good)
        quality.verify(paths)
        with patch.dict(os.environ, TASKS="jvmTest jsNodeTest", REPORTS=""), patch.object(
                sys, "argv", ["quality.py", "test"]), patch("quality.gradle"):
            with self.assertRaisesRegex(ValueError, "jvmTest"):
                quality.main()
