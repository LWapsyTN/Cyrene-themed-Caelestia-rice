# Caelestia rice project

Notes for continuing the Caelestia desktop customization from this conversation.

## Current dashboard styling

The editable local override is `~/.config/quickshell/caelestia` (the packaged config in `/etc/xdg/quickshell/caelestia` is read-only).

- `modules/dashboard/Content.qml`
- Dashboard tile holder fill: `#301F2C` (deep plum).
- Tile holder's own outline: `#301F2C` (blends into the fill).
- Outer frame around the dashboard content and tabs: `#D6AFC4` (soft rose pink).
- Tile holder fill and inner outline: `#301F2C` (deep plum).
- Global Caelestia screen-edge surface: `#301F2C`, matching the tile-holder outline.
  - Border width uses `Config.border.thickness`.
- Reload the shell from the desktop with `caelestia shell -r`.
- A prior direct `border` assignment on `ClipRect` prevented the shell from loading. The current config uses transparent `Rectangle` overlays for the outlines.

Backups currently present beside `Content.qml`:

- `Content.qml.bak-20261229-tile-holder-colors`
- `Content.qml.bak-20261229-before-outer-border`
- `Content.qml.bak-20261229-before-frame-color`

## Dashboard image setup

Images copied from top-level `~/Downloads` only, to avoid inspecting any Downloads subfolders:

`~/.local/share/caelestia/dashboard-images/image-{2..7}.png`

Mapping in `modules/dashboard/Dash.qml`:

- `image-2.png`: Media
- `image-3.png`: Calendar
- `image-4.png`: Resources
- `image-5.png`: User
- `image-6.png`: Weather
- `image-7.png`: Date/time

Images are zoomed to crop out black edges. The image opacity is set to 65% in `components/StyledRect.qml`; Media and Calendar have extra zoom.

The six images were AI-enhanced with Real-ESRGAN's anime model, then downsampled to 1472×1472 with their original transparency retained. Original and pre-AI interpolated copies are in dated folders under `~/.local/share/caelestia/theme-switcher/backups/`.

## Typography

The conversation tried Cormorant Garamond for the system display font after considering fonts that evoke Cyrene from Honkai: Star Rail. The user wanted a heavier and larger appearance. Confirm the active font settings from the current Caelestia/system config before making further changes.

## Conversation scope

This project covers the user's Caelestia rice: system typography, dashboard imagery, and dashboard holder styling. Continue making changes in the local override, preserve backups before visual edits, and do not inspect Downloads subfolders unless the user explicitly changes that constraint.

## Saved dashboard customization snapshot

On 2026-12-29, the customized dashboard QML was copied to `snapshots/dashboard-custom-20261229/` before reverting the active override. The snapshot contains `components/StyledRect.qml`, `modules/dashboard/Content.qml`, and `modules/dashboard/Dash.qml`. To restore the saved dashboard look later, copy those files back to the same relative paths under `~/.config/quickshell/caelestia/`.

The active copies of those three files were restored from `/etc/xdg/quickshell/caelestia` and verified to match the packaged versions. The old image assets and dated `.bak` files remain on disk but are not referenced by the restored dashboard config.

## Muted Cyrene pink palette

