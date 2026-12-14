"""The vmstat logger's checks. vmstat itself is Linux-only, so subprocess.Popen is faked."""

import subprocess

import pytest

from app import monitor


class FakeProc:
    def __init__(self, cmd, stdout, stderr, env):
        self.cmd, self.env = cmd, env
        self.code = None
        stdout.write(b"procs ...\n")

    def poll(self):
        return self.code

    def terminate(self):
        self.code = 0

    def wait(self, timeout=None):
        return self.code


@pytest.fixture
def logger(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "Popen", FakeProc)
    return monitor.VmstatLogger(tmp_path)


def test_start_stop_and_read(logger):
    name = logger.start("t3.micro-exp1")
    assert name.startswith("t3.micro-exp1-") and name.endswith("Z.log")
    assert logger.proc.cmd == ["vmstat", "-t", "-n", "1"] and logger.proc.env["TZ"] == "UTC"
    assert logger.running
    with pytest.raises(RuntimeError):
        logger.start("again")  # one log at a time
    assert logger.stop() == name and not logger.running
    assert logger.path(name).read_text().startswith("procs")


@pytest.mark.parametrize("label", ["", "../etc", "a b", ".hidden", "x" * 65])
def test_bad_labels(logger, label):
    with pytest.raises(ValueError):
        logger.start(label)


@pytest.mark.parametrize("name", ["../secrets.log", "a.txt", "..log", "x/../y.log"])
def test_path_refuses_anything_outside_the_log_folder(logger, name):
    with pytest.raises((ValueError, FileNotFoundError)):
        logger.path(name)
