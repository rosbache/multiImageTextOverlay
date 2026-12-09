# Image Metadata Overlay

A Python tool for processing JPG images with EXIF-driven text overlays. It supports CLI and FastAPI-based web workflows for metadata overlays, coordinate conversion, address lookup, and GPS correction, and it can calculate chainage from a SOSI reference line and look up polygon field values from a GeoPackage layer in both the web UI and the CLI.

For Windows executable build and deployment instructions, see [BUILDING.md](BUILDING.md).

## Features

- Extracts EXIF metadata from JPG images
- Displays date and time from image metadata
- Shows GPS location in human-readable format (for example, `40Â°42'46"N, 74Â°0'21"W`)
- Corrects wrong GPS locations before processing, either on the map or through a JSON override file
- Converts GPS coordinates to UTM or other projected coordinate systems
- Displays image direction in degrees with cardinal directions
- Optionally looks up the nearest street address from GPS coordinates
- Calculates chainage from a SOSI `KURVE` reference line, with optional left/right offset text
- Adds optional project information at the top of every image
- Supports customizable text appearance, padding, and outline styling
- Provides live preview, map view, and selective processing in the web UI
- Processes images in parallel with configurable worker count
- Preserves EXIF metadata in output files
- Handles output collisions with overwrite, skip, or rename modes
- Includes progress reporting, logging, and dry-run support

## Example Output

The overlay will display metadata like:
```
Project XYZ - Survey 2024

image001
Date: 2024-08-15 14:30:22
Location: 40Â°42'46"N, 74Â°0'21"W
UTM 32N: 123456.78E, 987654.32N
Address: Exampleveien 12, 3530 RÃ¸yse
Height: 125.3 m
Direction: 45Â° (NE)
Chainage: kp 1+234
```
<img width="344" height="60" alt="image" src="https://github.com/user-attachments/assets/24aea6f3-dd10-42ec-88d3-94d6bc6ec492" />


If an image has no metadata, it will display: "No metadata available"

<img width="182" height="22" alt="image" src="https://github.com/user-attachments/assets/35d27b54-1ed4-4f12-9df2-aa91b9ada588" />

## Project Structure

The code is a src-layout Python package (`src/image_metadata_overlay`) split into layers:

```
multiImageTextOverlay/
â”œâ”€â”€ pyproject.toml             # Packaging metadata + console entry points
â”œâ”€â”€ launcher.spec              # PyInstaller spec (desktop exe)
â”œâ”€â”€ build.ps1                  # Build script for the exe
â”œâ”€â”€ start_web.bat              # Windows helper for starting the web app
â”œâ”€â”€ src/image_metadata_overlay/
â”‚   â”œâ”€â”€ config.py              # Frozen OverlayConfig dataclass (immutable, injected)
â”‚   â”œâ”€â”€ paths.py               # Asset resolution (dev + PyInstaller _MEIPASS)
â”‚   â”œâ”€â”€ launcher.py            # Desktop launcher entry point
â”‚   â”œâ”€â”€ core/
â”‚   â”‚   â”œâ”€â”€ exif.py            # EXIF extraction, GPS utils, reverse geocoding
â”‚   â”‚   â””â”€â”€ overlay.py         # Image processing and overlay rendering
â”‚   â”œâ”€â”€ geo/
â”‚   â”‚   â”œâ”€â”€ sosi.py            # General SOSI file parsing
â”‚   â”‚   â”œâ”€â”€ chainage.py        # SOSI reference line + chainage calculations
â”‚   â”‚   â””â”€â”€ polygons.py        # GeoPackage layer I/O + point-in-polygon lookup
â”‚   â”œâ”€â”€ services/
â”‚   â”‚   â”œâ”€â”€ precompute.py      # Address/chainage/polygon map building (CLI + web shared)
â”‚   â”‚   â”œâ”€â”€ batch.py           # Shared multiprocessing worker (process_single_image)
â”‚   â”‚   â””â”€â”€ export.py          # HTML report zip builder
â”‚   â”œâ”€â”€ cli/
â”‚   â”‚   â”œâ”€â”€ main.py            # CLI entry point (argparse)
â”‚   â”‚   â””â”€â”€ context.py         # Lightweight lookup context for CLI precompute
â”‚   â”œâ”€â”€ web/
â”‚   â”‚   â”œâ”€â”€ app.py             # create_app() factory + uvicorn entry
â”‚   â”‚   â”œâ”€â”€ state.py           # AppState (all mutable web-session state)
â”‚   â”‚   â”œâ”€â”€ models.py          # Pydantic request models
â”‚   â”‚   â”œâ”€â”€ processing_helpers.py  # OverlaySettings â†’ OverlayConfig
â”‚   â”‚   â””â”€â”€ routes/            # settings, images, processing, geo, export routers
â”‚   â””â”€â”€ assets/
â”‚       â”œâ”€â”€ templates/         # index.html, export_report.html
â”‚       â”œâ”€â”€ fonts/             # arial.ttf
â”‚       â””â”€â”€ data/              # sosi_koordsys.jsonc
â”œâ”€â”€ tests/                     # pytest suite
â”œâ”€â”€ input/                     # Place your JPG images here (configurable)
â””â”€â”€ output/                    # Processed images will be saved here (configurable)
```

