"""Regression tests for the 5.32 credential-prompt failures.

The two exact strings below are the observed 5.32 backup-run failures; the
runner must classify them as fatal prompt attempts, never let a run wait.
"""
import sys
import unittest

from fixes.bsfix.noninteractive import (
    CredentialPromptError, ToolTimeoutError, contains_prompt, run_noninteractive,
)

PY = sys.executable


class PromptSignatureTests(unittest.TestCase):
    def test_exact_532_failure_strings_are_detected(self):
        self.assertTrue(contains_prompt("Enter the Proxmox password."))
        self.assertTrue(contains_prompt("Enter the VMware password."))

    def test_generic_prompts_detected(self):
        self.assertTrue(contains_prompt("root@10.0.0.5's password: "))
        self.assertTrue(contains_prompt(
            "Are you sure you want to continue connecting (yes/no/[fingerprint])?"))
        self.assertTrue(contains_prompt(
            "Windows PowerShell is in NonInteractive mode. Read and Prompt "
            "functionality is not available."))

    def test_benign_output_not_flagged(self):
        self.assertFalse(contains_prompt("Backup completed: 42 files, 1.2 GiB"))
        self.assertFalse(contains_prompt("password policy updated for user"))
        self.assertFalse(contains_prompt("BS: SUCCESS"))


class RunnerTests(unittest.TestCase):
    def test_success_and_output_capture(self):
        res = run_noninteractive([PY, "-c", "print('BS: SUCCESS')"], timeout=30)
        self.assertTrue(res.ok)
        self.assertIn("BS: SUCCESS", res.output)

    def test_stdin_is_devnull(self):
        # A child that reads stdin must see EOF immediately — never a prompt.
        res = run_noninteractive(
            [PY, "-c", "import sys; print(repr(sys.stdin.read()))"], timeout=30)
        self.assertTrue(res.ok)
        self.assertIn("''", res.output)

    def test_secret_stdin_pipe_delivers_exactly_the_secret(self):
        res = run_noninteractive(
            [PY, "-c", "import sys; sys.stdout.write(sys.stdin.read())"],
            timeout=30, secret_stdin="s3cr3t\n")
        self.assertTrue(res.ok)
        self.assertEqual(res.output.strip(), "s3cr3t")

    def test_prompt_attempt_raises_even_if_tool_exits_zero(self):
        with self.assertRaises(CredentialPromptError):
            run_noninteractive(
                [PY, "-c", "print('Enter the Proxmox password.')"], timeout=30)

    def test_hung_tool_is_killed_at_timeout(self):
        with self.assertRaises(ToolTimeoutError):
            run_noninteractive(
                [PY, "-c", "import time; time.sleep(60)"], timeout=1)

    def test_failure_exit_code_propagates(self):
        res = run_noninteractive([PY, "-c", "raise SystemExit(3)"], timeout=30)
        self.assertFalse(res.ok)
        self.assertEqual(res.returncode, 3)


if __name__ == "__main__":
    unittest.main()
