"""Tests for thermalcanary._setup (desktop-integration installer)."""
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch, call

import pytest

try:
    from thermalcanary._setup import (
        _desktop_contents, _autostart_contents, _exec_value, _stable_link,
        _install, _uninstall, main, sync_appimage_link,
    )
    _HAS_SETUP = True
except ImportError:
    _HAS_SETUP = False

pytestmark = pytest.mark.skipif(not _HAS_SETUP, reason="_setup not in sandbox")


@pytest.fixture(autouse=True)
def _clean_appimage_env(monkeypatch):
    # Default every test to the pipx/pip (non-AppImage) code path unless a
    # test explicitly sets $APPIMAGE.
    monkeypatch.delenv('APPIMAGE', raising=False)
    monkeypatch.delenv('XDG_DATA_HOME', raising=False)


# ---------------------------------------------------------------------------
# main() routing
# ---------------------------------------------------------------------------

def test_main_routes_to_install(mocker):
    install_mock = mocker.patch('thermalcanary._setup._install')
    uninstall_mock = mocker.patch('thermalcanary._setup._uninstall')
    mocker.patch.object(sys, 'argv', ['thermalcanary-setup'])
    main()
    install_mock.assert_called_once()
    uninstall_mock.assert_not_called()


def test_main_routes_to_uninstall(mocker):
    install_mock = mocker.patch('thermalcanary._setup._install')
    uninstall_mock = mocker.patch('thermalcanary._setup._uninstall')
    mocker.patch.object(sys, 'argv', ['thermalcanary-setup', '--uninstall'])
    main()
    uninstall_mock.assert_called_once()
    install_mock.assert_not_called()


# ---------------------------------------------------------------------------
# _install()
# ---------------------------------------------------------------------------

def test_install_creates_icon(tmp_path, mocker):
    mocker.patch('thermalcanary._setup.Path.home', return_value=tmp_path)
    fake_src = tmp_path / 'icon.png'
    fake_src.write_bytes(b'\x89PNG')
    ctx = MagicMock()
    ctx.__enter__ = MagicMock(return_value=fake_src)
    ctx.__exit__ = MagicMock(return_value=False)
    mocker.patch('thermalcanary._setup.importlib.resources.as_file', return_value=ctx)
    mocker.patch('thermalcanary._setup.importlib.resources.files', return_value=MagicMock())
    mocker.patch('thermalcanary._setup.subprocess.run')

    _install()

    icon_dst = tmp_path / '.local/share/icons/hicolor/256x256/apps/thermalcanary.png'
    assert icon_dst.exists()


def test_install_writes_desktop_file(tmp_path, mocker):
    mocker.patch('thermalcanary._setup.Path.home', return_value=tmp_path)
    fake_src = tmp_path / 'icon.png'
    fake_src.write_bytes(b'\x89PNG')
    ctx = MagicMock()
    ctx.__enter__ = MagicMock(return_value=fake_src)
    ctx.__exit__ = MagicMock(return_value=False)
    mocker.patch('thermalcanary._setup.importlib.resources.as_file', return_value=ctx)
    mocker.patch('thermalcanary._setup.importlib.resources.files', return_value=MagicMock())
    mocker.patch('thermalcanary._setup.subprocess.run')

    _install()

    apps = tmp_path / '.local/share/applications/thermalcanary.desktop'
    assert apps.read_text() == _desktop_contents('thermalcanary')


def test_install_writes_autostart_file(tmp_path, mocker):
    mocker.patch('thermalcanary._setup.Path.home', return_value=tmp_path)
    fake_src = tmp_path / 'icon.png'
    fake_src.write_bytes(b'\x89PNG')
    ctx = MagicMock()
    ctx.__enter__ = MagicMock(return_value=fake_src)
    ctx.__exit__ = MagicMock(return_value=False)
    mocker.patch('thermalcanary._setup.importlib.resources.as_file', return_value=ctx)
    mocker.patch('thermalcanary._setup.importlib.resources.files', return_value=MagicMock())
    mocker.patch('thermalcanary._setup.subprocess.run')

    _install()

    autostart = tmp_path / '.config/autostart/thermalcanary.desktop'
    assert autostart.read_text() == _autostart_contents('thermalcanary')


def test_install_calls_update_commands(tmp_path, mocker):
    mocker.patch('thermalcanary._setup.Path.home', return_value=tmp_path)
    fake_src = tmp_path / 'icon.png'
    fake_src.write_bytes(b'\x89PNG')
    ctx = MagicMock()
    ctx.__enter__ = MagicMock(return_value=fake_src)
    ctx.__exit__ = MagicMock(return_value=False)
    mocker.patch('thermalcanary._setup.importlib.resources.as_file', return_value=ctx)
    mocker.patch('thermalcanary._setup.importlib.resources.files', return_value=MagicMock())
    run_mock = mocker.patch('thermalcanary._setup.subprocess.run')

    _install()

    cmds = [c.args[0][0] for c in run_mock.call_args_list]
    assert 'update-desktop-database' in cmds
    assert 'gtk-update-icon-cache' in cmds


