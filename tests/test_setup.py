"""Tests for thermalcanary._setup (desktop-integration installer)."""
import errno
import os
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

    # No files created, should not raise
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


def test_sync_appimage_link_creates_and_refreshes_stable_file(tmp_path, mocker, monkeypatch):
    mocker.patch('thermalcanary._setup.Path.home', return_value=tmp_path)
    image_v1 = tmp_path / 'ThermalCanary-1.0.0.AppImage'
    image_v1.write_text('v1')
    monkeypatch.setenv('APPIMAGE', str(image_v1))

    sync_appimage_link()

    link = _stable_link()
    assert link.is_file() and not link.is_symlink()
    assert link.read_text() == 'v1'
    assert os.access(link, os.X_OK)

    # Rebuilt/renamed image on a later launch, the stable file self-heals.
    image_v2 = tmp_path / 'ThermalCanary-2.0.0.AppImage'
    image_v2.write_text('v2')
    monkeypatch.setenv('APPIMAGE', str(image_v2))

    sync_appimage_link()

    assert link.is_file() and not link.is_symlink()
    assert link.read_text() == 'v2'


def test_stable_file_survives_deleting_the_versioned_image(tmp_path, mocker, monkeypatch):
    mocker.patch('thermalcanary._setup.Path.home', return_value=tmp_path)
    image = tmp_path / 'ThermalCanary-1.0.0.AppImage'
    image.write_text('v1')
    monkeypatch.setenv('APPIMAGE', str(image))
    sync_appimage_link()

    image.unlink()

    link = _stable_link()
    assert link.exists() and os.access(link, os.X_OK)
    assert link.read_text() == 'v1'


def test_hardlink_failure_falls_back_to_copy(tmp_path, mocker, monkeypatch):
    mocker.patch('thermalcanary._setup.Path.home', return_value=tmp_path)
    mocker.patch('thermalcanary._setup.os.link',
                 side_effect=OSError(errno.EXDEV, 'cross-device'))
    image = tmp_path / 'ThermalCanary-1.0.0.AppImage'
    image.write_text('cross-device')
    monkeypatch.setenv('APPIMAGE', str(image))

    sync_appimage_link()

    link = _stable_link()
    assert link.is_file() and not link.is_symlink()
    assert link.read_text() == 'cross-device'
    assert link.stat().st_ino != image.stat().st_ino


def test_dangling_symlink_is_replaced_by_regular_file(tmp_path, mocker, monkeypatch):
    mocker.patch('thermalcanary._setup.Path.home', return_value=tmp_path)
    image = tmp_path / 'ThermalCanary-2.0.0.AppImage'
    image.write_text('new')
    monkeypatch.setenv('APPIMAGE', str(image))
    link = _stable_link()
    link.parent.mkdir(parents=True)
    phantom = tmp_path / 'deleted-old.AppImage'
    link.symlink_to(phantom)

    sync_appimage_link()

    assert link.is_file() and not link.is_symlink()
    assert link.read_text() == 'new'
    assert not phantom.exists()


def test_symlink_already_pointing_at_running_image_is_converted(tmp_path, mocker, monkeypatch):
    mocker.patch('thermalcanary._setup.Path.home', return_value=tmp_path)
    image = tmp_path / 'ThermalCanary-2.0.0.AppImage'
    image.write_text('running')
    monkeypatch.setenv('APPIMAGE', str(image))
    link = _stable_link()
    link.parent.mkdir(parents=True)
    link.symlink_to(image)

    sync_appimage_link()

    assert link.is_file() and not link.is_symlink()
    image.unlink()
    assert link.read_text() == 'running'


def test_symlink_to_older_live_image_is_replaced_without_touching_it(tmp_path, mocker, monkeypatch):
    mocker.patch('thermalcanary._setup.Path.home', return_value=tmp_path)
    old = tmp_path / 'ThermalCanary-1.0.0.AppImage'
    old.write_text('old')
    new = tmp_path / 'ThermalCanary-2.0.0.AppImage'
    new.write_text('new')
    monkeypatch.setenv('APPIMAGE', str(new))
    link = _stable_link()
    link.parent.mkdir(parents=True)
    link.symlink_to(old)

    sync_appimage_link()

    assert link.is_file() and not link.is_symlink()
    assert link.read_text() == 'new'
    assert old.read_text() == 'old'


def test_launching_from_stable_file_is_noop(tmp_path, mocker, monkeypatch):
    mocker.patch('thermalcanary._setup.Path.home', return_value=tmp_path)
    image = tmp_path / 'ThermalCanary-1.0.0.AppImage'
    image.write_text('stable')
    monkeypatch.setenv('APPIMAGE', str(image))
    sync_appimage_link()
    link = _stable_link()
    inode = link.stat().st_ino

    monkeypatch.setenv('APPIMAGE', str(link))
    sync_appimage_link()

    assert link.is_file() and link.stat().st_ino == inode
    assert link.read_text() == 'stable'


def test_failed_refresh_keeps_previous_stable_file_and_leaves_no_temp(tmp_path, mocker, monkeypatch):
    mocker.patch('thermalcanary._setup.Path.home', return_value=tmp_path)
    image_v1 = tmp_path / 'ThermalCanary-1.0.0.AppImage'
    image_v1.write_text('first')
    monkeypatch.setenv('APPIMAGE', str(image_v1))
    sync_appimage_link()
    link = _stable_link()

    image_v2 = tmp_path / 'ThermalCanary-2.0.0.AppImage'
    image_v2.write_text('second')
    monkeypatch.setenv('APPIMAGE', str(image_v2))
    mocker.patch('thermalcanary._setup.os.link',
                 side_effect=OSError(errno.EXDEV, 'cross-device'))
    mocker.patch('thermalcanary._setup.shutil.copy2',
                 side_effect=OSError(errno.EIO, 'disk read error'))

    sync_appimage_link()  # the OSError is swallowed by the caller contract

    assert link.read_text() == 'first'
    assert [p.name for p in link.parent.iterdir()] == [link.name]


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
    assert link.is_file() and link.read_text() == 'v1'

    apps = tmp_path / '.local/share/applications/thermalcanary.desktop'
    autostart = tmp_path / '.config/autostart/thermalcanary.desktop'
    assert f'Exec="{link}"' in apps.read_text()
    assert f'"{link}"' in autostart.read_text()


def test_uninstall_removes_stable_file(tmp_path, mocker, monkeypatch):
    mocker.patch('thermalcanary._setup.Path.home', return_value=tmp_path)
    mocker.patch('thermalcanary._setup.subprocess.run')

    image = tmp_path / 'ThermalCanary-1.0.0.AppImage'
    image.write_text('v1')
    monkeypatch.setenv('APPIMAGE', str(image))
    sync_appimage_link()
    link = _stable_link()
    assert link.is_file()

    _uninstall()

    assert not link.exists() and not link.is_symlink()
