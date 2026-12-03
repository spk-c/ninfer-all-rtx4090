"""Windows package provenance guard, without building or running CUDA."""
import os
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[2]
HELPER = ROOT / "scripts/windows-release-identity.ps1"
PWSH = shutil.which("pwsh") or shutil.which("powershell")


@unittest.skipUnless(os.name == "nt" and PWSH, "Windows PowerShell required")
class WindowsReleaseIdentityTest(unittest.TestCase):
    def invoke(self, script, expect_ok):
        cmd = "$ErrorActionPreference='Stop'; . '" + str(HELPER).replace("'", "''") + "'; " + script
        result = subprocess.run([PWSH, "-NoProfile", "-NonInteractive", "-Command", cmd],
                                cwd=ROOT, capture_output=True, text=True, errors="replace", timeout=30)
        self.assertEqual(result.returncode == 0, expect_ok, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def test_revision_and_describe(self):
        rev = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        build = subprocess.check_output(["git", "describe", "--always", "--tags"], cwd=ROOT, text=True).strip()
        for identity in (rev, rev[:12], build):
            self.invoke(f"Assert-WindowsReleaseBuildRevision -RepoRoot . -BuildId '{identity}' -Revision '{rev}' -ModifiedSources $false", True)
        self.invoke(f"Assert-WindowsReleaseBuildRevision -RepoRoot . -BuildId '{build}-dirty' -Revision '{rev}' -ModifiedSources $true", True)
        self.invoke(f"Assert-WindowsReleaseBuildRevision -RepoRoot . -BuildId '{build}-dirty' -Revision '{rev}' -ModifiedSources $false", False)
        self.invoke(f"Assert-WindowsReleaseBuildRevision -RepoRoot . -BuildId 'unknown' -Revision '{rev}' -ModifiedSources $false", False)
        self.invoke(f"Assert-WindowsReleaseBuildRevision -RepoRoot . -BuildId '{build}' -Revision '{'0'*40}' -ModifiedSources $false", False)

    def test_launcher_version_exact(self):
        self.invoke("Assert-WindowsReleaseLauncherVersion -Command ninfer-serve -Version v1 -BuildId abc -Reported 'ninfer-serve v1+abc'", True)
        for actual in ("ninfer-serve v1+old", "ninfer-serve v2+abc", "ninfer v1+abc", "ninfer-serve v1+ABC"):
            output = self.invoke(f"Assert-WindowsReleaseLauncherVersion -Command ninfer-serve -Version v1 -BuildId abc -Reported '{actual}'", False)
            self.assertIn("Stale launcher", output)

    def test_packager_preflight_precedes_asset_mutation(self):
        script = (ROOT / "scripts/package-release.ps1").read_text(encoding="utf-8-sig")
        self.assertLess(script.index("Assert-WindowsReleaseBuildRevision"), script.index("Remove-Item"))
        self.assertLess(script.index("Assert-WindowsReleaseLaunchers"), script.index("Remove-Item"))
