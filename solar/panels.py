"""Draw standalone manga-style profile graphics for README image tags."""

from base64 import b64decode
from html import escape
import re

from solar.cards import (_character_width, _clean_text, _DATA_URL, _FONT, _MAX_LOGO_BYTES,
                         _rect, _SVG, _text, _validate_image, _wrap)

_WIDTH = 510
PANEL_WIDTH = 960
_COLOR = re.compile(r"(?:#[0-9a-fA-F]{3}|#[0-9a-fA-F]{6}|[A-Za-z]+)")
_AVATAR_URL = re.compile(r"data:image/(png|jpeg);base64,([A-Za-z0-9+/]+={0,2})")
_MAX_AVATAR_BYTES = 256 * 1024
_MOTIFS = {
    "BIO": "M0 4h4V0h24v4h4v16h-4v4H16l-8 8v-8H4v-4H0z M7 8v8h4V8z M14 8v8h4V8z M21 8v8h4V8z",
    "ABOUT ME": "M0 2h12v4h8V2h12v24H20v4h-8v-4H0z M4 8v14h8v2h2V10h-2V8z M18 10v14h2v-2h8V8h-8v2z",
    "INTERESTS": "M12 0h4v8h4v4h8v4h-8v4h-4v8h-4v-8H8v-4H0v-4h8V8h4z M26 22h3v4h4v3h-4v4h-3v-4h-4v-3h4z",
    "STATUS": "M0 15h7l5-10h4l4 16 3-6h9v4h-7l-4 8h-4l-4-15-4 7H0z",
}


def _colors(palette: dict) -> dict:
    colors = {name: palette[name] for name in ("panel", "ink", "accent", "muted", "edge")}
    if any(not _COLOR.fullmatch(color) for color in colors.values()):
        raise ValueError("panel palette must use literal colors")
    return colors


def _document(width: int, height: int, label: str, artwork: str, description: str = "") -> str:
    desc = f'<desc id="description">{escape(description)}</desc>\n' if description else ""
    described = ' aria-describedby="description"' if description else ""
    return (f'<svg xmlns="{_SVG}" role="img" aria-labelledby="title"{described} '
            f'width="{width}" height="{height}" viewBox="0 0 {width} {height}">\n'
            f'<title id="title">{escape(label)}</title>\n{desc}'
            f'<g font-family="{_FONT}">\n{artwork}</g>\n</svg>\n')


def _stepped(x: int, y: int, w: int, h: int, color: str) -> str:
    return (f'<path fill="{color}" d="M{x + 6} {y}h{w - 12}v6h6v{h - 12}'
            f'h-6v6h-{w - 12}v-6h-6v-{h - 12}h6z"/>')


def _frame(width: int, height: int, colors: dict) -> str:
    return ('<g shape-rendering="crispEdges">'
            + _stepped(6, 6, width - 7, height - 7, colors["edge"])
            + _stepped(2, 2, width - 8, height - 8, colors["ink"])
            + _stepped(5, 5, width - 14, height - 14, colors["panel"])
            + '</g>\n')


def _columns(text: str) -> int:
    return sum(map(_character_width, text))


def _panel_header(label: list[str], strip_height: int, motif: str, colors: dict) -> str:
    ink, panel, accent, muted = (colors[key] for key in ("ink", "panel", "accent", "muted"))
    caption_width = max(150, max(map(_columns, label), default=0) * 19 + 33)
    return (
        '<defs><pattern id="halftone" width="8" height="8" patternUnits="userSpaceOnUse">'
        f'<path d="M0 0h2v2H0zM4 4h2v2H4z" fill="{muted}"/></pattern></defs>\n'
        '<g shape-rendering="crispEdges">'
        f'<g transform="translate({PANEL_WIDTH - _WIDTH} 0)">'
        + _rect(337, 15, 155, 43, "url(#halftone)")
        + f'<path d="M338 54h38l40-35h-11zM382 54h11l30-26h-5z" fill="{muted}"/>'
        + _stepped(435, 16, 52, 42, ink)
        + _stepped(437, 18, 48, 38, panel)
        + f'<path d="{motif}" transform="translate(445 21)" fill="{accent}" fill-rule="evenodd"/>'
        + '</g>'
        + _stepped(20, 16, caption_width, strip_height, ink)
        + _rect(12, 22, 5, strip_height - 12, accent)
        + '</g>\n'
        + ''.join(_text(34, 48 + 34 * index, line, 31, panel, bold=True)
                  for index, line in enumerate(label))
    )


