# Caelestia Theme Switcher

Install from this project:

```sh
tools/theme-switcher/install.sh
```

Requirements: Caelestia and Quickshell (`caelestia` and `qs` commands), Python 3 with GTK 4 PyGObject and GdkPixbuf bindings for the GUI and image conversion, and the packaged shell QML at `/etc/xdg/quickshell/caelestia`. The backup-folder button also uses `xdg-open`. Installation is user-level; it does not replace the original setup.

CLI:

```sh
caelestia-theme status
caelestia-theme list
caelestia-theme switch stock
caelestia-theme switch cyrene
caelestia-theme try
caelestia-theme restore-preview
caelestia-theme gui
caelestia-theme restore
```

The GUI is also installed as **Caelestia Theme Switcher** in the desktop app launcher. Each switch creates a timestamped backup before touching user configuration. Stock restores the packaged Caelestia QML directories, default font/transparency settings, and the saved stock palette while preserving unrelated shell preferences. The Cyrene profile contains the current custom QML, palette, dashboard images, and edge artwork. Switching affects the Caelestia desktop shell only; the SDDM login greeter remains as configured.

On first install, the switcher saves the user's existing managed QML, shell settings, palette, dashboard images, and edge artwork as an original restore point. **Try** previews Cyrene until the next login, when a user systemd service restores the setup that was active before the preview. **End preview now** restores it immediately. **Apply** keeps Cyrene active across logins. CLI equivalents: `caelestia-theme try`, `caelestia-theme restore-preview`, and `caelestia-theme switch cyrene`. **Restore my original setup** restores the first-install snapshot and also saves the current state before doing so. CLI: `caelestia-theme restore`.

## Customize and share

Open **Customize** in the GUI to edit the six main palette colours, the shared display font, dashboard image opacity, corner artwork opacity, and each artwork file. Image sources can be PNG, JPEG, or WebP; selected files are stored in the profile as PNG. Saving makes a profile backup first and reloads Caelestia if Cyrene is active.

The **Import / Export** page creates portable `.zip` themes. A bundle contains `manifest.json`, `caelestia/scheme.json`, `caelestia/settings.json`, `appearance.json`, six dashboard PNGs, and the corner artwork PNG. Imported bundles update the Cyrene profile after validation and create a backup. Bundles contain appearance data and images, not executable QML.

CLI equivalents:

```sh
caelestia-theme export ~/cyrene-theme.zip
caelestia-theme import ~/cyrene-theme.zip
```

The bundle structure and manifest are documented in [`theme-bundle-format.md`](theme-bundle-format.md).
