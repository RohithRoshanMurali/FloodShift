# FloodShift changelog

## Unreleased · 2026-12-23

- Verified file exchange between the workspace and Colab through Drive.
- Recorded the Colab CPU package inventory and added candidate Stage 00 dependencies.
- Added a CPU compatibility check for imports, raster I/O, coordinate conversion and tensor operations.
- Verified required imports, Rasterio GDAL 3.12.2, PROJ 9.8.1 and CPU convolution in Colab (20261223T174946Z_1a9153292a).
- Added the storage probe and append-only registry.
- Verified synthetic CPU checkpoint recovery after a user-reported Colab reset. The comparison matched the fresh-process report byte for byte (20261223T180329Z_f6f26b5fd9).
- Verified Kaggle receipt and all ten CPU diagnostics. Strict replay remains PARTIAL due to different NumPy and PyTorch versions.
