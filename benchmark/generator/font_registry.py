from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from platform import system
from typing import Literal, Protocol, cast

from fontTools.ttLib import TTCollection, TTFont  # pyright: ignore[reportMissingTypeStubs]

class _OS2Table(Protocol):
    fsSelection: int
    usWeightClass: int
    usWidthClass: int
    fsType: int


class _VariationAxis(Protocol):
    axisTag: str
    defaultValue: float


class _VariationTable(Protocol):
    axes: list[_VariationAxis]


class _FontCollection(Protocol):
    fonts: list[TTFont]

    def close(self) -> None: ...


type OutlineFormat = Literal[
    "TrueType",
    "CFF",
    "CFF2",
    "Unknown",
]


TARGET_FAMILIES = (
    "Arial",
    "Roboto",
    "Open Sans",
    "Ubuntu",
    "Times New Roman",
    "EB Garamond",
    "Helvetica",
    "Helvetica Neue",
    "Palatino",
)


FONT_DIRECTORY = Path(__file__).resolve().parent / "fonts"


@dataclass(frozen=True, slots=True)
class FontFace:
    face_id: str
    family: str
    style: str
    postscript_name: str
    file_path: Path
    subfont_index: int | None
    weight: int
    width: int
    italic: bool
    outline_format: OutlineFormat
    embedding_flags: int
    variable: bool
    optical_size: float | None
    license: str | None
    sha256: str

    @property
    def renderer_compatible(self) -> bool:
        return self.outline_format == "TrueType" and not self.variable

    @property
    def embedding_restricted(self) -> bool:
        return bool(self.embedding_flags & 0x0002)

    @property
    def subsetting_restricted(self) -> bool:
        return bool(self.embedding_flags & 0x0100)

    @property
    def bitmap_embedding_only(self) -> bool:
        return bool(self.embedding_flags & 0x0200)

    @property
    def embedding_technically_supported(self) -> bool:
        return (
            not self.embedding_restricted
            and not self.subsetting_restricted
            and not self.bitmap_embedding_only
        )


@dataclass(frozen=True, slots=True)
class FontDiscoveryIssue:
    file_path: Path
    message: str


def font_directories() -> tuple[Path, ...]:
    operating_system = system()

    if operating_system == "Linux":
        return (
            FONT_DIRECTORY,
            Path("/usr/share/fonts/truetype/msttcorefonts"),
            Path("/usr/share/fonts/truetype/roboto"),
            Path("/usr/share/fonts/truetype/open-sans"),
            Path("/usr/share/fonts/truetype/ubuntu"),
            Path("/usr/share/fonts/opentype/ebgaramond"),
            Path.home() / ".local/share/fonts",
        )

    if operating_system == "Darwin":
        return (
            FONT_DIRECTORY,
            Path("/System/Library/Fonts"),
            Path("/Library/Fonts"),
            Path.home() / "Library/Fonts",
        )

    raise RuntimeError(f"Unsupported operating system: {operating_system}")


def identify_license(
    family: str,
    path: Path,
) -> str | None:
    path_string = str(path)

    if "/msttcorefonts/" in path_string:
        return "Microsoft Core Fonts EULA"

    if family.startswith("EB Garamond"):
        return "OFL-1.1"

    if "/roboto/" in path_string:
        return "Apache-2.0"

    if "/open-sans/" in path_string:
        return "Apache-2.0"

    if "/ubuntu/" in path_string:
        return "Ubuntu Font Licence 1.0"

    if path_string.startswith("/System/Library/Fonts/"):
        return "macOS bundled font terms"

    return None


def identify_outline(font: TTFont) -> OutlineFormat:
    if "glyf" in font:
        return "TrueType"

    if "CFF " in font:
        return "CFF"

    if "CFF2" in font:
        return "CFF2"

    return "Unknown"


def is_target_family(family: str) -> bool:
    normalized = family.casefold()

    return any(
        normalized == target.casefold()
        or normalized.startswith(target.casefold() + " ")
        for target in TARGET_FAMILIES
    )


