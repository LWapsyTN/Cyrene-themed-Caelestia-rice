# Caelestia Theme Switcher

Install from this project:

```sh
tools/theme-switcher/install.sh
```

CLI:

```sh
caelestia-theme status
caelestia-theme list
caelestia-theme switch stock
caelestia-theme switch cyrene
caelestia-theme gui
```

The GUI is also installed as **Caelestia Theme Switcher** in the desktop app launcher. Each switch creates a timestamped backup before touching user configuration. Stock restores the packaged Caelestia QML directories, default font/transparency settings, and the saved stock palette while preserving unrelated shell preferences. The Cyrene profile contains the current custom QML, palette, dashboard images, and edge artwork. Switching affects the Caelestia desktop shell only; the SDDM login greeter remains as configured.