Applied on 2026-12-30 in `modules/dashboard/Content.qml`: outer frame `#D6AFC4`, tile holder fill and inner outline `#301F2C`. The pink/mauve direction follows the Cyrene palette listing at [Fandom Colors](https://fandomcolors.com/honkai-star-rail-cyrene-color-codes/); the deep plum comes from COLOR JOURNEY's [Petal Hush palette](https://colorjourney.studio/en/palettes/petal-hush/). The pre-change files are saved under `snapshots/dashboard-before-muted-cyrene-palette-20261230/`.

## Git repository layout

The `config/` directory contains the current dashboard override files and a minimal font settings snippet. The dashboard image assets live in `assets/dashboard-images/`; the repository copy uses `Paths.data` so it does not hard-code this machine's home directory. The image files were selected from the top level of Downloads only.

To install on this machine, copy the six PNGs into `~/.local/share/caelestia/dashboard-images/`, then copy the three QML files from `config/quickshell/caelestia/` to the matching paths under `~/.config/quickshell/caelestia/`. Merge `config/caelestia/shell.json`'s `appearance.font` values into the existing `~/.config/caelestia/shell.json` instead of replacing the whole file. Restart with `caelestia shell -r`.

## SDDM setup

The login manager is configured for SDDM with the community Caelestia `locklike` theme package (`caelestia-sddm-locklike-git`). The theme's background uses QML `AnimatedImage`; `assets/greeter/bganimated.gif` is installed at `/usr/share/sddm/themes/caelestia/assets/background` so the GIF loops on the login screen. The theme's sync script copies the desktop wallpaper into that same slot, so reapply the GIF after any later SDDM theme sync.

Saved config copies:

- `config/sddm/caelestia.conf`
- `config/caelestia/templates/sddm-theme.conf`
- `assets/greeter/bganimated.gif`

`greetd` is disabled and `sddm` is enabled for the next boot. The currently running greetd session remains active until reboot. The previous greetd config is saved under `snapshots/pre-sddm-assessment-20261230/`.

To roll back from a TTY, run `sudo systemctl disable sddm.service` and `sudo systemctl enable greetd.service`, then reboot. The SDDM theme itself is from [Caelestia SDDM](https://github.com/ItsABigIgloo/caelestia-sddm); its AUR build is a third-party package.


## Login greeter

The SDDM greeter uses the Caelestia locklike theme with the animated GIF in `assets/greeter/bganimated.gif`. Its wallpaper blur while password entry is active is reduced to `0.15`. The login layout is simplified to show the clock, profile picture, and password field; the welcome splash, date, system info, power buttons, quote, and side panels are removed.

- Installable theme QML: `config/sddm/Main.qml`
- Theme settings: `config/sddm/theme.conf` and `config/caelestia/templates/sddm-theme.conf`
- Blur patch: `config/sddm/reduce-password-background-blur.patch`
- Minimal layout patch: `config/sddm/minimal-login-layout.patch`
- The previous working greeter is backed up under `snapshots/pre-minimal-greeter-20261230/`.

Preview with `sddm-greeter-qt6 --test-mode --theme /usr/share/sddm/themes/caelestia`. Theme package updates can overwrite the QML edits; reinstall the local copy afterward. Running the Caelestia theme sync script also replaces the animated background with the desktop wallpaper, so reapply the GIF after syncing.


## Sidebar notification accents

Normal notification icon circles and app badges use the soft rose `#D6AFC4`, with dark plum `#301F2C` foregrounds for readable contrast. The QML override is `~/.config/quickshell/caelestia/modules/sidebar/NotifGroup.qml`; its small source patch is `config/quickshell/caelestia/modules/sidebar/notification-rose-accents.patch`. The previous package file is saved under `snapshots/pre-sidebar-rose-accents-20261230/`.


## Plum and rose shell palette

The shell keeps the soft rose `#D6AFC4` screen edge and dashboard frame. Panel surfaces are opaque deep plum, with rose `#D6AFC4`, petal pink `#F1B3E6`, and vivid pink `#FF8FF6` accents for readable contrast. The custom M3 role overrides are in `config/caelestia/scheme-colors.json`; `smartScheme` is disabled in the mergeable settings snippet so wallpaper changes do not replace the palette.


## App drawer contrast

The application drawer has its own deep-plum surface (`m3surfaceContainerLow`) behind its pale text and rose details, while the shell edge stays soft pink. The override is `config/quickshell/caelestia/modules/launcher/Content.qml`; original package QML is saved under `snapshots/pre-plum-app-drawer-20261230/`.


The bar power icon uses deep berry `#632461` against the rose edge for contrast. The override is `config/quickshell/caelestia/modules/bar/components/Power.qml`; the original is in `snapshots/pre-berry-power-accent-20261230/`.


## Potential final shell snapshot

A full restore point of the current plum-and-rose desktop styling is saved under `snapshots/potential-final-before-more-panels-20261230/`. It captures the current dashboard, shell edge, app drawer, notification accent, bar accents, and active Caelestia palette/settings before styling additional panels.


The notification center separates app groups with a thin outline-variant border over the plum surface. The live override is `config/quickshell/caelestia/modules/sidebar/NotifGroup.qml`; the pre-outline version is in `snapshots/pre-notification-card-outline-20261230/`.


The OSD slider card now has its own deep-plum surface so pink slider fills and labels read clearly against the screen edge. Its override is `config/quickshell/caelestia/modules/osd/Content.qml`; the original is in `snapshots/pre-plum-osd-surface-20261230/`.


The system-tray expand chevron uses plum `#301F2C` for contrast on the rose bar. Its original QML is saved under `snapshots/pre-dark-tray-chevron-20261230/`.


## Screen-edge artwork

The newest top-level Downloads image is installed as a permanent lower-right Caelestia decoration. It is anchored inside the screen edge, hidden during fullscreen, and stored at `~/.local/share/caelestia/ui/edge-artwork.png`; the project asset is `assets/ui/edge-artwork.png`. The original drawer QML is saved under `snapshots/pre-edge-art-overlay-20261230/`.


The screen-edge artwork is offset past the lower-right edge so the screen clips part of its transparent canvas. The positioning change is backed up under `snapshots/pre-edge-art-offset-20261230/`.


The corner artwork uses smooth filtering; mipmapping was removed because it made the downscaled image too soft.


The corner artwork is rendered up to 460 px wide to retain detail at desktop scale, with smooth filtering and no mipmaps. The former 360 px size is saved under `snapshots/pre-edge-art-larger-render-20261230/`.


The current lower-right artwork version and palette are snapshotted in `snapshots/current-edge-art-20261230/`.


## Theme switcher app and CLI

Install the local switcher with `tools/theme-switcher/install.sh`. It installs a desktop app named **Caelestia Theme Switcher** and the `caelestia-theme` CLI. The profiles are **Cyrene rice** and **Stock Caelestia**. Use `caelestia-theme status`, `caelestia-theme switch stock`, or `caelestia-theme switch cyrene`. Each switch backs up the active user QML, shell settings, and palette before applying a profile and reloading Quickshell. The switcher manages the desktop shell; the SDDM login greeter is left as-is.

## Current wallpaper

`assets/wallpapers/current-wallpaper.png` is a copy of the wallpaper active in Caelestia when this project was updated (Wallhaven image ID `3qqzxy`, 3840×2400). The original file in `~/Pictures/Wallpapers` is left untouched.

## Keeping wallpaper rendering crisp after theme changes

Theme switches clear the contents of `~/.cache/caelestia/multimedia/image/`, stop the existing shell, then start the Caelestia Quickshell config with `qs -c caelestia -n -d`. Reinstalling the switcher from the project also refreshes its installed profile copies and backs up the previous copies first.

The lower-right edge artwork fades to 16% opacity while a Hyprland app window is focused, then returns to 94% opacity on the empty desktop.

The theme switcher now has a resizable GUI with theme switching, palette/font/image/opacity customization, backup-folder access, and portable ZIP import/export. On first install it snapshots the existing managed shell setup and offers **Try Cyrene** plus **Restore my original setup**. The ZIP format uses a versioned `manifest.json` and includes the palette, font settings, opacity values, six dashboard PNGs, and corner artwork; it excludes executable QML. See [the bundle format](tools/theme-switcher/theme-bundle-format.md). Use `caelestia-theme export ~/cyrene-theme.zip`, `caelestia-theme import ~/cyrene-theme.zip`, or `caelestia-theme restore` from the CLI.