def read_font_face(
    font: TTFont,
    path: Path,
    checksum: str,
    subfont_index: int | None = None,
) -> FontFace | None:

    names = font["name"]

    family = names.getDebugName(16) or names.getDebugName(1)

    style = names.getDebugName(17) or names.getDebugName(2) or "Unknown"

    postscript_name = names.getDebugName(6)

    if family is None or postscript_name is None:
        return None

    if not is_target_family(family):
        return None

    os2 = cast(_OS2Table, font["OS/2"])

    italic = bool(os2.fsSelection & 0x0001)

    optical_size = None

    if "fvar" in font:
        variations = cast(
            _VariationTable,
            font["fvar"],
        )

        for axis in variations.axes:
            if axis.axisTag == "opsz":
                optical_size = float(axis.defaultValue)

    return FontFace(
        face_id=postscript_name,
        family=family,
        style=style,
        postscript_name=postscript_name,
        file_path=path,
        subfont_index=subfont_index,
        weight=int(os2.usWeightClass),
        width=int(os2.usWidthClass),
        italic=italic,
        outline_format=identify_outline(font),
        embedding_flags=int(os2.fsType),
        variable="fvar" in font,
        optical_size=optical_size,
        license=identify_license(family, path),
        sha256=checksum,
    )


class FontRegistry:

    def __init__(self) -> None:
        self._faces: dict[str, FontFace] = {}
        self._issues: list[FontDiscoveryIssue] = []

    @property
    def faces(self) -> tuple[FontFace, ...]:
        return tuple(
            sorted(
                self._faces.values(),
                key=lambda face: face.face_id,
            )
        )

    @property
    def issues(self) -> tuple[FontDiscoveryIssue, ...]:
        return tuple(self._issues)

    def register(self, face: FontFace) -> None:
        existing = self._faces.get(face.face_id)

        if existing is not None:
            if (
                existing.sha256 == face.sha256
                and existing.subfont_index == face.subfont_index
            ):
                return

            if existing.variable and not face.variable:
                self._faces[face.face_id] = face
                return

            if face.variable and not existing.variable:
                return

            self._issues.append(
                FontDiscoveryIssue(
                    file_path=face.file_path,
                    message=(
                        "Conflicting font identity: "
                        f"{face.face_id}; "
                        f"existing file: {existing.file_path}"
                    ),
                )
            )
            return

        self._faces[face.face_id] = face

    def get(self, face_id: str) -> FontFace:
        try:
            return self._faces[face_id]
        except KeyError:
            raise KeyError(f"Font face unavailable: {face_id}") from None

    def compatible_faces(self) -> tuple[FontFace, ...]:
        return tuple(
            face
            for face in self.faces
            if face.renderer_compatible and face.embedding_technically_supported
        )

    def discover(self) -> None:
        self._faces.clear()
        self._issues.clear()

        seen: set[Path] = set()

        for directory in font_directories():
            if not directory.is_dir():
                continue

            for path in sorted(directory.rglob("*")):
                if path.suffix.lower() not in {".ttf", ".otf", ".ttc"}:
                    continue

                if not path.is_file():
                    continue

                resolved = path.resolve()

                if resolved in seen:
                    continue

                seen.add(resolved)

                try:
                    self._discover_file(resolved)
                except Exception as error:
                    self._issues.append(
                        FontDiscoveryIssue(
                            file_path=resolved,
                            message=str(error),
                        )
                    )

    def _discover_file(self, path: Path) -> None:
        checksum = sha256(path.read_bytes()).hexdigest()

        if path.suffix.lower() == ".ttc":
            collection = cast(_FontCollection, TTCollection(path))

            try:
                for index, font in enumerate(collection.fonts):
                    face = read_font_face(
                        font,
                        path,
                        checksum,
                        subfont_index=index,
                    )

                    if face is not None:
                        self.register(face)
            finally:
                collection.close()

            return

        with TTFont(path) as font:
            face = read_font_face(
                font,
                path,
                checksum,
            )

            if face is not None:
                self.register(face)


def build_font_registry() -> FontRegistry:
    registry = FontRegistry()
    registry.discover()
    return registry
