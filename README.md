# Caelestia Rice

A plum-and-rose Caelestia desktop theme with dashboard artwork, a screen-edge accent, and a GTK theme switcher. The switcher keeps a restore point of the existing setup and can restore it after a preview.

## Requirements

- Caelestia and Quickshell, with the `caelestia` and `qs` commands. The packaged shell QML is expected at `/etc/xdg/quickshell/caelestia`.
- Python 3 with GTK 4 PyGObject and GdkPixbuf bindings for the GUI and image conversion. `xdg-open` is used to open the backup folder.

## Install

```sh
git clone https://github.com/LWapsyTN/Cyrene-themed-Caelestia-rice.git
cd Cyrene-themed-Caelestia-rice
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

The dashboard uses six artwork files in `profiles/cyrene/data/dashboard-images/`:

| Image | Dashboard tile |
| --- | --- |
| `image-2.png` | Media |
| `image-3.png` | Calendar |
| `image-4.png` | Resources |
| `image-5.png` | User |
| `image-6.png` | Weather |
| `image-7.png` | Date and time |

The lower-right edge artwork is in `profiles/cyrene/data/ui/edge-artwork.png`; it hides in fullscreen and dims while an app window is focused. `assets/wallpapers/current-wallpaper.png` is a copy of the wallpaper active when the project was updated.

The two app profiles are in `profiles/cyrene/` and `profiles/stock/`. The shell customizations are primarily in `profiles/cyrene/quickshell/`; shared palette and font settings are in `profiles/cyrene/caelestia/`.

## SDDM files

The theme switcher changes the Caelestia desktop shell only; it does not install or change the SDDM greeter. Greeter configuration examples and patches are separate in `config/sddm/` and `config/caelestia/templates/` and need manual setup. `config/sddm/password-input-palette.patch` matches the Caelestia theme's login-field colors to this rice; apply it manually to the installed theme if its component still matches the patch.

## Credits and asset rights

The code in this repository is licensed under GPL-3.0-only; see [`LICENSE`](LICENSE). The shell files in `profiles/cyrene/quickshell/` are based on [Caelestia Shell](https://github.com/caelestia-dots/shell), also GPL-3.0.

The HSR screenshots and related image assets listed in [`ASSET-CREDITS.md`](ASSET-CREDITS.md) are separate from the code license. They remain the property of their respective rights holders and are included as non-commercial fan customization assets; this repository does not grant a general license to reuse them. See the [Honkai: Star Rail Fan Creations Guide](https://hsr.hoyoverse.com/en-us/news/125457) for its current conditions. This project is unofficial and is not endorsed by HoYoverse. The theme switcher does not install the SDDM artwork.
