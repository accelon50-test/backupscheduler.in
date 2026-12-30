"""VMware fix tests: secret never in argv, child always -NonInteractive,
credential rebuilt in-process, script guarantees present."""
import unittest

from fixes.bsfix.credstash import STASH_COMMAND, build_stash_argv
from fixes.bsfix.dpapi import WindowsOnlyError
from fixes.bsfix.vmware_backup import SCRIPT_PATH, VMwareJob, build_backup_argv, run_backup

PASSWORD = "Sup3rSecret!vmware"


def make_job(**kw) -> VMwareJob:
    defaults = dict(server="vcsim.local", user="administrator@vsphere.local",
                    password=PASSWORD, vms=["VM-A", "VM-B"],
                    destination="C:/BSTest/Dest")
    defaults.update(kw)
    return VMwareJob(**defaults)


class StashTests(unittest.TestCase):
    def test_stash_argv_is_noninteractive_and_secret_free(self):
        argv = build_stash_argv("powershell.exe")
        self.assertIn("-NonInteractive", argv)
        self.assertIn("-NoProfile", argv)
        self.assertNotIn(PASSWORD, " ".join(argv))

    def test_stash_reads_secret_from_stdin_and_path_from_env(self):
        self.assertIn("$input", STASH_COMMAND)
        self.assertIn("$env:BS_CRED_FILE", STASH_COMMAND)
        self.assertIn("ConvertFrom-SecureString", STASH_COMMAND)  # DPAPI


class ArgvTests(unittest.TestCase):
    def test_password_never_in_argv(self):
        argv = build_backup_argv(make_job(), "C:/tmp/cred.dpapi")
        self.assertNotIn(PASSWORD, " ".join(argv))

    def test_child_is_noninteractive_with_file_script(self):
        argv = build_backup_argv(make_job(), "C:/tmp/cred.dpapi")
        self.assertIn("-NonInteractive", argv)
        self.assertIn("-NoProfile", argv)
        self.assertIn("-File", argv)
        self.assertIn(str(SCRIPT_PATH), argv)
        self.assertIn("-CredFile", argv)

    def test_vms_and_switches(self):
        argv = build_backup_argv(make_job(zip_output=True,
                                          accept_self_signed_cert=True), "c")
        self.assertIn("VM-A,VM-B", argv)
        self.assertIn("-Zip", argv)
        self.assertIn("-AcceptSelfSignedCert", argv)

    def test_missing_password_fails_before_any_subprocess(self):
        with self.assertRaises(ValueError):
            run_backup(make_job(password=""))

    def test_windows_only_handoff_is_explicit_on_other_platforms(self):
        import sys
        if sys.platform == "win32":
            self.skipTest("Windows host: stash would actually run")
        with self.assertRaises(WindowsOnlyError):
            run_backup(make_job(destination="/tmp/bs-test-dest"))


class ScriptGuaranteeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = SCRIPT_PATH.read_text(encoding="utf-8")

    def test_connect_always_uses_credential(self):
        self.assertIn("Connect-VIServer -Server $Server -Credential $cred", self.src)

    def test_credential_rebuilt_in_child_from_dpapi_stash(self):
        self.assertIn("ConvertTo-SecureString $encrypted", self.src)
        self.assertIn("PSCredential]::new($User, $secure)", self.src)

    def test_snapshot_always_removed_and_session_disconnected(self):
        self.assertIn("Remove-Snapshot -Snapshot $snap -Confirm:$false", self.src)
        self.assertIn("Disconnect-VIServer -Server $vi -Confirm:$false", self.src)
        # both live in the finally blocks
        self.assertGreaterEqual(self.src.count("finally"), 2)

    def test_stash_deleted_after_run(self):
        self.assertIn("Remove-Item -LiteralPath $CredFile -Force", self.src)


if __name__ == "__main__":
    unittest.main()
