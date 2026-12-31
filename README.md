# Reeny — A Caelestia Shell Theme

<p align="center">   <strong>A softer side of the desktop.</strong>   <br/>   A Cyrene-inspired customization of <a href="[https://github.com/caelestia-dots/shell](https://github.com/caelestia-dots/shell)">Caelestia Shell</a>, featuring a plum-and-rose palette, custom interface elements, dashboard artwork, and a dedicated theme management utility. </p>

<p align="center">   <img src="assets/wallpapers/current-wallpaper.png" alt="Cyrene desktop wallpaper" width="85%"> </p>

<p align="center">
&#x20; <strong>Hyprland · Quickshell · Caelestia · GTK4 · Python</strong>
</p>

---

## Overview

Reeny is a custom visual experience built on top of Caelestia Shell, inspired by Cyrene from *Honkai: Star Rail*.

Rather than simply replacing the default color scheme, this project modifies several aspects of the desktop experience, including shell components, dashboard artwork, notification styling, application launcher appearance, and the on-screen display.

The project also includes a dedicated GTK4 theme switcher, allowing users to manage their configurations, preview the theme temporarily, customize its appearance, and restore their original setup.

**The goal is simple:** create a cohesive desktop aesthetic without sacrificing the functionality of the underlying environment.

## Features

### Desktop customization

- Custom plum-and-rose color palette.
- Customized Quickshell components and interface styling.
- Personalized dashboard with six dedicated artwork panels.
- Custom screen-edge artwork with fullscreen and focus-aware behavior.
- Modified application launcher.
- Custom notification styling.
- Custom on-screen display (OSD).
- Personalized fonts, transparency, and visual details.

### Theme management

The project includes a dedicated GTK4 application and CLI utility: **Caelestia Theme Switcher**.

| Feature                  | Description                                                                     |
| ------------------------ | ------------------------------------------------------------------------------- |
| Profile switching        | Switch between Cyrene and stock Caelestia configurations.                       |
| Temporary preview        | Try the Cyrene theme without permanently committing to it.                      |
| Automatic restoration    | Restore the previous configuration at the next login after a temporary preview. |
| Backup management        | Create timestamped backups before configuration changes.                        |
| Original restoration     | Restore the setup captured during initial installation.                         |
| Appearance customization | Edit palette colors, fonts, opacity, and artwork.                               |
| Theme import/export      | Share appearance configurations through portable ZIP bundles.                   |

The switcher is designed around reversible changes: experimenting with the theme should not mean permanently losing your existing configuration.

## Installation

### Requirements

- A working Caelestia Shell installation.
- Quickshell.
- The `caelestia` and `qs` commands.
- Python 3.
- GTK4 PyGObject bindings.
- GdkPixbuf bindings.
- `xdg-open` for opening the backup directory.

The installed Caelestia shell QML is expected at:

`/etc/xdg/quickshell/caelestia`

### Install the theme switcher

Clone the repository:

```bash
git clone https://github.com/LWapsyTN/Cyrene-themed-Caelestia-rice.git

cd Cyrene-themed-Caelestia-rice
```

Run the installer:

```bash
tools/theme-switcher/install.sh
```

Launch the graphical application:

```bash
caelestia-theme gui
```

The switcher is installed at user level and is also available through the desktop application launcher as **Caelestia Theme Switcher**.

On first installation, the utility captures a backup of the existing managed configuration, including shell QML directories, Caelestia settings, palette, dashboard images, and edge artwork.

Backups are stored under:

```text
~/.local/share/caelestia/theme-switcher/backups/
```

## Using the theme switcher

The application provides three main sections:

- **Themes:** Switch between installed profiles and manage temporary previews.
- **Customize:** Adjust the Cyrene theme's appearance.
- **Import / Export:** Create and import portable appearance bundles.

### CLI commands

The graphical application is not required. The theme switcher also provides a command-line interface.

| Command                           | Action                                      |
| --------------------------------- | ------------------------------------------- |
| `caelestia-theme status`          | Display current theme status.               |
| `caelestia-theme list`            | List available profiles.                    |
| `caelestia-theme switch cyrene`   | Apply Cyrene persistently.                  |
| `caelestia-theme switch stock`    | Switch to stock Caelestia.                  |
| `caelestia-theme try`             | Temporarily preview Cyrene.                 |
| `caelestia-theme restore-preview` | End the temporary preview.                  |
| `caelestia-theme restore`         | Restore the original installation snapshot. |
| `caelestia-theme gui`             | Launch the graphical interface.             |

