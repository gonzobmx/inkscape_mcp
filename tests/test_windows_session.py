"""Windows bus ownership, readiness and endpoint selection."""

from unittest.mock import Mock

import pytest

from inkscape_mcp import bus_manager as bm


@pytest.fixture(autouse=True)
def state(monkeypatch, tmp_path):
    monkeypatch.setattr(bm, "is_windows", lambda: True)
    monkeypatch.setattr(bm, "is_macos", lambda: False)
    monkeypatch.delenv("DBUS_SESSION_BUS_ADDRESS", raising=False)
    monkeypatch.setattr(bm, "STATE_DIR", tmp_path)
    monkeypatch.setattr(bm, "ADDRESS_FILE", tmp_path / "bus_address")
    monkeypatch.setattr(bm, "find_dbus_daemon", lambda: "daemon")
    monkeypatch.setattr(bm.subprocess, "Popen", Mock(side_effect=AssertionError("unexpected launch")))


def test_normalization(monkeypatch):
    address = "tcp:port=1,host=localhost,family=ipv4,guid=abcd"
    assert bm.normalize_address(address) == address.replace("localhost", "127.0.0.1")
    for other in (address.replace("ipv4", "ipv6"), address.replace(",family=ipv4", ""), "unix:path=/localhost"):
        assert bm.normalize_address(other) == other
    monkeypatch.setattr(bm, "is_windows", lambda: False)
    assert bm.normalize_address(address) == address


@pytest.mark.parametrize("address", ["", "autolaunch:", "tcp:host=localhost;autolaunch:", "tcp:host=a,host=b"])
def test_invalid_explicit(monkeypatch, address):
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", address)
    with pytest.raises(bm.BusError, match="DBUS_SESSION_BUS_ADDRESS"):
        bm.ensure_bus("gdbus")


def test_external_never_falls_back_or_owns_gui(monkeypatch):
    address = "tcp:host=127.0.0.1,port=1"
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", address)
    bm.ADDRESS_FILE.write_text("tcp:host=localhost,port=2")
    probe = Mock(side_effect=[False, True])
    monkeypatch.setattr(bm, "_bus_reachable", probe)
    with pytest.raises(bm.BusError, match="unreachable"):
        bm.ensure_bus("gdbus")
    assert bm.ensure_bus("gdbus") == address
    assert bm.ADDRESS_FILE.read_text() == "tcp:host=localhost,port=2"
    monkeypatch.setattr(bm, "_inkscape_registered", lambda *args: False)
    monkeypatch.setattr(bm, "_launched_pid", Mock(side_effect=AssertionError))
    with pytest.raises(bm.BusError, match="external"):
        bm.ensure_inkscape("gdbus", address, "inkscape")


@pytest.mark.parametrize("exited", [True, False])
def test_stale_recovery(monkeypatch, exited):
    old = "tcp:host=localhost,port=2"
    bm.ADDRESS_FILE.write_text(old)
    new = "tcp:host=127.0.0.1,port=3,guid=abcd"

    def launch(argv, stdout, stderr, **kwargs):
        assert "--address=tcp:host=127.0.0.1,port=0,family=ipv4" in argv
        stdout.write(new)
        stderr.write("startup failure")
        proc = Mock(returncode=1)
        proc.poll.return_value = 1 if exited else None
        return proc

    monkeypatch.setattr(bm.subprocess, "Popen", launch)

    def reachable(gdbus, address):
        assert bm.ADDRESS_FILE.read_text() == old
        return address == new

    monkeypatch.setattr(bm, "_bus_reachable", reachable)
    if exited:
        with pytest.raises(bm.BusError, match="code 1: startup failure"):
            bm.ensure_bus("gdbus")
        assert bm.ADDRESS_FILE.read_text() == old
    else:
        assert bm.ensure_bus("gdbus") == bm.ADDRESS_FILE.read_text() == new
