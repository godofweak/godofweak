"""Build offline, self-contained learning card SVGs."""

from base64 import b64decode, b64encode
from html import escape
from pathlib import Path, PureWindowsPath
import re
from struct import unpack_from
from unicodedata import category, east_asian_width
from xml.parsers import expat
from zlib import crc32

_SVG = "http://www.w3.org/2000/svg"
_SVG_ELEMENTS = frozenset("svg g path rect circle ellipse line polyline polygon defs title desc "
                          "linearGradient radialGradient stop clipPath use".split())
_SVG_ATTRIBUTES = frozenset((
    "id version viewBox preserveAspectRatio width height x y x1 x2 y1 y2 dx dy cx cy r rx ry "
    "d points transform fill fill-rule fill-opacity stroke stroke-width stroke-linecap "
    "stroke-linejoin stroke-miterlimit stroke-dasharray stroke-dashoffset stroke-opacity opacity "
    "clip-path clip-rule clipPathUnits gradientUnits gradientTransform spreadMethod fx fy fr "
    "offset stop-color stop-opacity vector-effect shape-rendering color role aria-labelledby "
    "overflow enable-background"
).split())
_PLAIN_SVG_VALUE = re.compile(r"[A-Za-z0-9#.,%+\- \t\r\n]*")
_COLOR_OR_TRANSFORM = re.compile(r"(?:(?:rgb|rgba|matrix|translate|scale|rotate|skewX|skewY)"
                                 r"\([0-9eE.,%+\- \t\r\n]+\)[ \t\r\n,]*)+")
_LOCAL_PAINT = re.compile(r"url\(#[A-Za-z0-9_.:-]+\)")
_FRAGMENT = re.compile(r"#[A-Za-z0-9_.:-]+")
_SVG_ID = re.compile(r"[A-Za-z0-9_.:-]+")
_XLINK_HREF = "http://www.w3.org/1999/xlink href"
_PORTABLE_PATH_PART = re.compile(r"[\w .-]+")
_MAX_LOGO_BYTES = 512 * 1024
_PNG_HEADER = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
_PNG_END = b"\x00\x00\x00\x00IEND\xaeB`\x82"
BUILTIN_LOGO_FILES = {
    "Python": "python.svg",
    "Rust": "rust.svg",
    "JavaScript": "javascript.svg",
    "TypeScript": "typescript.svg",
    "HTML": "html.svg",
    "CSS": "css.svg",
    "C": "c.svg",
    "C++": "cpp.svg",
    "Shell": "shell.svg",
    "Go": "go.svg",
    "Java": "java.svg",
    "PowerShell": "powershell.svg",
    "C#": "csharp.svg",
    "Lua": "lua.svg",
    "Batchfile": "batchfile.svg",
    "Ruby": "ruby.svg",
    "PHP": "php.svg",
    "Kotlin": "kotlin.svg",
    "Swift": "swift.svg",
    "Dart": "dart.svg",
    "R": "r.svg",
    "Scala": "scala.svg",
    "Perl": "perl.svg",
    "Elixir": "elixir.svg",
    "Zig": "zig.svg",
    "Julia": "julia.svg",
    "PostgreSQL": "postgresql.svg",
    "SQLite": "sqlite.svg",
    "Dockerfile": "docker.svg",
    "Arduino": "arduino.svg",
    "Just": "just.svg",
}


def _reject_svg_markup(*_unused: object) -> None:
    raise ValueError("SVG logos cannot contain doctypes or processing instructions")


def _validate_svg(content: bytes) -> None:
    # Expat rejects doctypes before entity expansion and reports processing instructions
    # even outside the root. Namespaces are expanded before checking the allowlist.
    first_element = True

    def check_element(qualified: str, attributes: dict[str, str]) -> None:
        nonlocal first_element
        namespace, _, element = qualified.rpartition(" ")
        if namespace != _SVG or element not in _SVG_ELEMENTS or (first_element and element != "svg"):
            raise ValueError(f"unsupported SVG element {qualified!r}")
        first_element = False
        for name, value in attributes.items():
            if name in {"href", _XLINK_HREF} and element in {"use", "linearGradient", "radialGradient"}:
                if _FRAGMENT.fullmatch(value):
                    continue
            if name == "http://www.w3.org/XML/1998/namespace space" and value in {"default", "preserve"}:
                continue
            if name not in _SVG_ATTRIBUTES or not (
                _PLAIN_SVG_VALUE.fullmatch(value)
                or (name == "id" and _SVG_ID.fullmatch(value))
                or _COLOR_OR_TRANSFORM.fullmatch(value)
                or (name in {"fill", "stroke", "clip-path"} and _LOCAL_PAINT.fullmatch(value))
            ):
                raise ValueError(f"unsupported SVG attribute or value for {name!r}")

    parser = expat.ParserCreate(namespace_separator=" ")
    parser.StartElementHandler = check_element
    parser.StartDoctypeDeclHandler = _reject_svg_markup
    parser.ProcessingInstructionHandler = _reject_svg_markup
    try:
        parser.Parse(content, True)
    except (expat.ExpatError, LookupError) as error:
        raise ValueError("invalid SVG XML") from error


