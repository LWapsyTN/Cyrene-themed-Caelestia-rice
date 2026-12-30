#!/usr/bin/python3
"""Switch the user-level Caelestia shell between Cyrene and stock profiles."""
from __future__ import annotations

import argparse
import copy
import fcntl
import json
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

APP_ID = "org.caelestia.ThemeSwitcher"
PROFILE_NAMES = ("cyrene", "stock")
PROFILE_TITLES = {"cyrene": "Cyrene rice", "stock": "Stock Caelestia"}
MODULE_NAMES = ("bar", "dashboard", "drawers", "launcher", "osd", "sidebar")
PACKAGE_ROOT = Path("/etc/xdg/quickshell/caelestia")


def xdg_path(env_name: str, fallback: Path) -> Path:
    value = os.environ.get(env_name)
    return Path(value).expanduser() if value else fallback


HOME = Path.home()
CONFIG_HOME = xdg_path("XDG_CONFIG_HOME", HOME / ".config")
DATA_HOME = xdg_path("XDG_DATA_HOME", HOME / ".local/share")
STATE_HOME = xdg_path("XDG_STATE_HOME", HOME / ".local/state")
CACHE_HOME = xdg_path("XDG_CACHE_HOME", HOME / ".cache")
QUICKSHELL_ROOT = CONFIG_HOME / "quickshell/caelestia"
CAELESTIA_CONFIG = CONFIG_HOME / "caelestia"
CAELESTIA_DATA = DATA_HOME / "caelestia"
CAELESTIA_STATE = STATE_HOME / "caelestia"
SWITCHER_DATA = CAELESTIA_DATA / "theme-switcher"
PROFILES_DIR = SWITCHER_DATA / "profiles"
BACKUPS_DIR = SWITCHER_DATA / "backups"
CURRENT_FILE = CAELESTIA_STATE / "theme-switcher/current.json"
LOCK_FILE = CAELESTIA_STATE / "theme-switcher/lock"
SHELL_JSON = CAELESTIA_CONFIG / "shell.json"
SCHEME_JSON = CAELESTIA_STATE / "scheme.json"
MULTIMEDIA_IMAGE_CACHE = CACHE_HOME / "caelestia/multimedia/image"

MANAGED_TARGETS: dict[str, Path] = {
    "components": QUICKSHELL_ROOT / "components",
    **{name: QUICKSHELL_ROOT / "modules" / name for name in MODULE_NAMES},
}


class SwitcherError(RuntimeError):
    pass


def source_root() -> Path:
    return Path(__file__).resolve().parents[2]


def profile_dir(name: str) -> Path:
    if name not in PROFILE_NAMES:
        raise SwitcherError(f"Unknown profile: {name}")
    return PROFILES_DIR / name


