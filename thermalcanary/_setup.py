"""
thermalcanary-setup — desktop integration for pipx / pip / AppImage installs.

Creates:
  ~/.local/share/applications/thermalcanary.desktop
  ~/.config/autostart/thermalcanary.desktop
  ~/.local/share/icons/hicolor/256x256/apps/thermalcanary.png

When running as a packaged AppImage ($APPIMAGE set by the AppImage runtime),
Exec= never points at the versioned image directly — each build ships a new
filename and users move images around, so a path captured at install-time
would rot the moment the image is rebuilt, renamed, or relocated. Instead
Exec= points at a STABLE symlink (~/.local/share/thermalcanary/ThermalCanary
.AppImage) that sync_appimage_link() re-points at the current $APPIMAGE on
every launch — a rebuilt/renamed/moved image self-heals without the user
re-running setup.
"""

import importlib.resources
import os
import shutil
import subprocess  # nosec B404
import sys
from pathlib import Path

_STABLE_LINK_NAME = "ThermalCanary.AppImage"


def _data_dir() -> Path:
    base = os.environ.get("XDG_DATA_HOME")
    if base:
        return Path(base) / "thermalcanary"
    return Path.home() / ".local/share/thermalcanary"


def _stable_link() -> Path:
    return _data_dir() / _STABLE_LINK_NAME


def appimage_path() -> str | None:
    """Absolute path to the running AppImage, or None when not packaged."""
    return os.environ.get("APPIMAGE")


def _exec_value() -> str:
    """The Exec= target: the stable symlink when running as an AppImage,
    otherwise the bare pipx/pip command (resolved via $PATH)."""
    appimg = appimage_path()
    if appimg is None:
        return "thermalcanary"
    return f'"{_stable_link()}"'


def _desktop_contents(exec_value: str) -> str:
    return f"""\
[Desktop Entry]
Type=Application
Name=Thermal Canary
GenericName=Hardware Monitor
Comment=GPU and CPU thermal gauges for Linux gamers
Icon=thermalcanary
Exec={exec_value}
Terminal=false
Categories=Utility;System;Monitor;
Keywords=temperature;thermal;gpu;cpu;ram;gauge;hardware;monitor;sensor;
StartupWMClass=thermalcanary
StartupNotify=false
"""


def _autostart_contents(exec_value: str) -> str:
    return f"""\
[Desktop Entry]
Type=Application
Name=Thermal Canary
Exec=bash -c 'sleep 8 && {exec_value}'
Hidden=false
X-GNOME-Autostart-enabled=true
"""


def _refresh_appimage_link(target: str) -> None:
    """Point the stable symlink at `target` (the current AppImage), replacing
    any existing link/file. Raises OSError on failure for the caller to catch."""
    link = _stable_link()
    link.parent.mkdir(parents=True, exist_ok=True)
    if link.is_symlink() or link.exists():
        link.unlink()
    link.symlink_to(target)


def sync_appimage_link() -> None:
    """Refresh the stable symlink to this launch's AppImage. No-op when not
    running as a packaged AppImage. Call on every launch (not just first-run
    setup) so a rebuilt/renamed/moved image keeps its autostart/app-grid
    entries working without the user re-running setup."""
    appimg = appimage_path()
    if appimg is None:
        return
    try:
        _refresh_appimage_link(appimg)
    except OSError:
        pass


def main() -> None:
    if "--uninstall" in sys.argv:
        _uninstall()
        return
    _install()


def _install() -> None:
    home = Path.home()

    icon_dst = home / ".local/share/icons/hicolor/256x256/apps/thermalcanary.png"
    icon_dst.parent.mkdir(parents=True, exist_ok=True)
    pkg = importlib.resources.files("thermalcanary")
    with importlib.resources.as_file(pkg / "assets" / "icon.png") as src:
        shutil.copy2(src, icon_dst)
    print(f"icon      -> {icon_dst}")

    appimg = appimage_path()
    if appimg is not None:
        _refresh_appimage_link(appimg)
        print(f"appimage  -> {_stable_link()}")

    exec_value = _exec_value()

    apps = home / ".local/share/applications/thermalcanary.desktop"
    apps.parent.mkdir(parents=True, exist_ok=True)
    apps.write_text(_desktop_contents(exec_value))
    print(f"app entry -> {apps}")

    autostart = home / ".config/autostart/thermalcanary.desktop"
    autostart.parent.mkdir(parents=True, exist_ok=True)
    autostart.write_text(_autostart_contents(exec_value))
    print(f"autostart -> {autostart}")

    subprocess.run(["update-desktop-database", str(apps.parent)],  # nosec B603 B607
                   capture_output=True)
    subprocess.run(["gtk-update-icon-cache", "-f", "-t",  # nosec B603 B607
                    str(icon_dst.parent.parent.parent)],
                   capture_output=True)

    print("\nDone. Thermal Canary will appear in your app grid and auto-start on login.")


def _uninstall() -> None:
    home = Path.home()
    for p in [
        home / ".local/share/applications/thermalcanary.desktop",
        home / ".config/autostart/thermalcanary.desktop",
        home / ".local/share/icons/hicolor/256x256/apps/thermalcanary.png",
        _stable_link(),
        Path(f"/run/user/{os.getuid()}/thermalcanary.lock"),
    ]:
        if p.is_symlink() or p.exists():
            p.unlink()
            print(f"removed {p}")
    config_dir = home / ".config/thermalcanary"
    if config_dir.exists():
        shutil.rmtree(config_dir)
        print(f"removed {config_dir}")
    subprocess.run(["update-desktop-database",  # nosec B603 B607
                    str(home / ".local/share/applications")], capture_output=True)
    print("Done.")