def _logo_path(directory: Path, filename: str) -> Path:
    relative = PureWindowsPath(filename)
    if relative.anchor or not relative.parts or any(
        part == ".." or part.endswith((".", " ")) or not _PORTABLE_PATH_PART.fullmatch(part)
        for part in relative.parts
    ):
        raise ValueError("logo filename must be a relative path with no traversal")
    resolved = directory.joinpath(*relative.parts).resolve()
    if not resolved.is_relative_to(directory):
        raise ValueError("logo path escapes the logo directory")
    return resolved


def _load_logo(directory: Path, filename: str) -> str:
    path = _logo_path(directory, filename)
    extension = path.suffix.lower()
    if extension not in {".png", ".svg"} or not path.is_file():
        raise ValueError("logo must be a local SVG or PNG file")
    with path.open("rb") as stream:
        content = stream.read(_MAX_LOGO_BYTES + 1)
    if len(content) > _MAX_LOGO_BYTES:
        raise ValueError("logo exceeds the 512 KiB limit")
    mime = "image/svg+xml" if extension == ".svg" else "image/png"
    _validate_image(mime, content)
    return f"data:{mime};base64," + b64encode(content).decode("ascii")


def _validate_image(mime: str, content: bytes) -> None:
    if mime == "image/svg+xml":
        _validate_svg(content)
    else:
        _validate_png(content)


def import_logo(directory: Path, source: Path) -> str:
    """Validate and copy an SVG/PNG without altering existing assets or config."""
    imported = _load_logo(source.parent.resolve(), source.name)
    filename = f'custom/{source.name}'
    destination = _logo_path(directory.resolve(), filename)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open('xb') as stream:
        stream.write(b64decode(imported.split(',', 1)[1], validate=True))
    return filename


def _validate_png(content: bytes) -> None:
    if not (content.startswith(_PNG_HEADER) and content.endswith(_PNG_END)):
        raise ValueError("invalid PNG raster data")
    if any(not 1 <= dimension <= 4096 for dimension in unpack_from(">II", content, 16)):
        raise ValueError("PNG logo dimensions must be 1–4096 pixels")
    offset = 8
    image_data = False
    while offset + 12 <= len(content):
        length, chunk_type = unpack_from(">I4s", content, offset)
        end = offset + 8 + length
        if end + 4 > len(content) or crc32(content[offset + 4:end]) != unpack_from(">I", content, end)[0]:
            raise ValueError("invalid PNG chunk")
        if chunk_type == b"IEND":
            if image_data and length == 0 and end + 4 == len(content):
                return
            break
        image_data |= chunk_type == b"IDAT" and length > 0
        offset = end + 4
    raise ValueError("PNG file must contain image data followed by IEND")


def load_logos(directory: Path, overrides: dict[str, str]) -> dict[str, str]:
    """Load available built-ins and explicit overrides; reject unsafe or missing overrides."""
    directory = directory.resolve()
    filenames = {name: filename for name, filename in BUILTIN_LOGO_FILES.items()
                 if (directory / filename).exists()}
    canonical = {name.casefold(): name for name in BUILTIN_LOGO_FILES}
    filenames.update((canonical.get(name.casefold(), name), filename)
                     for name, filename in overrides.items())
    logos = {}
    for language, filename in filenames.items():
        try:
            logos[language] = _load_logo(directory, filename)
        except (OSError, RuntimeError, ValueError) as error:
            raise ValueError(f"logo for {language!r} ({filename!r}): {error}") from error
    return logos


