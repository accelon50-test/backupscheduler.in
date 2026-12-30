"""Proxmox fix tests: BatchMode SSH (no prompts possible), token auth,
remove=0, and cleanup only after ALL destinations succeed."""
import os
import tempfile
import unittest

from fixes.bsfix.proxmox_api import (
    parse_archive_path, token_header, vzdump_payload,
)
from fixes.bsfix.proxmox_backup import ProxmoxJob, run_backup
from fixes.bsfix.ssh_transfer import (
    install_key_remote_command, scp_download_argv, ssh_exec_argv, ssh_options,
)

ARCHIVE = "/var/lib/vz/dump/vzdump-qemu-100-2026_12_30-09_30_00.vma.zst"
VOLID = "local:backup/vzdump-qemu-100-2026_12_30-09_30_00.vma.zst"
LOG = [
    "INFO: starting new backup job: vzdump 100 --storage local --mode snapshot",
    f"INFO: creating vzdump archive '{ARCHIVE}'",
    "INFO: Finished Backup of VM 100 (00:01:12)",
]


class SshArgvTests(unittest.TestCase):
    def test_batchmode_and_identities_only_always_present(self):
        opts = ssh_options("/tmp/key")
        joined = " ".join(opts)
        self.assertIn("BatchMode=yes", joined)          # THE fix: prompts disabled
        self.assertIn("IdentitiesOnly=yes", joined)
        self.assertIn("StrictHostKeyChecking=accept-new", joined)

    def test_scp_uses_capital_P_ssh_uses_small_p(self):
        scp = scp_download_argv("/tmp/k", "root", "pve", "/r/file", "/l/file", port=2222)
        ssh = ssh_exec_argv("/tmp/k", "root", "pve", "true", port=2222)
        self.assertEqual(scp[scp.index("-P") + 1], "2222")
        self.assertEqual(ssh[ssh.index("-p") + 1], "2222")
        self.assertIn("BatchMode=yes", " ".join(scp))
        self.assertIn("BatchMode=yes", " ".join(ssh))

    def test_install_command_idempotent_and_injection_safe(self):
        cmd = install_key_remote_command("ssh-ed25519 AAAAC3 comment")
        self.assertIn("grep -qxF", cmd)
        self.assertIn("chmod 600 ~/.ssh/authorized_keys", cmd)
        with self.assertRaises(ValueError):
            install_key_remote_command("ssh-ed25519 AAA'; rm -rf / #")


class ApiContractTests(unittest.TestCase):
    def test_token_header_format(self):
        self.assertEqual(
            token_header("backup@pve!sched", "uuid-secret"),
            "PVEAPIToken=backup@pve!sched=uuid-secret")

    def test_incomplete_token_raises_descriptive_error(self):
        with self.assertRaises(ValueError):
            token_header("backup@pve", "secret")     # missing !tokenname
        with self.assertRaises(ValueError):
            token_header("backup@pve!sched", "")     # missing secret

    def test_vzdump_never_auto_prunes(self):
        payload = vzdump_payload(100, "local", "snapshot")
        self.assertEqual(payload["remove"], "0")     # cleanup is explicit DELETE
        self.assertEqual(payload["vmid"], "100")

    def test_mode_validated(self):
        for mode in ("snapshot", "suspend", "stop"):
            self.assertEqual(vzdump_payload(100, "local", mode)["mode"], mode)
        with self.assertRaises(ValueError):
            vzdump_payload(100, "local", "hibernate")

    def test_archive_path_parsed_from_real_log_format(self):
        self.assertEqual(parse_archive_path(LOG), ARCHIVE)
        with self.assertRaises(RuntimeError):
            parse_archive_path(["INFO: nothing here"])