### Temporary previews

One of the switcher's main features is its temporary preview mechanism.

Running:

```bash
caelestia-theme try
```

temporarily applies Cyrene.

The previous configuration is automatically restored at the next login through a user-level systemd service.

You can also end the preview immediately:

```bash
caelestia-theme restore-preview
```

To permanently apply Cyrene instead:

```bash
caelestia-theme switch cyrene
```

To return to the original configuration captured during installation:

```bash
caelestia-theme restore
```

Each configuration change creates a backup before applying modifications.

## Customization

The **Customize** section allows you to modify the appearance of the Cyrene profile without manually editing its configuration files.

Available customization options include:

- Six main palette colors.
- Shared display font.
- Dashboard artwork opacity.
- Corner artwork opacity.
- Individual dashboard images.
- Edge artwork.

Supported image input formats:

- PNG
- JPEG
- WebP

Selected images are stored in the profile as PNG files.

Changes are backed up before being applied. When Cyrene is active, appearance changes are applied immediately.

## Importing and exporting themes

The switcher supports portable ZIP-based appearance bundles.

Export your current Cyrene appearance:

```bash
caelestia-theme export ~/cyrene-theme.zip
```

Import an appearance bundle:

```bash
caelestia-theme import ~/cyrene-theme.zip
```

Bundles include:

- Versioned `manifest.json`.
- Caelestia palette configuration.
- Caelestia settings.
- Appearance and opacity settings.
- Six dashboard images.
- Corner artwork.

**Important:** Appearance bundles contain configuration and artwork, not executable QML. Importing a bundle updates the Cyrene profile after validation and creates a backup first.

For the complete bundle specification, see [Theme Bundle Format](tools/theme-switcher/theme-bundle-format.md).

## Repository structure

```text
.
├── assets/
│   ├── greeter/
│   └── wallpapers/
│
├── config/
│   ├── caelestia/
│   ├── quickshell/
│   └── sddm/
│
├── profiles/
│   ├── cyrene/
│   │   ├── caelestia/
│   │   ├── data/
│   │   └── quickshell/
│   │
│   └── stock/
│
├── tools/
│   └── theme-switcher/
│       ├── caelestia_theme.py
│       ├── install.sh
│       ├── README.md
│       └── theme-bundle-format.md
│
├── ASSET-CREDITS.md
├── LICENSE
└── README.md
```

### Profiles

**Cyrene**

Contains the customized Quickshell components, palette, font and transparency settings, dashboard artwork, and edge artwork.

**Stock**

Provides a route back to the installed Caelestia shell package and stock appearance settings while preserving unrelated personal shell preferences.

## SDDM customization

Additional SDDM greeter customizations are provided separately under:

```text
config/sddm/
```

These include a custom greeter QML implementation, theme configuration, and targeted patches for visual adjustments.

Additional Caelestia SDDM configuration templates are available under:

```text
config/caelestia/templates/
```

**SDDM is not managed by the theme switcher.** The greeter files and patches require separate manual installation and configuration.

Some patches target specific upstream components and may need adjustment if the installed Caelestia greeter changes.

## Credits and licensing

### Code

The original project code is licensed under **GNU GPL v3.0 only**. See [LICENSE](LICENSE).

Customized shell files under `profiles/cyrene/quickshell/` are based on [Caelestia Shell](https://github.com/caelestia-dots/shell), which is also licensed under GPL-3.0.

### Artwork

Certain visual assets are derived from or feature material associated with *Honkai: Star Rail*.

These assets are documented separately in [ASSET-CREDITS.md](ASSET-CREDITS.md).

Artwork remains subject to the rights of its respective owners. The repository's software license does not grant permission to independently redistribute or commercially exploit third-party artwork.

This is an unofficial fan-made customization project and is not affiliated with or endorsed by HoYoverse.

---

\<p align="center">
&#x20; \<strong>Made with care, a little bit of pink, and probably too much time spent customizing a desktop.\</strong>
&#x20; \<br/>
&#x20; \<sub>Cyrene-themed Caelestia Shell · LWapsyTN\</sub>
\</p>
 [`ASSET-CREDITS.md`](ASSET-CREDITS.md) are separate from the code license. They remain the property of their respective rights holders and are included as non-commercial fan customization assets; this repository does not grant a general license to reuse them. See the [Honkai: Star Rail Fan Creations Guide](https://hsr.hoyoverse.com/en-us/news/125457) for its current conditions. This project is unofficial and is not endorsed by HoYoverse. The theme switcher does not install the SDDM artwork.
