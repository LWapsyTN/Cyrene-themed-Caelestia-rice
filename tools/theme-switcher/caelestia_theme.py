#!/usr/bin/python3
"""Switch the user-level Caelestia shell between Cyrene and stock profiles."""
from __future__ import annotations

import argparse
import copy
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

APP_ID = "org.caelestia.ThemeSwitcher"
PROFILE_NAMES = ("cyrene", "stock")
PROFILE_TITLES = {"cyrene": "Cyrene rice", "stock": "Stock Caelestia", "original": "Your original setup"}
MODULE_NAMES = ("bar", "dashboard", "drawers", "launcher", "osd", "sidebar")
PACKAGE_ROOT = Path("/etc/xdg/quickshell/caelestia")
THEME_BUNDLE_FORMAT = "caelestia-theme"
THEME_BUNDLE_VERSION = 1
THEME_IMAGE_FILES = tuple(f"dashboard-images/image-{number}.png" for number in range(2, 8)) + ("ui/edge-artwork.png",)
THEME_PALETTE_KEYS = ("primary", "secondary", "tertiary", "background", "surface", "onSurface")
MAX_THEME_BUNDLE_SIZE = 200 * 1024 * 1024
PREVIEW_SERVICE_NAME = "caelestia-theme-preview-restore.service"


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
PREVIEW_FILE = CAELESTIA_STATE / "theme-switcher/preview.json"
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


def profile_qml_path(profile: Path, key: str) -> Path:
    relative = Path("components") if key == "components" else Path("modules") / key
    return profile / "quickshell" / relative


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
    return name if name in (*PROFILE_NAMES, "original") else None


def backup_current_state(label: str = "switch") -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup = BACKUPS_DIR / f"{stamp}-{label}"
    backup.mkdir(parents=True, exist_ok=False)
    manifest: dict[str, Any] = {"targets": {}, "files": {}, "data": {}}

    for key, path in MANAGED_TARGETS.items():
        present = path_present(path)
        manifest["targets"][key] = present
        if present:
            copy_path(path, backup / "quickshell" / key)

    for key, path in (("shell.json", SHELL_JSON), ("scheme.json", SCHEME_JSON), ("current.json", CURRENT_FILE), ("preview.json", PREVIEW_FILE)):
        present = path.is_file()
        manifest["files"][key] = present
        if present:
            copy_path(path, backup / "files" / key)

    for key, path in (("dashboard-images", CAELESTIA_DATA / "dashboard-images"), ("edge-artwork.png", CAELESTIA_DATA / "ui/edge-artwork.png")):
        present = path_present(path)
        manifest["data"][key] = present
        if present:
            copy_path(path, backup / "data" / key)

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
        "preview.json": PREVIEW_FILE,
    }
    for key, destination in file_targets.items():
        remove_path(destination)
        if manifest["files"].get(key):
            copy_path(backup / "files" / key, destination)

    if "data" in manifest:
        for key, destination in (("dashboard-images", CAELESTIA_DATA / "dashboard-images"), ("edge-artwork.png", CAELESTIA_DATA / "ui/edge-artwork.png")):
            remove_path(destination)
            if manifest["data"].get(key):
                copy_path(backup / "data" / key, destination)


def write_current(name: str, *, original_backup: Path | None = None, original_profile: str | None = None) -> None:
    data = read_json(CURRENT_FILE, required=False)
    data["profile"] = name
    data["updated"] = datetime.now().astimezone().isoformat(timespec="seconds")
    if original_backup is not None:
        data["original_backup"] = str(original_backup)
    if original_profile is not None:
        data["original_profile"] = original_profile
    atomic_json(CURRENT_FILE, data)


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
            relative = profile_qml_path(destination, key).relative_to(destination)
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


def apply_cyrene_profile_files() -> None:
    cyrene = profile_dir("cyrene")
    for key, active_path in MANAGED_TARGETS.items():
        stage_copy(profile_qml_path(cyrene, key), active_path)
    merge_profile_settings("cyrene")
    atomic_json(SCHEME_JSON, read_json(cyrene / "caelestia/scheme.json"))
    install_profile_data("cyrene")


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


def valid_backup_path(raw_path: Any) -> Path | None:
    if not isinstance(raw_path, str) or not raw_path:
        return None
    try:
        backup = Path(raw_path).expanduser().resolve(strict=True)
        root = BACKUPS_DIR.resolve(strict=True)
        if os.path.commonpath((str(root), str(backup))) != str(root):
            return None
    except (OSError, ValueError):
        return None
    return backup if (backup / "manifest.json").is_file() else None


def original_setup_backup() -> Path | None:
    return valid_backup_path(read_json(CURRENT_FILE, required=False).get("original_backup"))


def temporary_preview_backup() -> Path | None:
    return valid_backup_path(read_json(PREVIEW_FILE, required=False).get("backup"))


def restore_temporary_preview() -> str:
    preview_backup = temporary_preview_backup()
    if preview_backup is None:
        return "No temporary Cyrene preview is active."
    safety_backup = backup_current_state("before-preview-restore")
    try:
        restore_backup(preview_backup)
    except Exception as exc:
        try:
            restore_backup(safety_backup)
        except Exception as restore_exc:
            raise SwitcherError(f"Preview restore failed ({exc}); safety restore also failed ({restore_exc}). Backup: {safety_backup}") from exc
        raise SwitcherError(f"Could not end the preview. Current state was restored from {safety_backup}: {exc}") from exc
    if reload_shell():
        return f"Ended the temporary preview. Restored the previous setup; safety backup: {safety_backup}."
    return f"Ended the temporary preview and restored the previous setup; safety backup: {safety_backup}. Reload Caelestia to apply it."