## Installation

1. **Clone or download this project**

2. **Install [uv](https://docs.astral.sh/uv/)** (once per PC):
   ```powershell
   winget install astral-sh.uv
   ```

3. **Create the environment** from the project folder:
   ```bash
   uv sync
   ```
   This creates `.venv` with Python 3.14 (from `.python-version`) and the exact
   package versions in `uv.lock`, including the dev tools (pytest, PyInstaller).
   It also installs the `image-overlay` (CLI) and `image-overlay-web` (web server) commands;
   run them with `uv run`, e.g. `uv run image-overlay --help`.

4. **Start the web UI:**
   ```bash
   uv run image-overlay-web
   ```
   Then open **http://localhost:8000** in your browser.

   On Windows you can also double-click **`start_web.bat`**, which does the same.

   > To stop the server press **Ctrl + C** in the terminal, or **Quit** in the page.

**Managing dependencies:** `pyproject.toml` lists them and `uv.lock` pins the exact
versions. Add or change one with `uv add <package>` (or edit `pyproject.toml` and run
`uv lock`), then commit both files. Run the tests with `uv run pytest`.
`requirements.txt` is generated from the lock file for pip users; regenerate it after
a dependency change with:
```bash
uv export --locked --no-dev --no-hashes --no-emit-project --format requirements-txt -o requirements.txt
```

The bundled TrueType font (`assets/fonts/arial.ttf`) and SOSI lookup data are resolved automatically from the package â€” no path configuration needed.

## Usage

### Web UI (recommended)

Start the local web server:
```bash
uv run image-overlay-web
```
Or on Windows, double-click `start_web.bat`.

Then open **http://localhost:8000** in your browser.

The web interface has three panels and two main views:

| Panel | Description |
|---|---|
| **Left** | All overlay settings grouped in collapsible sections |
| **Center** | Preview tab: Live preview for the selected image<br>Map tab: Interactive map showing image locations and optional reference line geometry |
| **Right** | Scrollable list of loaded images; click to select and optionally multi-select for partial processing |

**Loading images:**
- **Folder tab** â€” type (or paste) a folder path and click *Load*. The server scans the folder; addresses saved earlier show up right away. Click *Look up addresses* (Address settings) to look up the rest in the background.
- **Upload tab** â€” drag-and-drop JPG files onto the drop zone, or click to browse. Files are copied to a temporary folder on the server.

**Processing:**  
Click *Process All* to batch-process every loaded image, or *Process Selected* to process only the currently selected subset. A progress bar and live status message update as each file completes. Output is written to the *Output folder* field (defaults to `<input folder>/processed` if left blank).

**Correcting GPS Locations:**

Some images may have incorrect GPS coordinates (wrong location metadata). The map-based editor lets you visually correct these before processing:

1. **View locations**: Click the *Map* tab in the center panel to see all images with GPS data plotted on an interactive map (Kartverket basemap â€” Norway only)
2. **Select image**: Click any marker on the map (or select from the image list) to highlight an image
3. **Edit location**: 
   - Drag the marker to the correct position, or
   - Click on the map where the image should be located
4. **Staged edits**: Location changes are *staged* (not immediately written to source files). Edited images show warning styling in the map and image list.
5. **Apply changes**: When you click *Process All* or *Process Selected*, staged edits are written to the source EXIF data *before* processing, then geocoding is refreshed for the new coordinates.
6. **Reset**: Use *Reset Location* to undo edits for the selected image, or *Reset All* to clear all staged edits.

> **Important**: Location edits modify the source image EXIF data when you process. This is intentional â€” it ensures the corrected location is permanently saved and will be used if you process the images again. Original files are modified only when you click Process.

**Reference Lines and Chainage:**

The web UI can also calculate chainage from a SOSI reference line:

1. Load a `.sos` or `.sosi` file by path or upload it in the *Line / Chainage* section
2. Select the `KURVE` object to use as the active reference line
3. Choose whether to reverse the line direction and set marker spacing / chainage start offset
4. Enable *Show chainage on overlay* to add formatted stationing text to previews and processed output
5. Optionally include left/right offset from the line for each image location

When a line is active, the map can display the reference geometry and chainage tick markers, and image popups are updated with computed chainage values.

**Saving settings:**

Use *Save* to download settings as JSON and *Load* to restore them, including the center line (SOSI) and polygon file paths, selected KURVE, layer, and field. These settings are also remembered across page reloads. Uploaded files use their server-side paths; restoring them requires those files to still exist on the same machine. For reusable configurations, load files from permanent paths instead of uploading them.

### Command-Line GPS Overrides

You can also correct GPS locations via the CLI using a JSON override file:

```bash
# Process with default settings
image-overlay

# Specify custom input/output directories
image-overlay --input photos --output processed

# Customize text appearance
image-overlay --position top-right --color 255 0 0 --font-size 72

# Control processing
image-overlay --workers 4 --collision skip

# Disable reverse geocoding
image-overlay --no-address

# Add project information
image-overlay --project-info "Highway Survey 2026 - Phase 1"

# Apply corrected GPS coordinates before processing
image-overlay --overrides overrides.json

# Use 16-sector compass for more precise directions
image-overlay --direction-precision 16

# Disable direction display
image-overlay --no-direction

# Enable verbose logging
image-overlay --verbose

# Save logs to file
image-overlay --log-file process.log

# Preview without processing
image-overlay --dry-run

# Combine options
image-overlay -i photos -o processed -p top-right -c 255 255 0 -s 60 --project-info "Survey 2026" -v
```

### Available Options

```
-h, --help                    Show help message and exit
-i, --input DIR               Input directory containing images (default: input)
-o, --output DIR              Output directory for processed images (default: output)
-p, --position POS            Text position: top-left, top-right, bottom-left, bottom-right
-c, --color R G B             Text color as RGB values 0-255
-s, --font-size SIZE          Font size in points
-q, --quality QUALITY         Output JPEG quality 1-100
--target-epsg EPSG            Target EPSG code for coordinate transformation
--no-utm                      Disable UTM coordinate display
--show-direction              Enable image direction display
--no-direction                Disable image direction display
--no-address                  Disable nearest address lookup from GPS coordinates
--address-radius METRES       Reuse a saved address from within this distance (default: 10)
--direction-precision {8,16}  Cardinal direction precision (8 or 16 sectors)
--project-info TEXT           Project information text displayed at top
--overrides FILE              JSON file with GPS location overrides
-w, --workers N               Maximum number of parallel workers
--collision MODE              File collision handling: overwrite, skip, rename
--sosi-file FILE              SOSI reference line; enables chainage overlay
--kurve ID                    SOSI object ID of the KURVE/LINJE (default: first)
--reverse-line                Reverse reference line direction for chainage
--chainage-prefix TEXT        Chainage prefix (default: kp)
--chainage-start-m M          Offset added to all chainage values
--show-chainage-offset        Append L/R perpendicular offset to chainage text
--gpkg-file FILE              GeoPackage with a polygon layer for value lookup
--gpkg-layer NAME             Layer name (default: first polygon layer)
--gpkg-field NAME             Attribute field to look up (default: first column)
--polygon-append-filename     Append polygon field value to output filenames
--polygon-append-project-info Show polygon value under project info
--dry-run                     Preview files without processing
-v, --verbose                 Enable debug logging
--quiet                       Suppress console output except errors
--log-file FILE               Save logs to specified file
```

## Configuration Options

Defaults live in the immutable `OverlayConfig` dataclass in
`src/image_metadata_overlay/config.py` (the CLI builds it from `DEFAULT_CONFIG`
plus your flags; the web UI builds it from the per-request settings). Edit
the dataclass defaults there to change application-wide defaults:

### Directory Settings
- `INPUT_DIR`: Default input directory (default: the current user's Pictures folder)
- `OUTPUT_DIR`: Default CLI output directory (default: `Pictures\processed`; the web UI defaults to `<input folder>\processed`)

### Text Appearance
- `TEXT_COLOR`: RGB tuple for text color (default: (255, 255, 255) - white)
- `OUTLINE_COLOR`: RGB tuple for outline color (default: (0, 0, 0) - black)
- `OUTLINE_WIDTH`: Outline thickness in pixels (default: 2)

### Font Settings
- `FONT_SIZE`: Font size in points (default: 96)
- `FONT_PATH`: Path to TrueType font file (default: "fonts/arial.ttf")

### Text Positioning
- `TEXT_POSITION`: Corner placement - `'top-left'`, `'top-right'`, `'bottom-left'`, `'bottom-right'`
- `PADDING`: Distance from image edge in pixels (default: 20)

### Output Settings
- `OUTPUT_QUALITY`: JPEG quality 1-100 (default: 95)

### Coordinate System Settings
- `SHOW_UTM_COORDINATES`: Enable/disable UTM coordinate display (default: True)
- `TARGET_EPSG`: Target EPSG code for coordinate transformation (default: 25832 - UTM Zone 32N)
- `UTM_ZONE`: UTM zone number for display (default: 32)
- `UTM_HEMISPHERE`: UTM hemisphere, 'N' or 'S' (default: 'N')

### Direction Settings
- `SHOW_DIRECTION`: Enable/disable image direction display from GPS data (default: True)
- `DIRECTION_PRECISION`: Cardinal direction precision - 8 or 16 sectors (default: 8)
  - 8 sectors: N, NE, E, SE, S, SW, W, NW (45Â° increments)
  - 16 sectors: N, NNE, NE, ENE, E, ESE, SE, SSE, S, SSW, SW, WSW, W, WNW, NW, NNW (22.5Â° increments)

### Project Information
- `PROJECT_INFO`: Optional text displayed at the top of the overlay (default: None)
  - Example: "Highway Survey 2026 - Phase 1" or "Bridge Inspection Q1"

### Processing Settings
- `MAX_WORKERS`: Maximum number of parallel workers (default: 4)
- `FILE_COLLISION_MODE`: How to handle existing files - 'overwrite', 'skip', 'rename' (default: 'overwrite')

### Address Settings
- `SHOW_ADDRESS`: Enable/disable nearest-address lookup (default: True)
- `GEOCODER_TIMEOUT`: Timeout in seconds for reverse geocoding requests (default: 10)

### Chainage / Reference Line Settings
- `SHOW_CHAINAGE`: Enable/disable chainage text in overlays (default: False)
- `CHAINAGE_PREFIX`: Prefix used in formatted stationing text (default: `"kp"`)
- `CHAINAGE_PRECISION`: Round chainage to the nearest N metres (default: 1)
- `SHOW_CHAINAGE_OFFSET`: Append left/right offset from the reference line (default: False)
- `CHAINAGE_START_M`: Value added to all displayed chainage values (default: 0.0)

### Coordinate System Conversion

The tool supports automatic conversion of GPS coordinates (WGS84) to UTM or other projected coordinate systems:

- **WGS84 to UTM conversion**: GPS coordinates are automatically transformed to UTM coordinates
- **Customizable target CRS**: Configure any EPSG code in `config.py` (e.g., 25832 for UTM Zone 32N, 25833 for UTM Zone 33N)
- **Display both formats**: Shows both degree-minute-second format and UTM coordinates on the image
- **Efficient caching**: Coordinate transformers are cached per process to optimize batch operations
- **Error resilient**: Falls back gracefully if coordinate transformation fails

The coordinate conversion uses the **pyproj** library, which provides accurate transformations between different coordinate reference systems based on PROJ definitions.

### Reverse Geocoding (Address Lookup)

When `SHOW_ADDRESS = True`, the tool looks up the nearest street address for each image's GPS coordinates and adds it to the overlay.

- **Provider**: [Nominatim](https://nominatim.org/) (OpenStreetMap), via the **geopy** library â€” no API key required
- **Rate limiting**: Nominatim enforces a **1 request per second** policy. The tool respects this automatically.
- **In-memory cache**: Coordinates rounded to 6 decimal places (~0.1 m precision) are cached so the same location is never looked up twice within a single run.
- **Address cache file**: Successful lookups are also saved to `%LOCALAPPDATA%\ImageMetadataOverlay\address_cache.json` (`~/.cache/ImageMetadataOverlay/` on other systems; override with the `IMO_ADDRESS_CACHE` environment variable). It is checked before every online lookup, so places looked up in earlier sessions need no new lookup. Failed lookups are not saved and are retried next time. Delete the file to clear the cache.
- **Pre-geocoding in CLI**: All GPS coordinates are resolved in the main process *before* images are dispatched to worker processes, so the cache is shared across all workers.
- **Reuse radius**: An image within *Reuse saved address within (m)* (default 10 m, CLI `--address-radius`) of a saved address gets that address without a new lookup; the nearest one wins. Set it to 0 to match exact coordinates only.
- **Address lookup in Web UI**: Loading a folder never goes online. Click *Look up addresses* in the Address settings to look up missing addresses in the background (the button turns into *Stop lookup* while running). Processing still looks up any address that is missing when *Lookup nearest address* is on.
- **Timeout**: Controlled by `GEOCODER_TIMEOUT` in `config.py` (default: 10 seconds). Increase this on slow connections.
- **Graceful fallback**: If a lookup fails or times out, the address line is simply omitted from the overlay â€” processing continues normally.
- **Privacy note**: GPS coordinates are sent to the public Nominatim service. For sensitive locations, set `SHOW_ADDRESS = False` or host your own Nominatim instance and update the `user_agent` in `exif_handler.py`.

### Chainage from SOSI Reference Lines

When `SHOW_CHAINAGE = True` and a reference line is active in the web UI, the tool calculates stationing for each GPS-tagged image against the selected SOSI `KURVE` geometry.

- **SOSI input**: Load `.sos` or `.sosi` files by path or upload
- **Reference geometry**: Select the `KURVE` object to use as the active line
- **Projected calculations**: Distances are computed in the projected coordinate system declared by the SOSI file
- **Display formatting**: Output is formatted as values such as `kp 1+234`
- **Offset support**: Optional perpendicular offset can be appended as left/right distance from the line
- **Map visualization**: The active line and chainage tick markers can be shown in the map view

## Dependencies

- **Pillow (PIL) >= 10.0.0**: Image processing and text rendering
- **piexif >= 1.1.3**: EXIF metadata extraction
- **tqdm >= 4.65.0**: Progress bars for batch processing
- **pyproj >= 3.6.0**: Coordinate system transformations (WGS84 to UTM/other CRS)
- **geopy >= 2.4.0**: Reverse geocoding via Nominatim (OpenStreetMap)
- **fastapi >= 0.110.0**: Web UI backend framework
- **uvicorn >= 0.29.0**: ASGI server for running the web UI
- **python-multipart >= 0.0.9**: File upload support in the web UI
- **jinja2 >= 3.1.0**: HTML template serving (used by FastAPI)

## Advanced Features

### Image Direction
The tool extracts GPS image direction (bearing) from EXIF data when available:
- **Automatic extraction**: Reads `GPSImgDirection` from EXIF metadata
- **Degree display**: Shows precise bearing (0-360Â°)
- **Cardinal conversion**: Converts to human-readable directions (N, NE, E, etc.)
- **Configurable precision**: Choose 8-sector or 16-sector compass
- **Graceful fallback**: Shows "Direction: N/A" when GPS direction is unavailable

### Project Information
Add custom project information that appears at the top of every processed image:
- **Flexible text**: Any descriptive text (project name, survey ID, date, etc.)
- **Consistent branding**: Apply the same header to all images in a batch
- **Command-line or config**: Set via `--project-info` flag or `PROJECT_INFO` in config.py

### GPS Correction Workflow
- **Interactive correction**: Move image positions in the web map before processing
- **Selective application**: Process either all loaded images or only a selected subset
- **Persistent fixes**: Corrected GPS coordinates are written back to the source EXIF data when processing starts
- **CLI alternative**: Apply the same kind of correction through `--overrides` with a JSON file

### Multiprocessing
The tool can process images in parallel using a configurable worker count. You can adjust this with the `--workers` option or by changing `MAX_WORKERS` in `config.py`.

### EXIF Preservation
Original EXIF metadata is preserved in processed images, including camera settings, GPS data, and timestamps.

### File Collision Handling
- **overwrite** (default): Replaces existing files
- **rename**: Adds a counter suffix to avoid overwriting (e.g., image_1.jpg, image_2.jpg)
- **skip**: Skips processing if output file already exists

### Logging
- Console logging with INFO level by default
- `--verbose` enables DEBUG level logging with timestamps
- `--quiet` suppresses all output except errors
- `--log-file` saves complete logs to a file for review

### Error Handling
Robust error handling with specific exception catching for:
- Invalid image files
- Corrupted EXIF data
- Missing fonts
- File I/O errors
- Invalid GPS coordinates

## Notes

- Only JPG/JPEG images are currently supported
- Images without EXIF data will still be processed but show "No metadata available"
- GPS coordinates are displayed in degrees, minutes, seconds format
- Reverse geocoding and chainage display are optional and can be disabled
- Image direction is only shown if GPS direction data (`GPSImgDirection`) is available in EXIF
  - Most modern smartphones and drones with GPS+compass record this data
  - Images without direction data will show "Direction: N/A" if direction display is enabled
- Configuration is validated at startup to catch errors early
- Font fallback mechanism tries multiple system fonts if custom font fails
- Normal overlay rendering writes processed copies to the output directory
- Source images are modified only when you explicitly apply GPS corrections through the web UI or the `--overrides` CLI workflow

## License

This project is open source and available for personal and commercial use.
