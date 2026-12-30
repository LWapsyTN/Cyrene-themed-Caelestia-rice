# Caelestia Rice

A plum-and-rose Caelestia desktop theme with dashboard artwork, a screen-edge accent, and a GTK theme switcher. The switcher keeps a restore point of the existing setup and can restore it after a preview.

## Requirements

- Caelestia and Quickshell, with the `caelestia` and `qs` commands. The packaged shell QML is expected at `/etc/xdg/quickshell/caelestia`.
- Python 3 with GTK 4 PyGObject and GdkPixbuf bindings for the GUI and image conversion. `xdg-open` is used to open the backup folder.

## Install

```sh
git clone https://github.com/LWapsyTN/caelestia-rice.git
cd caelestia-rice
tools/theme-switcher/install.sh
caelestia-theme gui
```

Installation is user-level. On first install, the switcher backs up the current user QML directories, Caelestia settings and palette, dashboard images, and edge artwork under `~/.local/share/caelestia/theme-switcher/backups/`.

## Use the theme switcher

The GUI has **Themes**, **Customize**, and **Import / Export** pages. **Try** temporarily previews Cyrene and restores the previous setup at the next login; **End preview now** restores it immediately. **Apply** keeps Cyrene active until you switch or restore. **Restore my original setup** returns the first-install backup. Each change saves a backup first.

```sh
caelestia-theme status
caelestia-theme switch cyrene
caelestia-theme switch stock
caelestia-theme try
caelestia-theme restore-preview
caelestia-theme restore
```

`try` starts a temporary Cyrene preview, automatically restored at next login; `restore-preview` ends it immediately. `switch cyrene` applies Cyrene persistently, while `stock` selects the packaged Caelestia QML and stock settings. `restore` returns the user's original setup captured during installation. Theme changes clear Caelestia's multimedia image cache and restart Quickshell.

### Customize and share

Customize the Cyrene palette, font family, dashboard image opacity, corner-art opacity, and artwork files in the GUI. Image sources can be PNG, JPEG, or WebP; they are saved in the profile as PNG. Saving creates a backup and applies changes immediately when Cyrene is active.

Export and import portable ZIP bundles from the GUI or CLI:

```sh
caelestia-theme export ~/cyrene-theme.zip
caelestia-theme import ~/cyrene-theme.zip
```

Bundles include a versioned `manifest.json`, Caelestia palette and font settings, opacity values, six dashboard images, and the corner artwork. They do not include executable QML. Import updates the Cyrene profile after creating a backup. See the [theme bundle format](tools/theme-switcher/theme-bundle-format.md).

## Theme details

The dashboard uses six artwork files in `assets/dashboard-images/`:

| Image | Dashboard tile |
| --- | --- |
| `image-2.png` | Media |
| `image-3.png` | Calendar |
| `image-4.png` | Resources |
| `image-5.png` | User |
| `image-6.png` | Weather |
| `image-7.png` | Date and time |

The lower-right edge artwork is in `assets/ui/edge-artwork.png`; it hides in fullscreen and dims while an app window is focused. `assets/wallpapers/current-wallpaper.png` is a copy of the wallpaper active when the project was updated.

The two app profiles are in `profiles/cyrene/` and `profiles/stock/`. The shell customizations are primarily in `profiles/cyrene/quickshell/`; shared palette and font settings are in `profiles/cyrene/caelestia/`.

## SDDM files

The switcher changes the Caelestia desktop shell only; it leaves the login greeter alone. This repository also contains separate SDDM configuration examples and patches in `config/sddm/`, `config/caelestia/templates/`, and `assets/greeter/`.