def restore_original_setup() -> str:
    baseline = original_setup_backup()
    if baseline is None:
        raise SwitcherError("No original setup backup is recorded. Reinstall the app to create one.")
    safety_backup = backup_current_state("before-restore-original")
    state = read_json(CURRENT_FILE, required=False)
    try:
        restore_backup(baseline)
        detected = state.get("original_profile")
        if detected not in PROFILE_NAMES:
            detected = detect_initial_profile()
        write_current("original", original_backup=baseline, original_profile=detected)
        remove_path(PREVIEW_FILE)
    except Exception as exc:
        try:
            restore_backup(safety_backup)
        except Exception as restore_exc:
            raise SwitcherError(f"Original restore failed ({exc}); safety restore also failed ({restore_exc}). Backup: {safety_backup}") from exc
        raise SwitcherError(f"Could not restore the original setup. Current state was restored from {safety_backup}: {exc}") from exc
    if reload_shell():
        return f"Restored your original setup. Current state was backed up at {safety_backup}."
    return f"Restored your original setup. Current state was backed up at {safety_backup}. Reload Caelestia to apply it."


def apply_profile(name: str, *, reload: bool = True, preview: bool = False) -> tuple[str, Path | None]:
    if name not in PROFILE_NAMES:
        raise SwitcherError(f"Choose one of: {', '.join(PROFILE_NAMES)}")
    target_profile = profile_dir(name)
    if not (target_profile / "caelestia/settings.json").is_file():
        raise SwitcherError(f"Profile data is not installed. Run `caelestia-theme install` first.")
    scheme_source = target_profile / "caelestia/scheme.json"
    if not scheme_source.is_file():
        raise SwitcherError(f"Profile scheme is missing: {scheme_source}")
    for name_path in MANAGED_TARGETS:
        if name == "cyrene" and not profile_qml_path(target_profile, name_path).is_dir():
            raise SwitcherError(f"Cyrene QML profile is incomplete: {name_path}")

    existing = current_profile()
    if existing == name:
        if name == "cyrene" and not preview and temporary_preview_backup() is not None:
            backup = backup_current_state("before-keep-preview")
            remove_path(PREVIEW_FILE)
            return "Kept Cyrene as the active theme. It will no longer auto-restore at next login.", backup
        if name == "cyrene" and preview and temporary_preview_backup() is not None:
            return "The temporary Cyrene preview is already active.", None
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
                stage_copy(profile_qml_path(target_profile, key), active_path)

        merge_profile_settings(name)
        scheme = read_json(scheme_source)
        atomic_json(SCHEME_JSON, scheme)
        if name == "cyrene":
            install_profile_data(name)
        write_current(name)
        if preview and name == "cyrene":
            atomic_json(PREVIEW_FILE, {"backup": str(backup), "created": datetime.now().astimezone().isoformat(timespec="seconds")})
        else:
            remove_path(PREVIEW_FILE)
    except Exception as exc:
        try:
            restore_backup(backup)
        except Exception as restore_exc:
            raise SwitcherError(f"Switch failed ({exc}); rollback also failed ({restore_exc}). Backup: {backup}") from exc
        raise SwitcherError(f"Switch failed and was rolled back: {exc}. Backup: {backup}") from exc

    reloaded = reload_shell() if reload else False
    message = f"Temporary preview of {PROFILE_TITLES[name]} is active; it will restore the previous setup at next login." if preview else f"Switched to {PROFILE_TITLES[name]}."
    if reload and not reloaded:
        message += " Files are updated; reload with `caelestia shell -k` followed by `qs -c caelestia -n -d`."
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


def capture_cyrene_overrides(profile: Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, float], dict[str, bytes]]:
    scheme = read_json(profile / "caelestia/scheme.json")
    settings = read_json(profile / "caelestia/settings.json")
    defaults = {
        "dashboard_image_opacity": 0.65,
        "edge_artwork_opacity": 0.94,
        "edge_artwork_focused_opacity": 0.16,
    }
    locations = {
        "dashboard_image_opacity": ("components/StyledRect.qml", "backgroundImageOpacity"),
        "edge_artwork_opacity": ("modules/drawers/ContentWindow.qml", "edgeArtworkOpacity"),
        "edge_artwork_focused_opacity": ("modules/drawers/ContentWindow.qml", "edgeArtworkFocusedOpacity"),
    }
    appearance = {}
    for key, (relative, property_name) in locations.items():
        try:
            appearance[key] = qml_real(profile / "quickshell" / relative, property_name)
        except SwitcherError:
            appearance[key] = defaults[key]
    images = {}
    for name in THEME_IMAGE_FILES:
        path = profile / "data" / name
        if path.is_file():
            images[name] = path.read_bytes()
    return scheme, settings, appearance, images


def apply_cyrene_overrides(profile: Path, overrides: tuple[dict[str, Any], dict[str, Any], dict[str, float], dict[str, bytes]]) -> None:
    scheme, settings, appearance, images = overrides
    atomic_json(profile / "caelestia/scheme.json", scheme)
    atomic_json(profile / "caelestia/settings.json", settings)
    set_qml_real(profile / "quickshell/components/StyledRect.qml", "backgroundImageOpacity", appearance["dashboard_image_opacity"])
    drawers = profile / "quickshell/modules/drawers/ContentWindow.qml"
    set_qml_real(drawers, "edgeArtworkOpacity", appearance["edge_artwork_opacity"])
    set_qml_real(drawers, "edgeArtworkFocusedOpacity", appearance["edge_artwork_focused_opacity"])
    for name, content in images.items():
        atomic_bytes(profile / "data" / name, content)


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
        overrides = None
        if dst.exists() or dst.is_symlink():
            if update_backup is None:
                stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
                update_backup = BACKUPS_DIR / f"{stamp}-before-profile-update"
                update_backup.mkdir(parents=True, exist_ok=False)
            copy_path(dst, update_backup / "profiles" / name)
            if name == "cyrene" and dst.is_dir() and not dst.is_symlink():
                overrides = capture_cyrene_overrides(dst)
        stage_copy(src, dst, ignore=shutil.ignore_patterns("*.bak-*"))
        if overrides:
            apply_cyrene_overrides(dst, overrides)
    return update_backup