class FakeAPI:
    def __init__(self, size=1024, exitstatus="OK"):
        self.size = size
        self.exitstatus = exitstatus
        self.deleted = []
        self.vzdump_calls = []

    def vzdump(self, node, vmid, storage, mode, **kw):
        self.vzdump_calls.append((node, vmid, storage, mode, kw))
        return "UPID:pve:00001234:00000000:00000000:vzdump:100:root@pam:"

    def wait_task(self, node, upid, **kw):
        return {"status": "stopped", "exitstatus": self.exitstatus}

    def task_log_lines(self, node, upid):
        return LOG

    def find_backup(self, node, storage, vmid, basename=None):
        return {"volid": VOLID, "size": self.size, "vmid": vmid, "content": "backup"}

    def delete_content(self, node, storage, volid):
        self.deleted.append(volid)


def make_job(**kw) -> ProxmoxJob:
    defaults = dict(base_url="https://pve:8006", token_id="backup@pve!sched",
                    token_secret="uuid-secret", node="pve", vmid=100,
                    storage="local", ssh_user="root", ssh_host="pve",
                    key_store_path="/nonexistent")
    defaults.update(kw)
    return ProxmoxJob(**defaults)


def fake_lister(keyfile, job, archive_path):
    return [archive_path, archive_path + ".log"]


def make_downloader(fail_on_dest=None, size=1024):
    calls = []

    def downloader(keyfile, user, host, remote, local, *, port=22, timeout=0):
        calls.append((remote, local))
        if fail_on_dest and fail_on_dest in local:
            raise RuntimeError("Permission denied (publickey).")
        with open(local, "wb") as fh:
            fh.write(b"x" * (size if remote == ARCHIVE else 16))
    downloader.calls = calls
    return downloader


class OrchestrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d1 = os.path.join(self.tmp.name, "dest1")
        self.d2 = os.path.join(self.tmp.name, "dest2")

    def tearDown(self):
        self.tmp.cleanup()

    def test_success_deletes_temp_volume_once_after_all_destinations(self):
        api = FakeAPI()
        dl = make_downloader()
        artifacts = run_backup(make_job(), [self.d1, self.d2], api=api,
                               downloader=dl, remote_lister=fake_lister,
                               keyfile_override="dummy-key")
        self.assertEqual(api.deleted, [VOLID])          # exactly one cleanup
        self.assertEqual(len(artifacts), 2)             # archive in both dests
        self.assertEqual(len(dl.calls), 4)              # archive + .log per dest
        for remote, local in dl.calls:
            self.assertTrue(os.path.isfile(local))

    def test_failed_destination_keeps_temp_volume(self):
        api = FakeAPI()
        dl = make_downloader(fail_on_dest="dest2")
        with self.assertRaises(RuntimeError) as ctx:
            run_backup(make_job(), [self.d1, self.d2], api=api,
                       downloader=dl, remote_lister=fake_lister,
                       keyfile_override="dummy-key")
        self.assertEqual(api.deleted, [])               # KEPT for retry
        self.assertIn(VOLID, str(ctx.exception))
        self.assertIn("KEPT", str(ctx.exception))

    def test_size_mismatch_fails_and_keeps_volume(self):
        api = FakeAPI(size=2048)
        dl = make_downloader(size=1024)                 # writes wrong size
        with self.assertRaises(RuntimeError):
            run_backup(make_job(), [self.d1], api=api, downloader=dl,
                       remote_lister=fake_lister, keyfile_override="dummy-key")
        self.assertEqual(api.deleted, [])

    def test_failed_vzdump_task_raises_with_log_tail(self):
        api = FakeAPI(exitstatus="ERROR: backup failed")
        with self.assertRaises(RuntimeError) as ctx:
            run_backup(make_job(), [self.d1], api=api,
                       downloader=make_downloader(), remote_lister=fake_lister,
                       keyfile_override="dummy-key")
        self.assertIn("vzdump failed", str(ctx.exception))
        self.assertEqual(api.deleted, [])

    def test_no_destinations_rejected(self):
        with self.assertRaises(ValueError):
            run_backup(make_job(), [], api=FakeAPI(), keyfile_override="k")


if __name__ == "__main__":
    unittest.main()