# ---------------------------------------------------------------------------
# _uninstall()
# ---------------------------------------------------------------------------

def test_uninstall_removes_existing_files(tmp_path, mocker):
    mocker.patch('thermalcanary._setup.Path.home', return_value=tmp_path)
    mocker.patch('thermalcanary._setup.subprocess.run')

    desktop = tmp_path / '.local/share/applications/thermalcanary.desktop'
    autostart = tmp_path / '.config/autostart/thermalcanary.desktop'
    icon = tmp_path / '.local/share/icons/hicolor/256x256/apps/thermalcanary.png'
    for p in (desktop, autostart, icon):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text('x')

    _uninstall()

    assert not desktop.exists()
    assert not autostart.exists()
    assert not icon.exists()


def test_uninstall_handles_missing_files(tmp_path, mocker):
    mocker.patch('thermalcanary._setup.Path.home', return_value=tmp_path)
    mocker.patch('thermalcanary._setup.subprocess.run')

    # No files created — should not raise
    _uninstall()


def test_uninstall_calls_update_desktop_database(tmp_path, mocker):
    mocker.patch('thermalcanary._setup.Path.home', return_value=tmp_path)
    run_mock = mocker.patch('thermalcanary._setup.subprocess.run')

    _uninstall()

    cmds = [c.args[0][0] for c in run_mock.call_args_list]
    assert 'update-desktop-database' in cmds


# ---------------------------------------------------------------------------
# AppImage stable-symlink handling
# ---------------------------------------------------------------------------

def test_exec_value_bare_command_without_appimage():
    assert _exec_value() == 'thermalcanary'


def test_exec_value_points_at_stable_link_under_appimage(tmp_path, mocker, monkeypatch):
    mocker.patch('thermalcanary._setup.Path.home', return_value=tmp_path)
    monkeypatch.setenv('APPIMAGE', '/fake/ThermalCanary-9.9.9.AppImage')

    link = tmp_path / '.local/share/thermalcanary/ThermalCanary.AppImage'
    assert _exec_value() == f'"{link}"'


def test_sync_appimage_link_noop_without_appimage(tmp_path, mocker):
    mocker.patch('thermalcanary._setup.Path.home', return_value=tmp_path)
    sync_appimage_link()  # must not raise, must not create anything
    assert not (tmp_path / '.local/share/thermalcanary').exists()


def test_sync_appimage_link_creates_and_refreshes_symlink(tmp_path, mocker, monkeypatch):
    mocker.patch('thermalcanary._setup.Path.home', return_value=tmp_path)
    image_v1 = tmp_path / 'ThermalCanary-1.0.0.AppImage'
    image_v1.write_text('v1')
    monkeypatch.setenv('APPIMAGE', str(image_v1))

    sync_appimage_link()

    link = _stable_link()
    assert link.is_symlink()
    assert link.resolve() == image_v1.resolve()

    # Rebuilt/renamed image on a later launch — symlink self-heals.
    image_v2 = tmp_path / 'ThermalCanary-2.0.0.AppImage'
    image_v2.write_text('v2')
    monkeypatch.setenv('APPIMAGE', str(image_v2))

    sync_appimage_link()

    assert link.resolve() == image_v2.resolve()


def test_install_wires_appimage_exec_and_link(tmp_path, mocker, monkeypatch):
    mocker.patch('thermalcanary._setup.Path.home', return_value=tmp_path)
    fake_src = tmp_path / 'icon.png'
    fake_src.write_bytes(b'\x89PNG')
    ctx = MagicMock()
    ctx.__enter__ = MagicMock(return_value=fake_src)
    ctx.__exit__ = MagicMock(return_value=False)
    mocker.patch('thermalcanary._setup.importlib.resources.as_file', return_value=ctx)
    mocker.patch('thermalcanary._setup.importlib.resources.files', return_value=MagicMock())
    mocker.patch('thermalcanary._setup.subprocess.run')

    image = tmp_path / 'ThermalCanary-1.0.0.AppImage'
    image.write_text('v1')
    monkeypatch.setenv('APPIMAGE', str(image))

    _install()

    link = _stable_link()
    assert link.resolve() == image.resolve()

    apps = tmp_path / '.local/share/applications/thermalcanary.desktop'
    autostart = tmp_path / '.config/autostart/thermalcanary.desktop'
    assert f'Exec="{link}"' in apps.read_text()
    assert f'"{link}"' in autostart.read_text()


def test_uninstall_removes_stable_symlink(tmp_path, mocker, monkeypatch):
    mocker.patch('thermalcanary._setup.Path.home', return_value=tmp_path)
    mocker.patch('thermalcanary._setup.subprocess.run')

    image = tmp_path / 'ThermalCanary-1.0.0.AppImage'
    image.write_text('v1')
    monkeypatch.setenv('APPIMAGE', str(image))
    sync_appimage_link()
    link = _stable_link()
    assert link.is_symlink()

    _uninstall()

    assert not link.exists() and not link.is_symlink()