def render_panel(label: str, lines: list[str], palette: dict) -> str:
    """Render a labeled profile section with a wrapped, expandable body."""
    colors = _colors(palette)
    label = _clean_text(label)
    heading = _wrap(label, 32)
    body = [row for line in lines for row in _wrap(line, 43)]
    header_height = 43 + 34 * max(0, len(heading) - 1)
    first_baseline = 64 + header_height
    height = first_baseline + 42 * max(0, len(body) - 1) + 32
    motif = _MOTIFS.get(label.upper(), _MOTIFS["BIO"])
    artwork = (
        _frame(PANEL_WIDTH, height, colors)
        + _panel_header(heading, header_height, motif, colors)
        + _rect(23, 25 + header_height, PANEL_WIDTH - 45, 2, colors["edge"])
        + ''.join(_text(28, first_baseline + 42 * index, line, 34, colors["ink"])
                  for index, line in enumerate(body))
        + _rect(PANEL_WIDTH - 73, height - 17, 30, 3, colors["muted"])
        + _rect(PANEL_WIDTH - 39, height - 17, 17, 3, colors["accent"])
    )
    return _document(PANEL_WIDTH, height, label, artwork, "\n".join(map(_clean_text, lines)).strip())


def _avatar_is_embedded(avatar: str) -> bool:
    if not isinstance(avatar, str) or len(avatar) > 4 * _MAX_AVATAR_BYTES // 3 + 40:
        return False
    match = _AVATAR_URL.fullmatch(avatar)
    if not match:
        return False
    kind, payload = match.groups()
    try:
        content = b64decode(payload, validate=True)
        if len(content) > _MAX_AVATAR_BYTES:
            return False
        if kind == "jpeg":
            return content.startswith(b"\xff\xd8\xff") and content.endswith(b"\xff\xd9")
        _validate_image("image/png", content)
    except ValueError:
        return False
    return True


def _image(x: int, y: int, size: int, uri: str, fit: str) -> str:
    return (f'<image x="{x}" y="{y}" width="{size}" height="{size}" '
            f'preserveAspectRatio="xMidYMid {fit}" href="{uri}"/>')


def render_identity(username: str, avatar: str, palette: dict) -> str:
    """Render the account handle and its original raster avatar, when available."""
    colors = _colors(palette)
    name = _clean_text(username).lstrip('@')
    handle = f"@{name}" if name else ""
    has_avatar = _avatar_is_embedded(avatar)
    rows = _wrap(handle, 21 if has_avatar else 27)
    height = max(114, 50 + 30 * len(rows))
    artwork = _frame(_WIDTH, height, colors)
    if has_avatar:
        y = (height - 80) // 2
        artwork += (_stepped(18, y - 5, 94, 90, colors["edge"])
                    + _rect(24, y - 2, 84, 84, colors["accent"])
                    + _image(26, y, 80, avatar, "slice"))
    x = 132 if has_avatar else 26
    baseline = height // 2 + 9 - 15 * (len(rows) - 1)
    artwork += ''.join(_text(x, baseline + 30 * index, row, 27, colors["ink"], bold=True)
                       for index, row in enumerate(rows))
    artwork += (_rect(x, height - 23, 22, 4, colors["accent"])
                + _rect(x + 26, height - 23, 12, 4, colors["muted"]))
    return _document(_WIDTH, height, handle, artwork)


def _validate_button_logo(logo: str) -> None:
    match = _DATA_URL.fullmatch(logo) if len(logo) <= 4 * _MAX_LOGO_BYTES // 3 + 40 else None
    if not match:
        raise ValueError("button logo must be an embedded SVG or PNG")
    mime, payload = match.groups()
    content = b64decode(payload, validate=True)
    if len(content) > _MAX_LOGO_BYTES:
        raise ValueError("button logo exceeds the 512 KiB limit")
    _validate_image(mime, content)


def render_button(label: str, palette: dict, logo: str = '') -> str:
    """Render a passive button; the enclosing HTML supplies the link."""
    colors = _colors(palette)
    label = _clean_text(label)
    rows = _wrap(label, 31)
    width = max(155, max(map(_columns, rows), default=0) * 12 + (76 if logo else 44))
    height = 56 + 23 * max(0, len(rows) - 1)
    artwork = _frame(width, height, colors)
    if logo:
        _validate_button_logo(logo)
        y = (height - 28) // 2 - 2
        artwork += _stepped(13, y - 4, 36, 36, "#fff") + _image(17, y, 28, logo, "meet")
    artwork += _rect(width - 16, 14, 5, height - 32, colors["accent"])
    artwork += '<g>' if logo else '<g text-anchor="middle">'
    x = 57 if logo else width // 2 - 2
    artwork += ''.join(_text(x, 32 + 23 * index, row, 19, colors["ink"], bold=True)
                       for index, row in enumerate(rows))
    return _document(width, height, label, artwork + '</g>\n')
