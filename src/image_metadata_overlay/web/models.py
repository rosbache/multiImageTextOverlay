"""Pydantic request models for the web API."""

from typing import Literal, Optional

from pydantic import BaseModel, Field


class FolderRequest(BaseModel):
    path: str
    # Folders to read, relative to path ("" = path itself); None = only path itself
    subfolders: Optional[list[str]] = None


class SubfoldersRequest(BaseModel):
    path: str
    output_dir: str = ""   # as in the Output field; its folders are marked is_output


class OverlaySettings(BaseModel):
    # Directories
    output_dir: str = ""
    # Overlay text
    project_info: str = ""
    add_text_overlay: bool = True
    text_position: str = "bottom-left"
    padding: int = 30
    # Font
    font_size: int = 72
    font_path: str = "fonts/arial.ttf"
    # Colors
    text_color_r: int = 255
    text_color_g: int = 255
    text_color_b: int = 255
    outline_color_r: int = 0
    outline_color_g: int = 0
    outline_color_b: int = 0
    outline_width: int = 2
    # Coordinates
    show_utm: bool = True
    target_epsg: int = 25832
    utm_zone: int = 32
    utm_hemisphere: str = "N"
    # Direction
    show_direction: bool = True
    direction_precision: int = 8
    # Address
    show_address: bool = True
    geocoder_timeout: int = 5
    address_radius_m: float = Field(10.0, ge=0, le=1000)
    # Output
    output_quality: int = 85
    file_collision_mode: str = "overwrite"
    # Processing
    max_workers: int = 4
    # Chainage
    show_chainage: bool = False
    chainage_prefix: str = "kp"
    chainage_precision: int = 1
    show_chainage_offset: bool = False
    chainage_start_m: float = 0.0
    # Polygon overlay layer
    polygon_append_project_info: bool = False
    polygon_append_filename: bool = False


class PreviewRequest(BaseModel):
    filename: str
    source_folder: str
    settings: OverlaySettings


class ProcessRequest(BaseModel):
    source_folder: str
    output_dir: str
    settings: OverlaySettings
    filenames: list[str] = []   # empty = process all


class FolderExportRequest(BaseModel):
    source_folder: str
    settings: OverlaySettings
    filenames: list[str] = []   # empty = export all images in the folder


class GeocodeRequest(BaseModel):
    source_folder: str
    radius_m: float = Field(10.0, ge=0, le=1000)
    timeout: int = 5
    filenames: list[str] = []   # empty = all images in the folder


class LocationUpdateRequest(BaseModel):
    filename: str
    lat: Optional[float] = None
    lon: Optional[float] = None
    reset: bool = False


class LoadLinePathRequest(BaseModel):
    path: str
    # Centre of the images, used to guess a LandXML file's coordinate system
    near_lat: Optional[float] = None
    near_lon: Optional[float] = None


class SelectKurveRequest(BaseModel):
    object_id: int
    reverse: bool = False
    epsg: Optional[int] = None   # LandXML only: overrides/sets the coordinate system
    interval_m: float = 25.0
    start_m: float = 0.0


class CalculateChainagesRequest(BaseModel):
    source_folder: str
    precision: float = 1.0
    prefix: str = "kp"
    show_offset: bool = False
    start_m: float = 0.0


class LoadGpkgPathRequest(BaseModel):
    path: str


class SelectPolygonLayerRequest(BaseModel):
    layer: str
    field: Optional[str] = None


class OrganizeRequest(BaseModel):
    source_folder: str
    mode: Literal["polygon", "chainage"]
    interval_m: float = Field(100.0, gt=0, le=1_000_000)
    prefix: str = "kp"
    start_m: float = 0.0
    operation: Literal["move", "copy"] = "move"
    dest_folder: str = ""          # relative to source_folder; empty = source_folder itself
    filenames: list[str] = []      # empty = all images in the folder