def read_json(path: Path, *, required: bool = True) -> dict[str, Any]:
    if not path.exists():
        if required:
            raise SwitcherError(f"Required file is missing: {path}")
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SwitcherError(f"Cannot read {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise SwitcherError(f"Expected a JSON object in {path}")
    return value


def atomic_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def path_present(path: Path) -> bool:
    return path.exists() or path.is_symlink()


def remove_path(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def copy_path(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if source.is_symlink():
        destination.symlink_to(os.readlink(source), target_is_directory=True)
    elif source.is_dir():
        shutil.copytree(source, destination, symlinks=True)
    elif source.is_file():
        shutil.copy2(source, destination)


def stage_copy(source: Path, destination: Path, *, ignore: Any = None) -> None:
    if not source.is_dir():
        raise SwitcherError(f"Profile directory is missing: {source}")
    temporary = destination.with_name(f".{destination.name}.stage-{uuid.uuid4().hex[:8]}")
    shutil.copytree(source, temporary, symlinks=True, ignore=ignore)
    remove_path(destination)
    os.replace(temporary, destination)


def stage_symlink(target: Path, destination: Path) -> None:
    if not target.exists():
        raise SwitcherError(f"Stock Caelestia package path is missing: {target}")
    temporary = destination.with_name(f".{destination.name}.stage-{uuid.uuid4().hex[:8]}")
    temporary.symlink_to(target, target_is_directory=True)
    remove_path(destination)
    os.replace(temporary, destination)


def current_profile() -> str | None:
    data = read_json(CURRENT_FILE, required=False)
    name = data.get("profile")
    return name if name in PROFILE_NAMES else None


def backup_current_state(label: str = "switch") -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup = BACKUPS_DIR / f"{stamp}-{label}"
    backup.mkdir(parents=True, exist_ok=False)
    manifest: dict[str, bool] = {"targets": {}, "files": {}}

    for key, path in MANAGED_TARGETS.items():
        present = path_present(path)
        manifest["targets"][key] = present
        if present:
            copy_path(path, backup / "quickshell" / key)

    for key, path in (("shell.json", SHELL_JSON), ("scheme.json", SCHEME_JSON), ("current.json", CURRENT_FILE)):
        present = path.is_file()
        manifest["files"][key] = present
        if present:
            copy_path(path, backup / "files" / key)

    atomic_json(backup / "manifest.json", manifest)
    return backup


def restore_backup(backup: Path) -> None:
    manifest = read_json(backup / "manifest.json")
    for key, destination in MANAGED_TARGETS.items():
        remove_path(destination)
        if manifest["targets"].get(key):
            copy_path(backup / "quickshell" / key, destination)

    file_targets = {
        "shell.json": SHELL_JSON,
        "scheme.json": SCHEME_JSON,
        "current.json": CURRENT_FILE,
    }
    for key, destination in file_targets.items():
        remove_path(destination)
        if manifest["files"].get(key):
            copy_path(backup / "files" / key, destination)


def write_current(name: str) -> None:
    atomic_json(CURRENT_FILE, {"profile": name, "updated": datetime.now().astimezone().isoformat(timespec="seconds")})


def copy_directory_contents(source: Path, destination: Path) -> None:
    if not source.is_dir():
        return
    temporary = destination.with_name(f".{destination.name}.capture-{uuid.uuid4().hex[:8]}")
    shutil.copytree(source, temporary, symlinks=True)
    remove_path(destination)
    os.replace(temporary, destination)


def capture_active_cyrene() -> None:
    destination = profile_dir("cyrene")
    for key, active_path in MANAGED_TARGETS.items():
        if active_path.is_dir() and not active_path.is_symlink():
            relative = Path("quickshell") / key
            copy_directory_contents(active_path, destination / relative)

    current_shell = read_json(SHELL_JSON, required=False)
    appearance = current_shell.get("appearance", {})
    services = current_shell.get("services", {})
    cyrene_settings = {
        "appearance": {
            "font": copy.deepcopy(appearance.get("font")),
            "transparency": {"enabled": bool(appearance.get("transparency", {}).get("enabled", False))},
        },
        "services": {"smartScheme": bool(services.get("smartScheme", False))},
    }
    atomic_json(destination / "caelestia/settings.json", cyrene_settings)
    if SCHEME_JSON.is_file():
        shutil.copy2(SCHEME_JSON, destination / "caelestia/scheme.json")

    for name in ("dashboard-images",):
        source = CAELESTIA_DATA / name
        if source.is_dir():
            copy_directory_contents(source, destination / "data" / name)
    artwork = CAELESTIA_DATA / "ui/edge-artwork.png"
    if artwork.is_file():
        target = destination / "data/ui/edge-artwork.png"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(artwork, target)


def merge_profile_settings(name: str) -> None:
    settings = read_json(profile_dir(name) / "caelestia/settings.json")
    shell = read_json(SHELL_JSON, required=False)
    appearance = shell.setdefault("appearance", {})
    source_appearance = settings.get("appearance", {})

    if "font" in source_appearance:
        font = source_appearance["font"]
        if font is None:
            appearance.pop("font", None)
        else:
            appearance["font"] = copy.deepcopy(font)

    if "transparency" in source_appearance:
        appearance.setdefault("transparency", {})["enabled"] = bool(source_appearance["transparency"].get("enabled", True))

    if "smartScheme" in settings.get("services", {}):
        shell.setdefault("services", {})["smartScheme"] = bool(settings["services"]["smartScheme"])

    atomic_json(SHELL_JSON, shell)


def install_profile_data(name: str) -> None:
    source = profile_dir(name) / "data"
    if not source.exists():
        return
    for relative in (Path("dashboard-images"), Path("ui/edge-artwork.png")):
        src = source / relative
        dst = CAELESTIA_DATA / relative
        if src.is_dir():
            copy_directory_contents(src, dst)
        elif src.is_file():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)


def reload_shell() -> bool:
    stream = None
    try:
        CAELESTIA_STATE.mkdir(parents=True, exist_ok=True)
        log = SWITCHER_DATA / "reload.log"
        SWITCHER_DATA.mkdir(parents=True, exist_ok=True)
        stream = log.open("ab")
        if MULTIMEDIA_IMAGE_CACHE.is_symlink():
            stream.write(f"Refusing to clear symlinked image cache: {MULTIMEDIA_IMAGE_CACHE}\n".encode())
            return False
        if MULTIMEDIA_IMAGE_CACHE.is_dir():
            for cached_item in MULTIMEDIA_IMAGE_CACHE.iterdir():
                remove_path(cached_item)
        try:
            subprocess.run(
                ["caelestia", "shell", "-k"],
                stdin=subprocess.DEVNULL,
                stdout=stream,
                stderr=subprocess.STDOUT,
                timeout=20,
                check=False,
            )
        except FileNotFoundError:
            stream.write(b"Could not find `caelestia` to stop the current shell.\n")
        except subprocess.TimeoutExpired:
            stream.write(b"Timed out while stopping the current Caelestia shell.\n")
            return False
        subprocess.Popen(
            ["qs", "-c", "caelestia", "-n", "-d"],
            stdin=subprocess.DEVNULL,
            stdout=stream,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            close_fds=True,
        )
        return True
    except (OSError, FileNotFoundError):
        return False
    finally:
        if stream is not None:
            stream.close()


def apply_profile(name: str, *, reload: bool = True) -> tuple[str, Path | None]:
    if name not in PROFILE_NAMES:
        raise SwitcherError(f"Choose one of: {', '.join(PROFILE_NAMES)}")
    target_profile = profile_dir(name)
    if not (target_profile / "caelestia/settings.json").is_file():
        raise SwitcherError(f"Profile data is not installed. Run `caelestia-theme install` first.")
    scheme_source = target_profile / "caelestia/scheme.json"
    if not scheme_source.is_file():
        raise SwitcherError(f"Profile scheme is missing: {scheme_source}")
    for name_path in MANAGED_TARGETS:
        if name == "cyrene" and not (target_profile / "quickshell" / name_path).is_dir():
            raise SwitcherError(f"Cyrene QML profile is incomplete: {name_path}")

    existing = current_profile()
    if existing == name:
        return f"Already using {PROFILE_TITLES[name]}.", None

    backup = backup_current_state(f"before-{name}")
    try:
        if existing == "cyrene":
            capture_active_cyrene()

        for key, active_path in MANAGED_TARGETS.items():
            if name == "stock":
                stock_target = PACKAGE_ROOT / ("components" if key == "components" else f"modules/{key}")
                stage_symlink(stock_target, active_path)
            else:
                stage_copy(target_profile / "quickshell" / key, active_path)

        merge_profile_settings(name)
        scheme = read_json(scheme_source)
        atomic_json(SCHEME_JSON, scheme)
        if name == "cyrene":
            install_profile_data(name)
        write_current(name)
    except Exception as exc:
        try:
            restore_backup(backup)
        except Exception as restore_exc:
            raise SwitcherError(f"Switch failed ({exc}); rollback also failed ({restore_exc}). Backup: {backup}") from exc
        raise SwitcherError(f"Switch failed and was rolled back: {exc}. Backup: {backup}") from exc

    reloaded = reload_shell() if reload else False
    message = f"Switched to {PROFILE_TITLES[name]}."
    if reload and not reloaded:
        message += " Files are updated; run `caelestia shell -r` to reload the shell."
    return message, backup


def detect_initial_profile() -> str:
    current_settings = read_json(SHELL_JSON, required=False)
    appearance = current_settings.get("appearance", {})
    if appearance.get("transparency", {}).get("enabled") is False:
        return "cyrene"
    if current_settings.get("services", {}).get("smartScheme") is False:
        return "cyrene"
    for key, path in MANAGED_TARGETS.items():
        if path.is_dir() and not path.is_symlink():
            package = PACKAGE_ROOT / ("components" if key == "components" else f"modules/{key}")
            # The customized user layer is a real directory; stock layers are package symlinks.
            if not package.exists() or path.resolve() != package.resolve():
                return "cyrene"
    return "stock"


def copy_profiles_from_source(source: Path) -> Path | None:
    source_profiles = source / "profiles"
    if not source_profiles.is_dir():
        raise SwitcherError(f"Theme profiles are missing from {source}")
    PROFILES_DIR.mkdir(parents=True, exist_ok=True)
    update_backup: Path | None = None
    for name in PROFILE_NAMES:
        src = source_profiles / name
        dst = PROFILES_DIR / name
        if not src.is_dir():
            raise SwitcherError(f"Missing profile directory: {src}")
        if dst.exists() or dst.is_symlink():
            if update_backup is None:
                stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
                update_backup = BACKUPS_DIR / f"{stamp}-before-profile-update"
                update_backup.mkdir(parents=True, exist_ok=False)
            copy_path(dst, update_backup / "profiles" / name)
        stage_copy(src, dst, ignore=shutil.ignore_patterns("*.bak-*"))
    return update_backup


def install_app(source: Path) -> str:
    source = source.resolve()
    profile_backup = copy_profiles_from_source(source)
    binary_dir = HOME / ".local/bin"
    applications_dir = DATA_HOME / "applications"
    binary_dir.mkdir(parents=True, exist_ok=True)
    applications_dir.mkdir(parents=True, exist_ok=True)

    source_script = source / "tools/theme-switcher/caelestia_theme.py"
    installed_script = binary_dir / "caelestia-theme"
    if not source_script.is_file():
        raise SwitcherError(f"CLI source is missing: {source_script}")
    shutil.copy2(source_script, installed_script)
    installed_script.chmod(0o755)

    desktop = applications_dir / "caelestia-theme-switcher.desktop"
    desktop.write_text(
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Caelestia Theme Switcher\n"
        "Comment=Switch between Cyrene and stock Caelestia appearances\n"
        f"Exec={installed_script} gui\n"
        f"TryExec={installed_script}\n"
        "Icon=preferences-desktop-theme\n"
        "Terminal=false\n"
        "Categories=Settings;DesktopSettings;\n",
        encoding="utf-8",
    )
    desktop.chmod(0o644)

    if not CURRENT_FILE.exists():
        initial = detect_initial_profile()
        backup = backup_current_state("pre-switcher-install")
        if initial == "cyrene":
            capture_active_cyrene()
        write_current(initial)
        state_note = f"Detected current profile: {PROFILE_TITLES[initial]} (snapshot: {backup})"
    else:
        state_note = f"Current profile: {PROFILE_TITLES[current_profile() or 'cyrene']}"

    update_note = f" Previous installed profiles backed up at {profile_backup}." if profile_backup else ""
    return f"Installed CLI at {installed_script} and GUI app at {desktop}. {state_note}.{update_note}"


def cli_status() -> int:
    current = current_profile()
    if current:
        print(f"Current profile: {PROFILE_TITLES[current]} ({current})")
    else:
        print("Theme switcher is not initialized. Run `caelestia-theme install` from the rice project.")
        return 1
    print("Available profiles: cyrene, stock")
    print("Scope: Caelestia desktop shell; SDDM greeter is unchanged.")
    return 0


def cli_list() -> None:
    current = current_profile()
    for name in PROFILE_NAMES:
        marker = " (current)" if name == current else ""
        print(f"{name}\t{PROFILE_TITLES[name]}{marker}")


def run_gui() -> int:
    try:
        import gi
        gi.require_version("Gtk", "4.0")
        from gi.repository import Gdk, Gio, Gtk
    except (ImportError, ValueError) as exc:
        raise SwitcherError(f"GTK 4 Python bindings are required for the app: {exc}") from exc

    css = Gtk.CssProvider()
    css.load_from_data(b"""
        window { background: #160f17; color: #fff3fa; }
        .switcher-card { background: #211720; border: 1px solid #6f556b; border-radius: 16px; padding: 16px; }
        .switcher-title { color: #fff3fa; font-weight: 700; font-size: 18px; }
        .switcher-description { color: #e3cedc; }
        .switcher-status { color: #d6afc4; }
    """)
    display = Gdk.Display.get_default()
    if display:
        Gtk.StyleContext.add_provider_for_display(display, css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    class ThemeApplication(Gtk.Application):
        def __init__(self) -> None:
            super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
            self.window: Gtk.ApplicationWindow | None = None
            self.status_label: Gtk.Label | None = None
            self.buttons: dict[str, Gtk.Button] = {}

        def do_activate(self) -> None:
            if self.window:
                self.window.present()
                return
            window = Gtk.ApplicationWindow(application=self)
            window.set_title("Caelestia Theme Switcher")
            window.set_default_size(500, 440)
            window.set_resizable(False)

            outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
            outer.set_margin_top(24)
            outer.set_margin_bottom(24)
            outer.set_margin_start(24)
            outer.set_margin_end(24)

            heading = Gtk.Label(label="Choose your Caelestia look")
            heading.add_css_class("title-1")
            heading.set_xalign(0)
            outer.append(heading)

            status = Gtk.Label()
            status.add_css_class("switcher-status")
            status.set_xalign(0)
            outer.append(status)
            self.status_label = status

            descriptions = {
                "cyrene": "Plum and rose styling, dashboard artwork, edge artwork, and Cormorant typography.",
                "stock": "Packaged Caelestia QML, default font and palette behavior, with your other shell preferences kept.",
            }
            for name in PROFILE_NAMES:
                card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
                card.add_css_class("switcher-card")
                details = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
                details.set_hexpand(True)
                title = Gtk.Label(label=PROFILE_TITLES[name])
                title.add_css_class("switcher-title")
                title.set_xalign(0)
                description = Gtk.Label(label=descriptions[name])
                description.add_css_class("switcher-description")
                description.set_xalign(0)
                description.set_wrap(True)
                description.set_max_width_chars(38)
                details.append(title)
                details.append(description)
                card.append(details)

                button = Gtk.Button(label="Use")
                button.set_valign(Gtk.Align.CENTER)
                button.connect("clicked", self.on_select, name)
                self.buttons[name] = button
                card.append(button)
                outer.append(card)

            footnote = Gtk.Label(label="This switches the Caelestia desktop shell. The SDDM login greeter stays unchanged.")
            footnote.add_css_class("dim-label")
            footnote.set_xalign(0)
            footnote.set_wrap(True)
            outer.append(footnote)

            window.set_child(outer)
            self.window = window
            self.update_state()
            window.present()

        def update_state(self) -> None:
            active = current_profile()
            if self.status_label:
                if active:
                    self.status_label.set_text(f"Current: {PROFILE_TITLES[active]}")
                else:
                    self.status_label.set_text("Not initialized. Run `caelestia-theme install` first.")
            for name, button in self.buttons.items():
                is_current = name == active
                button.set_label("Current" if is_current else "Use")
                button.set_sensitive(not is_current)

        def on_select(self, _button: Gtk.Button, name: str) -> None:
            try:
                message, _backup = apply_profile(name)
                if self.status_label:
                    self.status_label.set_text(message)
            except Exception as exc:
                if self.status_label:
                    self.status_label.set_text(str(exc))
            self.update_state()

    app = ThemeApplication()
    return app.run(sys.argv[:1])


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="caelestia-theme", description="Switch Caelestia between Cyrene rice and stock settings.")
    parser.add_argument("--version", action="version", version="caelestia-theme 1.0")
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("status", help="show the active profile")
    commands.add_parser("list", help="list available profiles")
    switch = commands.add_parser("switch", aliases=["use"], help="switch between cyrene and stock")
    switch.add_argument("profile", choices=PROFILE_NAMES)
    switch.add_argument("--no-reload", action="store_true", help="write profile files without reloading Quickshell")
    commands.add_parser("gui", help="open the theme switcher app")
    install = commands.add_parser("install", help="install the CLI, desktop app, and profiles")
    install.add_argument("--source", type=Path, required=True, help="rice project directory containing profiles/")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "status":
            return cli_status()
        if args.command == "list":
            cli_list()
            return 0
        if args.command in ("switch", "use"):
            LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
            with LOCK_FILE.open("a+") as lock:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
                message, backup = apply_profile(args.profile, reload=not args.no_reload)
            if backup:
                message += f" Backup saved at {backup}."
            print(message)
            return 0
        if args.command == "gui":
            return run_gui()
        if args.command == "install":
            print(install_app(args.source))
            print("Run `caelestia-theme status`, `caelestia-theme switch stock`, or `caelestia-theme gui`.")
            return 0
    except (SwitcherError, OSError) as exc:
        print(f"caelestia-theme: {exc}", file=sys.stderr)
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