_DATA_URL = re.compile(r"data:(image/png|image/svg\+xml);base64,([A-Za-z0-9+/]+={0,2})")
_INVALID_XML_TEXT = re.compile(r"[^\x09\x0a\x0d\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")
_WIDTH = 560
_PAD = 28
_HEADER_X = 124
_RED, _GREEN, _BLUE = "#ff637e", "#5bf0a9", "#70baff"
_FONT = "ui-monospace, SFMono-Regular, Consolas, Liberation Mono, monospace"
BADGE_THRESHOLDS = (0, 20, 40, 60, 80)
_BADGE_TIERS = (('Copper', '#efae88', '#864f46'), ('Bronze', '#edbd69', '#825935'),
                ('Silver', '#dce7f1', '#647c93'), ('Gold', '#ffde76', '#ad792d'),
                ('Platinum', '#b8ffe7', '#407b83'))


def _clean_text(text: str) -> str:
    return " ".join(_INVALID_XML_TEXT.sub("\ufffd", text).split())


def _character_width(character: str) -> int:
    if category(character) in {"Mn", "Me", "Cf"}:
        return 0
    return 2 if east_asian_width(character) in {"W", "F", "A"} else 1


def _wrap(text: str, columns: int) -> list[str]:
    """Wrap conservatively for mono font fallbacks, including wide glyphs."""
    lines = []
    rest = _clean_text(text)
    while rest:
        width = 0
        split = 0
        for index, character in enumerate(rest):
            width += _character_width(character)
            if width > columns:
                break
            if character == " ":
                split = index
        else:
            lines.append(rest)
            break
        cut = split or index
        lines.append(rest[:cut])
        rest = rest[cut:].lstrip()
    return lines


def _text(x: int, y: int, value: str, size: int, fill: str, *, bold: bool = False) -> str:
    weight = ' font-weight="700"' if bold else ""
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}"{weight}>{escape(value)}</text>'


def _rect(x: int, y: int, width: int, height: int, fill: str) -> str:
    return f'<rect x="{x}" y="{y}" width="{width}" height="{height}" fill="{fill}"/>'


def _card_logo(logo_data: str) -> str:
    if not logo_data:
        return ('<path d="M56 48h12v8h8v12h-8v8H56v-8h-8V56h8z" fill="#273757"/>'
                '<path d="M56 56h12v12H56z" fill="#baf4dc"/>')
    match = _DATA_URL.fullmatch(logo_data) if len(logo_data) <= 4 * _MAX_LOGO_BYTES // 3 + 40 else None
    if not match:
        raise ValueError("logo_data must be a local SVG or PNG base64 data URI")
    mime, payload = match.groups()
    content = b64decode(payload, validate=True)
    if len(content) > _MAX_LOGO_BYTES:
        raise ValueError("logo exceeds the 512 KiB limit")
    _validate_image(mime, content)
    return (f'<image x="34" y="34" width="56" height="56" preserveAspectRatio="xMidYMid meet" '
            f'href="{logo_data}" xlink:href="{logo_data}"/>')


