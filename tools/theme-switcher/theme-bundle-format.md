# Caelestia theme ZIP format

A theme bundle is a UTF-8 ZIP archive with the `.zip` extension. Version 1 contains exactly these files:

```text
manifest.json
appearance.json
caelestia/scheme.json
caelestia/settings.json
assets/dashboard-images/image-2.png
assets/dashboard-images/image-3.png
assets/dashboard-images/image-4.png
assets/dashboard-images/image-5.png
assets/dashboard-images/image-6.png
assets/dashboard-images/image-7.png
assets/ui/edge-artwork.png
```

`manifest.json` identifies the bundle format and version:

```json
{
  "format": "caelestia-theme",
  "version": 1,
  "name": "Cyrene rice",
  "description": "Caelestia appearance settings and artwork"
}
```

`caelestia/scheme.json` and `caelestia/settings.json` use Caelestia's normal JSON structures. `appearance.json` stores three numbers from `0.0` (transparent) to `1.0` (opaque):

```json
{
  "dashboard_image_opacity": 0.65,
  "edge_artwork_opacity": 0.94,
  "edge_artwork_focused_opacity": 0.16
}
```

The seven assets are PNG images. Import also accepts ordinary PNG, JPEG, and WebP files through the GUI, converting selected artwork to PNG. Bundles do not include QML code; import validates the exact file list and updates the Cyrene profile after making a backup.