def install_app(source: Path) -> str:
    source = source.resolve()
    source_script = source / "tools/theme-switcher/caelestia_theme.py"
    if not source_script.is_file():
        raise SwitcherError(f"CLI source is missing: {source_script}")
    install_preview_restore_service(source)
    original_backup = original_setup_backup()
    if original_backup is None:
        original_backup = backup_current_state("original-setup")
    active_cyrene = current_profile() == "cyrene"
    if active_cyrene:
        capture_active_cyrene()
    profile_backup = copy_profiles_from_source(source)
    binary_dir = HOME / ".local/bin"
    applications_dir = DATA_HOME / "applications"
    binary_dir.mkdir(parents=True, exist_ok=True)
    applications_dir.mkdir(parents=True, exist_ok=True)

    installed_script = binary_dir / "caelestia-theme"
    desktop = applications_dir / "caelestia-theme-switcher.desktop"
    app_backup = None
    if installed_script.is_file() or desktop.is_file():
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        app_backup = BACKUPS_DIR / f"{stamp}-before-app-binary-update"
        app_backup.mkdir(parents=True, exist_ok=False)
        for existing, backup_name in ((installed_script, "caelestia-theme"), (desktop, "caelestia-theme-switcher.desktop")):
            if existing.is_file():
                shutil.copy2(existing, app_backup / backup_name)
    shutil.copy2(source_script, installed_script)
    installed_script.chmod(0o755)

    desktop.write_text(
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Caelestia Theme Switcher\n"
        "Comment=Switch and customize Caelestia themes\n"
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
        write_current("original", original_backup=original_backup, original_profile=initial)
        state_note = f"Detected original setup: {PROFILE_TITLES[initial]} (restore point: {original_backup})"
    else:
        current = current_profile() or "original"
        original_profile = read_json(CURRENT_FILE, required=False).get("original_profile")
        if original_profile not in PROFILE_NAMES:
            original_profile = detect_initial_profile()
        write_current(current, original_backup=original_backup, original_profile=original_profile)
        state_note = f"Current profile: {PROFILE_TITLES[current]} (restore point: {original_backup})"

    update_note = f" Previous installed profiles backed up at {profile_backup}." if profile_backup else ""
    if app_backup:
        update_note += f" Previous CLI and launcher files backed up at {app_backup}."
    active_note = ""
    if active_cyrene:
        active_backup = backup_current_state("before-app-update")
        try:
            apply_cyrene_profile_files()
        except Exception as exc:
            try:
                restore_backup(active_backup)
            except Exception as restore_exc:
                raise SwitcherError(f"App files were installed ({exc}); active shell rollback failed ({restore_exc}). Backup: {active_backup}") from exc
            raise SwitcherError(f"App files were installed, but active Cyrene update was rolled back: {exc}. Backup: {active_backup}") from exc
        if reload_shell():
            active_note = " Active Cyrene files were updated, the image cache was refreshed, and Quickshell restarted."
        else:
            active_note = " Active Cyrene files were updated; Quickshell could not be restarted automatically."
    return f"Installed CLI at {installed_script} and GUI app at {desktop}. {state_note}.{update_note}{active_note}"


def install_preview_restore_service(source: Path) -> Path:
    unit_source = source / "tools/theme-switcher" / PREVIEW_SERVICE_NAME
    if not unit_source.is_file():
        raise SwitcherError(f"Temporary preview restore unit is missing: {unit_source}")
    unit_directory = CONFIG_HOME / "systemd/user"
    unit_directory.mkdir(parents=True, exist_ok=True)
    unit_path = unit_directory / PREVIEW_SERVICE_NAME
    shutil.copy2(unit_source, unit_path)
    try:
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=True, timeout=20, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        subprocess.run(["systemctl", "--user", "enable", PREVIEW_SERVICE_NAME], check=True, timeout=20, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    except (OSError, subprocess.SubprocessError) as exc:
        raise SwitcherError(f"Could not enable automatic preview restore at next login: {exc}") from exc
    return unit_path


def cli_status() -> int:
    current = current_profile()
    if current:
        print(f"Current profile: {PROFILE_TITLES[current]} ({current})")
    else:
        print("Theme switcher is not initialized. Run `caelestia-theme install` from the rice project.")
        return 1
    print("Available profiles: cyrene, stock")
    if temporary_preview_backup():
        print("Temporary Cyrene preview: active; restores at next login")
    print(f"Original setup restore point: {'available' if original_setup_backup() else 'missing'}")
    print("Scope: Caelestia desktop shell; SDDM greeter is unchanged.")
    return 0


def cli_list() -> None:
    current = current_profile()
    for name in PROFILE_NAMES:
        marker = " (current)" if name == current else ""
        print(f"{name}\t{PROFILE_TITLES[name]}{marker}")


def atomic_bytes(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def atomic_text(path: Path, content: str) -> None:
    atomic_bytes(path, content.encode("utf-8"))


def qml_real(path: Path, property_name: str) -> float:
    if not path.is_file():
        raise SwitcherError(f"Missing QML appearance setting: {path}")
    match = re.search(rf"^\s*(?:readonly\s+)?property\s+real\s+{re.escape(property_name)}:\s*([0-9]+(?:\.[0-9]+)?)", path.read_text(encoding="utf-8"), re.MULTILINE)
    if not match:
        raise SwitcherError(f"Could not read {property_name} from {path}")
    return float(match.group(1))


def set_qml_real(path: Path, property_name: str, value: float) -> None:
    source = path.read_text(encoding="utf-8")
    pattern = rf"(^\s*(?:readonly\s+)?property\s+real\s+{re.escape(property_name)}:\s*)([0-9]+(?:\.[0-9]+)?)"
    updated, count = re.subn(pattern, lambda match: f"{match.group(1)}{value:.2f}", source, count=1, flags=re.MULTILINE)
    if count != 1:
        raise SwitcherError(f"Could not update {property_name} in {path}")
    atomic_text(path, updated)


def cyrene_appearance_values() -> dict[str, float]:
    cyrene = profile_dir("cyrene")
    return {
        "dashboard_image_opacity": qml_real(cyrene / "quickshell/components/StyledRect.qml", "backgroundImageOpacity"),
        "edge_artwork_opacity": qml_real(cyrene / "quickshell/modules/drawers/ContentWindow.qml", "edgeArtworkOpacity"),
        "edge_artwork_focused_opacity": qml_real(cyrene / "quickshell/modules/drawers/ContentWindow.qml", "edgeArtworkFocusedOpacity"),
    }


def validate_customization(scheme: dict[str, Any], settings: dict[str, Any], appearance: dict[str, Any], images: dict[str, bytes]) -> None:
    if not isinstance(scheme, dict) or not isinstance(settings, dict) or not isinstance(appearance, dict):
        raise SwitcherError("Theme palette, settings, and appearance must be JSON objects")
    colours = scheme.get("colours")
    if not isinstance(colours, dict):
        raise SwitcherError("Theme scheme must contain a colours object")
    for key in THEME_PALETTE_KEYS:
        value = colours.get(key)
        if not isinstance(value, str) or not re.fullmatch(r"#?[0-9a-fA-F]{6}", value):
            raise SwitcherError(f"Palette colour {key} must be a six-digit hex value")
    appearance_settings = settings.get("appearance")
    font = appearance_settings.get("font") if isinstance(appearance_settings, dict) else None
    if not isinstance(font, dict):
        raise SwitcherError("Theme settings must contain appearance.font")
    font_body = font.get("body")
    if not isinstance(font_body, dict) or not isinstance(font_body.get("family"), str) or not font_body["family"].strip():
        raise SwitcherError("Theme settings must provide a body font family")
    required_appearance = {"dashboard_image_opacity", "edge_artwork_opacity", "edge_artwork_focused_opacity"}
    if set(appearance) != required_appearance:
        raise SwitcherError("Theme appearance must provide dashboard and both corner-art opacity values")
    for key, value in appearance.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0.0 <= float(value) <= 1.0:
            raise SwitcherError(f"{key} must be between 0 and 1")
    for name, content in images.items():
        if name not in THEME_IMAGE_FILES:
            raise SwitcherError(f"Unsupported theme image: {name}")
        if len(content) > 32 * 1024 * 1024 or len(content) < 24 or not content.startswith(b"\x89PNG\r\n\x1a\n"):
            raise SwitcherError(f"{name} must be a PNG image under 32 MiB")
        width = int.from_bytes(content[16:20], "big")
        height = int.from_bytes(content[20:24], "big")
        if not 0 < width <= 16000 or not 0 < height <= 16000:
            raise SwitcherError(f"{name} has invalid or oversized image dimensions")


def backup_cyrene_profile(label: str) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup = BACKUPS_DIR / f"{stamp}-{label}"
    backup.mkdir(parents=True, exist_ok=False)
    shutil.copytree(profile_dir("cyrene"), backup / "profile", symlinks=True)
    return backup


def apply_cyrene_customization(
    scheme: dict[str, Any],
    settings: dict[str, Any],
    appearance: dict[str, Any],
    images: dict[str, bytes] | None = None,
) -> str:
    LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOCK_FILE.open("a+") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        return _apply_cyrene_customization_unlocked(scheme, settings, appearance, images)


def _apply_cyrene_customization_unlocked(
    scheme: dict[str, Any],
    settings: dict[str, Any],
    appearance: dict[str, Any],
    images: dict[str, bytes] | None = None,
) -> str:
    images = images or {}
    validate_customization(scheme, settings, appearance, images)
    cyrene = profile_dir("cyrene")
    profile_backup = backup_cyrene_profile("before-customization")
    active_backup = backup_current_state("before-customization") if current_profile() == "cyrene" else None
    try:
        atomic_json(cyrene / "caelestia/scheme.json", scheme)
        atomic_json(cyrene / "caelestia/settings.json", settings)
        set_qml_real(cyrene / "quickshell/components/StyledRect.qml", "backgroundImageOpacity", float(appearance["dashboard_image_opacity"]))
        drawers = cyrene / "quickshell/modules/drawers/ContentWindow.qml"
        set_qml_real(drawers, "edgeArtworkOpacity", float(appearance["edge_artwork_opacity"]))
        set_qml_real(drawers, "edgeArtworkFocusedOpacity", float(appearance["edge_artwork_focused_opacity"]))
        for name, content in images.items():
            atomic_bytes(cyrene / "data" / name, content)

        if active_backup:
            apply_cyrene_profile_files()
    except Exception as exc:
        try:
            remove_path(cyrene)
            copy_path(profile_backup / "profile", cyrene)
            if active_backup:
                restore_backup(active_backup)
        except Exception as restore_exc:
            raise SwitcherError(f"Customization failed ({exc}); rollback also failed ({restore_exc}). Backup: {profile_backup}") from exc
        raise SwitcherError(f"Customization failed and was rolled back. Backup: {profile_backup}. {exc}") from exc

    if not active_backup:
        return f"Saved customization to Cyrene. Backup: {profile_backup}. Switch to Cyrene to apply it."
    if reload_shell():
        return f"Applied customization to Cyrene. Backup: {profile_backup}."
    return f"Saved customization to Cyrene. Backup: {profile_backup}. Reload Caelestia to apply it."


def theme_bundle_entries() -> dict[str, bytes]:
    cyrene = profile_dir("cyrene")
    manifest = {
        "format": THEME_BUNDLE_FORMAT,
        "version": THEME_BUNDLE_VERSION,
        "name": PROFILE_TITLES["cyrene"],
        "description": "Caelestia appearance settings, palette, dashboard images, and corner artwork.",
    }
    entries = {
        "manifest.json": (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
        "caelestia/scheme.json": (json.dumps(read_json(cyrene / "caelestia/scheme.json"), indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
        "caelestia/settings.json": (json.dumps(read_json(cyrene / "caelestia/settings.json"), indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
        "appearance.json": (json.dumps(cyrene_appearance_values(), indent=2) + "\n").encode("utf-8"),
    }
    for name in THEME_IMAGE_FILES:
        image = cyrene / "data" / name
        if not image.is_file():
            raise SwitcherError(f"Missing Cyrene image asset: {image}")
        entries[f"assets/{name}"] = image.read_bytes()
    return entries


def export_theme_bundle(destination: Path) -> Path:
    if destination.suffix.lower() != ".zip":
        destination = destination.with_suffix(".zip")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            for name, content in theme_bundle_entries().items():
                archive.writestr(name, content)
        os.replace(temporary, destination)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return destination


def read_theme_bundle(source: Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, bytes]]:
    if source.stat().st_size > MAX_THEME_BUNDLE_SIZE or not zipfile.is_zipfile(source):
        raise SwitcherError("Choose a valid Caelestia theme ZIP under 200 MiB")
    expected = {
        "manifest.json", "caelestia/scheme.json", "caelestia/settings.json", "appearance.json",
        *(f"assets/{name}" for name in THEME_IMAGE_FILES),
    }
    try:
        with zipfile.ZipFile(source) as archive:
            files = archive.infolist()
            names = [item.filename for item in files]
            if len(names) != len(set(names)) or set(names) != expected:
                raise SwitcherError("Theme ZIP must contain exactly a manifest, settings, palette, appearance values, and seven PNG assets")
            total_size = sum(item.file_size for item in files)
            if total_size > MAX_THEME_BUNDLE_SIZE:
                raise SwitcherError("Theme ZIP expands beyond the 200 MiB limit")
            for item in files:
                mode = (item.external_attr >> 16) & 0o170000
                if mode == 0o120000 or item.file_size > 64 * 1024 * 1024:
                    raise SwitcherError("Theme ZIP contains an unsupported or oversized file")
            content = {name: archive.read(name) for name in expected}
    except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
        raise SwitcherError(f"Could not read theme ZIP: {exc}") from exc

    try:
        manifest = json.loads(content["manifest.json"])
        if manifest.get("format") != THEME_BUNDLE_FORMAT or manifest.get("version") != THEME_BUNDLE_VERSION:
            raise SwitcherError("This theme ZIP format or version is not supported")
        scheme = json.loads(content["caelestia/scheme.json"])
        settings = json.loads(content["caelestia/settings.json"])
        appearance = json.loads(content["appearance.json"])
    except (json.JSONDecodeError, AttributeError, TypeError) as exc:
        raise SwitcherError(f"Theme ZIP contains invalid JSON: {exc}") from exc
    images = {name: content[f"assets/{name}"] for name in THEME_IMAGE_FILES}
    validate_customization(scheme, settings, appearance, images)
    return scheme, settings, appearance, images


def import_theme_bundle(source: Path) -> str:
    scheme, settings, appearance, images = read_theme_bundle(source)
    return apply_cyrene_customization(scheme, settings, appearance, images)


def run_gui() -> int:
    try:
        import gi
        gi.require_version("Gtk", "4.0")
        gi.require_version("Gdk", "4.0")
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import Gdk, GdkPixbuf, Gio, Gtk
    except (ImportError, ValueError) as exc:
        raise SwitcherError(f"GTK 4 Python bindings are required for the app: {exc}") from exc

    css = Gtk.CssProvider()
    css.load_from_data(b"""
        window { background: #160f17; color: #fff3fa; }
        .switcher-card { background: #211720; border: 1px solid #6f556b; border-radius: 14px; padding: 14px; }
        .switcher-title { color: #fff3fa; font-weight: 700; font-size: 18px; }
        .switcher-description { color: #e3cedc; }
        .switcher-status { color: #f1b3e6; }
        .switcher-note { color: #d6afc4; }
    """)
    display = Gdk.Display.get_default()
    if display:
        Gtk.StyleContext.add_provider_for_display(display, css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    descriptions = {
        "cyrene": "Plum and rose palette, custom fonts, dashboard artwork, and corner artwork.",
        "stock": "Packaged Caelestia appearance with your other shell preferences kept.",
    }

    class ThemeApplication(Gtk.Application):
        def __init__(self) -> None:
            super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
            self.window = None
            self.status_label = None
            self.buttons = {}
            self.restore_button = None
            self.end_preview_button = None
            self.color_entries = {}
            self.opacity_inputs = {}
            self.font_entry = None
            self.image_buttons = {}
            self.image_previews = {}
            self.pending_images: dict[str, Path] = {}

        def do_activate(self) -> None:
            if self.window:
                self.window.present()
                return
            window = Gtk.ApplicationWindow(application=self)
            window.set_title("Caelestia Theme Switcher")
            window.set_default_size(760, 720)
            window.set_resizable(True)

            outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
            for edge in ("top", "bottom", "start", "end"):
                getattr(outer, f"set_margin_{edge}")(18)
            heading = Gtk.Label(label="Caelestia Theme Switcher")
            heading.add_css_class("title-1")
            heading.set_xalign(0)
            outer.append(heading)

            self.status_label = Gtk.Label()
            self.status_label.add_css_class("switcher-status")
            self.status_label.set_xalign(0)
            self.status_label.set_wrap(True)
            outer.append(self.status_label)

            notebook = Gtk.Notebook()
            notebook.set_vexpand(True)
            notebook.append_page(self.build_switch_page(Gtk), Gtk.Label(label="Themes"))
            notebook.append_page(self.build_customize_page(Gtk), Gtk.Label(label="Customize"))
            notebook.append_page(self.build_share_page(Gtk), Gtk.Label(label="Import / Export"))
            outer.append(notebook)

            footnote = Gtk.Label(label="Changes are backed up before applying. The SDDM login greeter is unchanged.")
            footnote.add_css_class("switcher-note")
            footnote.set_xalign(0)
            footnote.set_wrap(True)
            outer.append(footnote)

            window.set_child(outer)
            self.window = window
            self.update_state(show_current=True)
            self.load_custom_form()
            window.present()

        def build_switch_page(self, Gtk):
            page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            page.set_margin_top(16)
            page.set_margin_bottom(12)
            page.set_margin_start(8)
            page.set_margin_end(8)
            intro = Gtk.Label(label="Try previews Cyrene for the rest of this login; your previous setup returns at the next login. Apply keeps Cyrene active until you switch or restore.")
            intro.set_xalign(0)
            intro.set_wrap(True)
            page.append(intro)
            for name in PROFILE_NAMES:
                card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
                card.add_css_class("switcher-card")
                details = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
                details.set_hexpand(True)
                title = Gtk.Label(label=PROFILE_TITLES[name])
                title.add_css_class("switcher-title")
                title.set_xalign(0)
                desc = Gtk.Label(label=descriptions[name])
                desc.add_css_class("switcher-description")
                desc.set_xalign(0)
                desc.set_wrap(True)
                desc.set_max_width_chars(64)
                details.append(title)
                details.append(desc)
                card.append(details)
                actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                actions.set_valign(Gtk.Align.CENTER)
                if name == "cyrene":
                    try_button = Gtk.Button(label="Try")
                    try_button.connect("clicked", self.on_try_cyrene)
                    self.buttons["cyrene-try"] = try_button
                    actions.append(try_button)
                    apply_button = Gtk.Button(label="Apply")
                    apply_button.add_css_class("suggested-action")
                    apply_button.connect("clicked", self.on_apply_cyrene)
                    self.buttons["cyrene-apply"] = apply_button
                    actions.append(apply_button)
                else:
                    button = Gtk.Button(label="Use Stock")
                    button.connect("clicked", self.on_select, name)
                    self.buttons[name] = button
                    actions.append(button)
                card.append(actions)
                page.append(card)
            end_preview = Gtk.Button(label="End preview now")
            end_preview.set_halign(Gtk.Align.START)
            end_preview.connect("clicked", self.on_end_preview)
            self.end_preview_button = end_preview
            page.append(end_preview)
            restore = Gtk.Button(label="Restore my original setup")
            restore.set_halign(Gtk.Align.START)
            restore.connect("clicked", self.on_restore_original)
            self.restore_button = restore
            page.append(restore)
            backups = Gtk.Button(label="Open backups folder")
            backups.set_halign(Gtk.Align.START)
            backups.connect("clicked", self.open_backups)
            page.append(backups)
            return page

        def build_customize_page(self, Gtk):
            scroller = Gtk.ScrolledWindow()
            scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=15)
            for edge in ("top", "bottom", "start", "end"):
                getattr(box, f"set_margin_{edge}")(12)
            note = Gtk.Label(label="Customize the Cyrene profile. Changes apply immediately when Cyrene is active.")
            note.set_xalign(0)
            note.set_wrap(True)
            note.add_css_class("switcher-note")
            box.append(note)

            palette_label = Gtk.Label(label="Palette · hex colours")
            palette_label.add_css_class("switcher-title")
            palette_label.set_xalign(0)
            box.append(palette_label)
            palette_grid = Gtk.Grid(column_spacing=12, row_spacing=8)
            for row, key in enumerate(THEME_PALETTE_KEYS):
                label = Gtk.Label(label=key)
                label.set_xalign(0)
                entry = Gtk.Entry()
                entry.set_width_chars(10)
                entry.set_placeholder_text("#RRGGBB")
                self.color_entries[key] = entry
                palette_grid.attach(label, 0, row, 1, 1)
                palette_grid.attach(entry, 1, row, 1, 1)
            box.append(palette_grid)

            font_label = Gtk.Label(label="Font family")
            font_label.add_css_class("switcher-title")
            font_label.set_xalign(0)
            box.append(font_label)
            self.font_entry = Gtk.Entry()
            self.font_entry.set_placeholder_text("For example: Cormorant Garamond")
            box.append(self.font_entry)

            opacity_label = Gtk.Label(label="Opacity · 0 is transparent, 1 is opaque")
            opacity_label.add_css_class("switcher-title")
            opacity_label.set_xalign(0)
            box.append(opacity_label)
            opacity_grid = Gtk.Grid(column_spacing=12, row_spacing=8)
            opacity_names = {
                "dashboard_image_opacity": "Dashboard images",
                "edge_artwork_opacity": "Corner art on desktop",
                "edge_artwork_focused_opacity": "Corner art with app focused",
            }
            for row, (key, label_text) in enumerate(opacity_names.items()):
                label = Gtk.Label(label=label_text)
                label.set_xalign(0)
                spin = Gtk.SpinButton.new_with_range(0.0, 1.0, 0.01)
                spin.set_digits(2)
                self.opacity_inputs[key] = spin
                opacity_grid.attach(label, 0, row, 1, 1)
                opacity_grid.attach(spin, 1, row, 1, 1)
            box.append(opacity_grid)

            images_label = Gtk.Label(label="Artwork · PNG, JPEG, or WebP source files")
            images_label.add_css_class("switcher-title")
            images_label.set_xalign(0)
            box.append(images_label)
            image_grid = Gtk.Grid(column_spacing=10, row_spacing=8)
            image_labels = {f"dashboard-images/image-{number}.png": f"Dashboard image {number}" for number in range(2, 8)}
            image_labels["ui/edge-artwork.png"] = "Corner artwork"
            for row, (relative, label_text) in enumerate(image_labels.items()):
                preview_path = profile_dir("cyrene") / "data" / relative
                preview = Gtk.Image.new_from_file(str(preview_path))
                preview.set_pixel_size(48)
                self.image_previews[relative] = preview
                label = Gtk.Label(label=label_text)
                label.set_xalign(0)
                button = Gtk.Button(label="Choose image…")
                button.connect("clicked", self.choose_image, relative)
                self.image_buttons[relative] = button
                image_grid.attach(preview, 0, row, 1, 1)
                image_grid.attach(label, 1, row, 1, 1)
                image_grid.attach(button, 2, row, 1, 1)
            box.append(image_grid)

            save = Gtk.Button(label="Save customization")
            save.add_css_class("suggested-action")
            save.set_halign(Gtk.Align.START)
            save.connect("clicked", self.save_customization)
            box.append(save)
            scroller.set_child(box)
            return scroller

        def build_share_page(self, Gtk):
            page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
            for edge in ("top", "bottom", "start", "end"):
                getattr(page, f"set_margin_{edge}")(14)
            description = Gtk.Label(label="Share a portable ZIP with a versioned manifest, palette, font settings, opacity values, and PNG artwork. Import updates Cyrene and makes a backup first.")
            description.set_xalign(0)
            description.set_wrap(True)
            page.append(description)
            export_button = Gtk.Button(label="Export Cyrene theme…")
            export_button.set_halign(Gtk.Align.START)
            export_button.connect("clicked", self.choose_export)
            page.append(export_button)
            import_button = Gtk.Button(label="Import theme ZIP…")
            import_button.set_halign(Gtk.Align.START)
            import_button.connect("clicked", self.choose_import)
            page.append(import_button)
            return page

        def file_filter(self, Gtk, label: str, patterns: tuple[str, ...]):
            file_filter = Gtk.FileFilter()
            file_filter.set_name(label)
            for pattern in patterns:
                file_filter.add_pattern(pattern)
            return file_filter

        def choose_export(self, _button):
            dialog = Gtk.FileChooserNative.new("Export Cyrene theme", self.window, Gtk.FileChooserAction.SAVE, "Export", "Cancel")
            dialog.set_current_name("cyrene-theme.zip")
            dialog.add_filter(self.file_filter(Gtk, "Caelestia theme ZIP", ("*.zip",)))
            dialog.connect("response", self.export_response)
            dialog.show()

        def export_response(self, dialog, response):
            if response == Gtk.ResponseType.ACCEPT:
                target = dialog.get_file()
                if target and target.get_path():
                    try:
                        result = export_theme_bundle(Path(target.get_path()))
                        self.set_status(f"Exported theme: {result}")
                    except Exception as exc:
                        self.set_status(str(exc))
            dialog.destroy()

        def choose_import(self, _button):
            dialog = Gtk.FileChooserNative.new("Import Caelestia theme", self.window, Gtk.FileChooserAction.OPEN, "Import", "Cancel")
            dialog.add_filter(self.file_filter(Gtk, "Caelestia theme ZIP", ("*.zip",)))
            dialog.connect("response", self.import_response)
            dialog.show()

        def import_response(self, dialog, response):
            if response == Gtk.ResponseType.ACCEPT:
                selected = dialog.get_file()
                if selected and selected.get_path():
                    try:
                        self.set_status(import_theme_bundle(Path(selected.get_path())))
                        self.load_custom_form()
                    except Exception as exc:
                        self.set_status(str(exc))
            dialog.destroy()

        def choose_image(self, button, relative: str):
            dialog = Gtk.FileChooserNative.new("Choose artwork", self.window, Gtk.FileChooserAction.OPEN, "Choose", "Cancel")
            patterns = ("*.png", "*.jpg", "*.jpeg", "*.webp")
            dialog.add_filter(self.file_filter(Gtk, "PNG, JPEG, or WebP", patterns))
            dialog.connect("response", self.image_response, relative, button)
            dialog.show()

        def image_response(self, dialog, response, relative: str, button):
            if response == Gtk.ResponseType.ACCEPT:
                selected = dialog.get_file()
                if selected and selected.get_path():
                    path = Path(selected.get_path())
                    self.pending_images[relative] = path
                    button.set_label(path.name)
                    self.image_previews[relative].set_from_file(str(path))
            dialog.destroy()

        def load_custom_form(self) -> None:
            try:
                cyrene = profile_dir("cyrene")
                scheme = read_json(cyrene / "caelestia/scheme.json")
                settings = read_json(cyrene / "caelestia/settings.json")
                for key, entry in self.color_entries.items():
                    entry.set_text("#" + str(scheme["colours"][key]).lstrip("#"))
                font = settings["appearance"]["font"]
                self.font_entry.set_text(font.get("body", {}).get("family", ""))
                appearance = cyrene_appearance_values()
                for key, spin in self.opacity_inputs.items():
                    spin.set_value(appearance[key])
                for relative, button in self.image_buttons.items():
                    button.set_label("Choose image…")
                    self.image_previews[relative].set_from_file(str(cyrene / "data" / relative))
                self.pending_images.clear()
            except Exception as exc:
                self.set_status(f"Could not load Cyrene settings: {exc}")

        def image_as_png(self, source: Path) -> bytes:
            pixbuf = GdkPixbuf.Pixbuf.new_from_file(str(source))
            if pixbuf.get_width() > 16000 or pixbuf.get_height() > 16000:
                raise SwitcherError(f"Image is too large: {source.name}")
            fd, filename = tempfile.mkstemp(suffix=".png")
            os.close(fd)
            temporary = Path(filename)
            try:
                if not pixbuf.savev(str(temporary), "png", [], []):
                    raise SwitcherError(f"Could not convert image: {source.name}")
                return temporary.read_bytes()
            finally:
                temporary.unlink(missing_ok=True)

        def save_customization(self, _button):
            try:
                cyrene = profile_dir("cyrene")
                scheme = read_json(cyrene / "caelestia/scheme.json")
                for key, entry in self.color_entries.items():
                    value = entry.get_text().strip().lstrip("#")
                    if not re.fullmatch(r"[0-9a-fA-F]{6}", value):
                        raise SwitcherError(f"Enter a six-digit hex colour for {key}")
                    scheme["colours"][key] = value.lower()
                settings = read_json(cyrene / "caelestia/settings.json")
                family = self.font_entry.get_text().strip()
                if not family or len(family) > 80:
                    raise SwitcherError("Enter a font family name (1–80 characters)")
                font = settings.setdefault("appearance", {}).setdefault("font", {})
                for role in ("body", "headline", "label", "title"):
                    font.setdefault(role, {})["family"] = family
                font["clock"] = family
                font["workspaces"] = family
                appearance = {key: spin.get_value() for key, spin in self.opacity_inputs.items()}
                images = {name: self.image_as_png(path) for name, path in self.pending_images.items()}
                self.set_status(apply_cyrene_customization(scheme, settings, appearance, images))
                self.pending_images.clear()
                self.load_custom_form()
            except Exception as exc:
                self.set_status(str(exc))

        def open_backups(self, _button):
            BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
            try:
                subprocess.Popen(["xdg-open", str(BACKUPS_DIR)], start_new_session=True)
            except OSError as exc:
                self.set_status(f"Could not open backup folder: {exc}")

        def set_status(self, message: str) -> None:
            if self.status_label:
                self.status_label.set_text(message)

        def update_state(self, show_current: bool = False) -> None:
            active = current_profile()
            preview_active = temporary_preview_backup() is not None
            if show_current and self.status_label:
                suffix = " · temporary preview, restores at next login" if preview_active else ""
                self.status_label.set_text(f"Current theme: {PROFILE_TITLES.get(active, active or 'unknown')}{suffix}")
            for action, button in self.buttons.items():
                if action == "cyrene-try":
                    button.set_label("Preview active" if preview_active else "Try")
                    button.set_sensitive(active != "cyrene")
                elif action == "cyrene-apply":
                    button.set_label("Apply permanently" if preview_active else ("Applied" if active == "cyrene" else "Apply"))
                    button.set_sensitive(active != "cyrene" or preview_active)
                else:
                    button.set_label("Current" if active == "stock" else "Use Stock")
                    button.set_sensitive(active != "stock")
            if self.end_preview_button:
                self.end_preview_button.set_sensitive(preview_active)
            if self.restore_button:
                self.restore_button.set_sensitive(original_setup_backup() is not None and active != "original")

        def on_restore_original(self, _button) -> None:
            try:
                self.set_status(restore_original_setup())
            except Exception as exc:
                self.set_status(str(exc))
            self.update_state()

        def on_select(self, _button, name: str) -> None:
            try:
                message, _backup = apply_profile(name)
                self.set_status(message)
            except Exception as exc:
                self.set_status(str(exc))
            self.update_state()

        def on_try_cyrene(self, _button) -> None:
            try:
                message, _backup = apply_profile("cyrene", preview=True)
                self.set_status(message)
            except Exception as exc:
                self.set_status(str(exc))
            self.update_state()

        def on_apply_cyrene(self, _button) -> None:
            try:
                message, _backup = apply_profile("cyrene")
                self.set_status(message)
            except Exception as exc:
                self.set_status(str(exc))
            self.update_state()

        def on_end_preview(self, _button) -> None:
            try:
                self.set_status(restore_temporary_preview())
            except Exception as exc:
                self.set_status(str(exc))
            self.update_state()

    app = ThemeApplication()
    return app.run(sys.argv[:1])

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="caelestia-theme", description="Switch Caelestia between Cyrene rice and stock settings.")
    parser.add_argument("--version", action="version", version="caelestia-theme 1.3")
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("status", help="show the active profile")
    commands.add_parser("list", help="list available profiles")
    commands.add_parser("restore", help="restore the setup saved on first install")
    commands.add_parser("try", help="temporarily preview Cyrene until next login")
    commands.add_parser("restore-preview", help="end the temporary Cyrene preview now")
    switch = commands.add_parser("switch", aliases=["use"], help="switch between cyrene and stock")
    switch.add_argument("profile", choices=PROFILE_NAMES)
    switch.add_argument("--no-reload", action="store_true", help="write profile files without reloading Quickshell")
    export_theme = commands.add_parser("export", help="export Cyrene appearance as a portable ZIP")
    export_theme.add_argument("bundle", type=Path, help="output ZIP path")
    import_theme = commands.add_parser("import", help="import a portable Caelestia theme ZIP into Cyrene")
    import_theme.add_argument("bundle", type=Path, help="theme ZIP path")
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
        if args.command == "restore":
            LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
            with LOCK_FILE.open("a+") as lock:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
                print(restore_original_setup())
            return 0
        if args.command == "try":
            LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
            with LOCK_FILE.open("a+") as lock:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
                message, backup = apply_profile("cyrene", preview=True)
            if backup:
                message += f" Backup saved at {backup}."
            print(message)
            return 0
        if args.command == "restore-preview":
            LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
            with LOCK_FILE.open("a+") as lock:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
                print(restore_temporary_preview())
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
        if args.command == "export":
            print(f"Exported Cyrene theme to {export_theme_bundle(args.bundle)}")
            return 0
        if args.command == "import":
            print(import_theme_bundle(args.bundle))
            return 0
        if args.command == "gui":
            return run_gui()
        if args.command == "install":
            print(install_app(args.source))
            print("Run `caelestia-theme try`, `caelestia-theme restore-preview`, `caelestia-theme switch cyrene`, `caelestia-theme switch stock`, `caelestia-theme restore`, or `caelestia-theme gui`.")
            return 0
    except (SwitcherError, OSError) as exc:
        print(f"caelestia-theme: {exc}", file=sys.stderr)
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