def _progress_bar(y: int, progress: int, colors: dict) -> str:
    label = f"{progress}%"
    accent, ink = colors.get('accent', _GREEN), colors.get('ink', '#f1f5ff')
    blocks = ['<g id="progress">', _text(_PAD, y, "PROGRESS", 19, accent, bold=True),
              _text(529 - len(label) * 13, y, label, 20, ink, bold=True)]
    for index in range(10):
        x = _PAD + index * 51
        blocks.append(_rect(x, y + 9, 45, 9, colors.get('edge', '#283653')))
        percent = min(10, max(0, progress - 10 * index))
        if percent:
            blocks.append(_rect(x, y + 9, (45 * percent + 5) // 10, 9, accent))
    return "".join(blocks) + "</g>"


def _study_badge(y: int, index: int) -> str:
    rank, glow, shade = _BADGE_TIERS[index]
    pips = ''.join(_rect(175 + step * 12, 9, 7, 7, glow if step <= index else '#334562')
                   for step in range(len(_BADGE_TIERS)))
    return (f'<g id="study-badge" transform="translate({_PAD} {y})">'
            f'<path d="M7 0H23V4H28V18H23V23H7V18H2V4H7Z" fill="{shade}" shape-rendering="crispEdges"/>'
            f'<path d="M10 4H20V7H24V15H20V19H10V15H6V7H10Z" fill="{glow}" shape-rendering="crispEdges"/>'
            + _text(40, 19, rank, 21, glow, bold=True) + pips + '</g>')


def _frame(height: int, has_logo: bool, badge: int | None, has_links: bool, colors: dict) -> str:
    lower = height - 4
    rim = _BADGE_TIERS[badge][1] if badge is not None else '#344868'
    frame, panel = colors.get('edge', '#3d527a'), colors.get('panel', '#10192d')
    if has_links:
        edge = (f'<path id="open-link-edge" d="M12 4H548v8h8V{height}H4V12h8Z" fill="{frame}"/>'
                f'<path d="M12 8H548v4h4V{height}H8V12h4Z" fill="{panel}"/>')
        detail = ''
    else:
        edge = (f'<path d="M12 4H548v8h8v{lower - 20}h-8v8H12v-8H4V12h8z" fill="{frame}"/>'
                f'<path d="M12 8H548v4h4v{lower - 20}h-4v4H12v-4H8V12h4z" fill="{panel}"/>')
        detail = (_rect(460, lower - 8, 60, 4, "#293d60") + _rect(524, lower - 8, 8, 4, _BLUE)
                  + _rect(536, lower - 8, 8, 4, _RED))
    return (
        '<g shape-rendering="crispEdges">' + edge
        + f'<path d="M30 24H94v6h6v64h-6v6H30v-6h-6V30h6Z" fill="{rim}"/>'
        + _rect(28, 28, 68, 68, "#f0f4ff" if has_logo else "#182944")
        + _rect(12, 24, 4, 12, _RED)
        + _rect(12, 36, 4, 12, _GREEN)
        + _rect(12, 48, 4, 12, _BLUE)
        + detail
        + '</g>'
    )


def _card_content(card: dict, badge: int | None, colors: dict) -> tuple[list[str], int]:
    title = card["title"]
    language = card.get("language") or ""
    parts = []
    y = 61
    for line in _wrap(title, 25):
        parts.append(_text(_HEADER_X, y, line, 24, colors.get('ink', '#f1f5ff'), bold=True))
        y += 29
    if language and re.search(rf'(?<!\w){re.escape(language)}(?!\w)', title, flags=re.I):
        language = ''  # The card title already names this language.
    for line in _wrap(language, 31):
        parts.append(_text(_HEADER_X, y - 4, line, 19, colors.get('accent', _BLUE), bold=True))
        y += 24
    y = max(y + 3, 116)
    progress = card.get("progress")
    if progress is not None:
        parts.append(_study_badge(y - 16, badge))
        parts.append(_progress_bar(y + 32, progress, colors))
        y += 75
    for line in _wrap(card.get("description") or "", 36):
        parts.append(_text(_PAD, y, line, 22, colors.get('ink', '#d8e3fa')))
        y += 29
    topics = [label for item in card.get("topics") or [] if (label := _clean_text(item))]
    if topics:
        parts.append(_text(_PAD, y + 1, "TOPICS", 18, colors.get('accent', _BLUE), bold=True))
        y += 26
        for line in _wrap(" · ".join(topics), 37):
            parts.append(_text(_PAD, y, line, 21, colors.get('ink', '#b9f6d9')))
            y += 28
    return parts, y + 12


def render_card(card: dict, logo_data: str, thresholds=BADGE_THRESHOLDS, *, has_links: bool = False, colors=None) -> str:
    """Render the card artwork; the enclosing card supplies active links."""
    title = escape(_clean_text(card["title"]))
    if (not isinstance(thresholds, (tuple, list)) or len(thresholds) != 5
            or any(type(value) is not int for value in thresholds) or thresholds[0] != 0
            or thresholds[-1] > 100 or any(a >= b for a, b in zip(thresholds, thresholds[1:]))):
        raise ValueError('badge_thresholds needs five strictly increasing integers starting at 0, ending at or below 100')
    badge = None
    progress = card.get('progress')
    if progress is not None:
        if type(progress) is not int or not 0 <= progress <= 100:
            raise ValueError('progress must be an integer from 0 through 100')
        badge = sum(progress >= threshold for threshold in thresholds) - 1
    colors = colors or {}
    parts, height = _card_content(card, badge, colors)
    return (f'<svg xmlns="{_SVG}" xmlns:xlink="http://www.w3.org/1999/xlink" role="img" '
            f'aria-labelledby="title" width="{_WIDTH}" height="{height}" viewBox="0 0 {_WIDTH} {height}">\n'
            f'<title id="title">{title}</title>\n{_frame(height, bool(logo_data), badge, has_links, colors)}\n{_card_logo(logo_data)}\n'
            f'<g font-family="{_FONT}">\n' + "\n".join(parts) + "\n</g>\n</svg>\n")
