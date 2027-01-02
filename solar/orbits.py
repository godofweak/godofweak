"""Render the SOLAR PROFILE orbital scene as standalone SVG."""

import colorsys
import math
import random
import re
import xml.etree.ElementTree as ET


WIDTH, HEIGHT = 960, 510
INK = "#f5f8ff"
MUTED = "#aebfe1"
TEAL = "#79e9dc"
FONT = "ui-monospace, Consolas, monospace"
SUN_X, SUN_Y = 480, 260
TRACKS = ((132, 56), (188, 73), (246, 87), (308, 106), (384, 122))
# Track index and start angle. The first few slots stay balanced at small caps;
# the remaining slots avoid the initial planets and reserve room for labels.
SLOTS = ((4, 196), (3, 19), (4, -32), (2, 145), (3, -125), (1, 5),
         (4, 102), (2, 64), (1, -61), (0, 170), (4, 140), (3, -96))
PLANET_BASES = (0.53, 0.08, 0.75, 0.40, 0.96, 0.10, 0.57, 0.82, 0.48, 0.04, 0.30, 0.66)

IMAGE_TYPES = ("data:image/jpeg;", "data:image/jpg;", "data:image/png;")
LOGO_TYPES = (*IMAGE_TYPES, "data:image/svg+xml;", "data:image/svg+xml,", "data:image/webp;")
STREAK_TIERS = (
    ("white", "#f5f8ff"), ("blue", "#70bcff"), ("green", "#71eeb2"),
    ("gold", "#ffc968"), ("red", "#ff768e"),
)
EMOJI = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27bf\u200d\u20e3\ufe0e\ufe0f\u00a9\u00ae\u203c\u2049\u2122\u2139\u2b50\u2b55]")


def _svg(parent, tag, **attributes):
    return ET.SubElement(parent, tag, {key.replace("_", "-"): str(value) for key, value in attributes.items()})


def _text(parent, x, y, content, size=12, color=INK, **attributes):
    node = _svg(parent, "text", x=x, y=y, fill=color, font_size=size, **attributes)
    node.text = content
    return node


def _starfield(root, activity, seed):
    streak = activity.get("streak")
    known = type(streak) is int and streak >= 0
    glow = _svg(_svg(root, "defs"), "filter", id="streak-glow", x="-3%", y="-5%", width="106%", height="110%")
    _svg(glow, "feGaussianBlur", stdDeviation="2", result="heat")
    merge = _svg(glow, "feMerge")
    _svg(merge, "feMergeNode", **{"in": "heat"})
    _svg(merge, "feMergeNode", **{"in": "SourceGraphic"})
    sky = _svg(root, "g", id="starfield", aria_hidden="true")
    dots = _svg(sky, "g", id="streak-dots", filter="url(#streak-glow)")
    positions = random.Random(f"{seed}:streak-sky")
    locations = [(40 + column * 88 + positions.randint(0, 76), 87 + row * 34 + positions.randint(0, 27))
                 for row in range(10) for column in range(10)]
    positions.shuffle(locations)  # Earlier upgrades are dispersed instead of sweeping across the sky.
    rng = random.Random(f"{seed}:streak-heat")
    for index, (x, y) in enumerate(locations):
        tier = (min(streak, 500) - index - 1) // 100 if known else -1
        label, color = STREAK_TIERS[tier] if tier >= 0 else ("empty", "#34496f")
        heat = rng.random()
        warmth = .76 + heat * .23 if tier >= 0 else .28 + heat * .28
        duration = 4.8 + index * .069 + rng.uniform(0, .065)
        dot = _svg(dots, "circle", cx=x, cy=y, r=f"{rng.uniform(1.4, 3.1):.2f}",
                   fill=color, opacity=f"{warmth:.2f}", data_position=index + 1, data_tier=label)
        _svg(dot, "animate", attributeName="opacity", values=f"{warmth * .64:.2f};{warmth:.2f};{warmth * .64:.2f}",
             calcMode="spline", keyTimes="0;.5;1", keySplines=".42 0 .58 1;.42 0 .58 1",
             dur=f"{duration:.3f}s", begin=f"{-rng.uniform(0, duration):.3f}s", repeatCount="indefinite")


def _tier_legend(root, activity):
    legend = _svg(root, "g", id="star-legend", font_family=FONT)
    _text(legend, 44, 483, "DAYS PER STAR", 16, MUTED)
    for index, (label, color) in enumerate(STREAK_TIERS, 1):
        _text(legend, 89 + index * 101, 483, f"{label.title()} {index}", 17, color)
    streak = activity.get("streak")
    if type(streak) is int and streak > 500:
        _text(legend, 914, 483, f"+{streak - 500:,} overflow days", 15, STREAK_TIERS[-1][1],
              id="streak-overflow", text_anchor="end")


def _streak_status(streak):
    if type(streak) is not int or streak < 0:
        return "Unavailable"
    return f"{streak:,} {'day' if streak == 1 else 'days'}"


def _clean(value):
    # ElementTree escapes markup, but XML 1.0 forbids most controls and surrogates.
    return "".join(char for char in str(value) if char in "\t\n\r" or
                   " " <= char <= "\ud7ff" or "\ue000" <= char <= "\ufffd" or char >= "\U00010000")


def _ellipsize(text, limit):
    return text if len(text) <= limit else text[:limit - 1] + "…"


def project_excluded(config, name):
    """Compare canonical project slugs without changing account-level activity."""
    owner = config.get("username", "")

    def slug(value):
        value = value.strip().casefold()
        return value if "/" in value else f"{owner.casefold()}/{value}"

    candidate = slug(name)
    return candidate == slug(owner) or any(candidate == slug(item) for item in (config.get("exclude_repos") or ())
                                          if isinstance(item, str))


def is_project(config, repo):
    name = repo.get('name')
    return (bool(name) and not repo.get('fork') and not repo.get('archived')
            and repo.get('size') != 0 and not project_excluded(config, name))


def _select_repositories(config, repos):
    cap = max(0, min(len(SLOTS), int(config.get("max_planets", len(SLOTS)))))
    by_name = {repo["name"].casefold(): repo for repo in repos if is_project(config, repo)}
    selected = {}
    for kind in ("major", "minor"):
        for name in config.get(f"{kind}_repos") or ():
            key = name.casefold()
            if key in by_name:
                selected.setdefault(key, (by_name[key], kind))

    def rank(repo):
        return (-(repo.get("stargazers_count") or 0), -(repo.get("forks_count") or 0),
                -(repo.get("size") or 0), repo["name"].casefold())

    for repo in sorted(by_name.values(), key=rank):
        selected.setdefault(repo["name"].casefold(), (repo, "auto"))
    return list(selected.values())[:cap]


def _frame(root, name, username, count):
    defs = _svg(root, "defs")
    gradient = _svg(defs, "radialGradient", id="space", cx="50%", cy="40%", r="65%")
    for offset, color in (("0", "#192044"), (".65", "#0c132d"), ("1", "#070d21")):
        _svg(gradient, "stop", offset=offset, stop_color=color)
    _svg(root, "rect", x=0, y=0, width=WIDTH, height=HEIGHT, rx=18, fill="url(#space)")
    _svg(root, "rect", x=1, y=1, width=WIDTH - 2, height=HEIGHT - 2, rx=18, fill="none", stroke="#354367")
    _svg(root, "path", d="M26 77h908 M26 452h908", fill="none", stroke="#344367")
    _svg(root, "path", d="M25 38V24h15 M920 24h15v14 M25 476v14h14 M921 490h14v-14",
         fill="none", stroke="#6282a4", opacity=".75")
    headings = _svg(root, "g", font_family=FONT)
    _text(headings, 44, 31, "SOLAR PROFILE  /  ORBITAL ATLAS", 11, TEAL, letter_spacing="1.5")
    _text(headings, 44, 59, _ellipsize(name, 40), 24, INK, font_weight="700")
    if username and username != name:
        _text(headings, 914, 31, _ellipsize(f"@{username}", 35), 11, MUTED, text_anchor="end")
    _text(headings, 914, 56, f"{count:02} REPOSITORY {'PLANET' if count == 1 else 'PLANETS'}", 11,
          INK, text_anchor="end", letter_spacing="1.2")
    return defs



def _events(activity):
    fields = ("date", "repo", "type")
    return sorted((tuple(_clean(event[key]) for key in fields) for event in activity.get("events", [])
                   if all(event.get(key) for key in fields)), reverse=True)


def _comets(root, events, seed):
    if not events:
        return
    event_date, repo, event_type = events[0]
    rng = random.Random(f"{seed}:comet:{event_date}:{repo}:{event_type}")
    comet = _svg(root, "g", id="activity-comets", transform=f"translate(780 {rng.randint(156, 195)}) rotate(-19)",
                 data_event_repo=repo, data_event_type=event_type)
    _svg(comet, "title").text = f"{event_type} · {repo}"
    tail = _svg(comet, "g", opacity="0")
    _svg(tail, "path", d="M-54 3L-12 -1 -1 -2 2 0 -2 2Z", fill="#e098a7", opacity=".50")
    _svg(tail, "path", d="M-28 1L-5 -1 0 0 -4 1Z", fill="#ffe1bd")
    _svg(tail, "path", d="M0 -3l3 3 -3 3 -3 -3Z", fill="#ffead6")
    phase = dict(keyTimes="0;.72;.76;.82;.88;.91;1", dur="32s", repeatCount="indefinite")
    _svg(tail, "animateTransform", attributeName="transform", type="translate",
         values="-175 0;-175 0;-150 0;-65 0;37 0;65 0;65 0", **phase)
    _svg(tail, "animate", attributeName="opacity", values="0;0;.8;.92;.4;0;0", **phase)


def _tracks(root):
    group = _svg(root, "g", id="orbit-tracks", fill="none", aria_hidden="true")
    for index, (rx, ry) in enumerate(TRACKS):
        _svg(group, "ellipse", id=f"orbit-{index}", cx=SUN_X, cy=SUN_Y, rx=rx, ry=ry, data_orbit=index,
             stroke="#5e73a5", stroke_width="1", opacity=".59" if index % 2 == 0 else ".42",
             stroke_dasharray="2 4" if index in (1, 3) else "none")
    for offset in (-1, 1):
        for rx, _ in TRACKS:
            x = SUN_X + rx * offset
            _svg(group, "path", d=f"M{x-3} {SUN_Y}h6m-3 -3v6", stroke="#80a0bd", opacity=".62")


def _embedded(url, types):
    # These are verified data URLs supplied by the caller, never remote image links.
    return isinstance(url, str) and url.startswith(types) and bool(url.partition(",")[2])


def _image(parent, url, **attributes):
    return _svg(parent, "image", **{"xlink:href": url, **attributes})


def _sun(root, defs, avatar, seed):
    sun = _svg(root, "g", id="profile-sun", transform=f"translate({SUN_X} {SUN_Y})")
    _svg(sun, "title").text = "Profile sun"
    _svg(sun, "circle", r=71, fill="#e79a5c", opacity=".07")
    _svg(sun, "circle", r=66, fill="none", stroke="#e89d62", opacity=".55", stroke_dasharray="1 7")
    _pixel_sphere(sun, 102, 0.115, 0, random.Random(f"{seed}:sun"))
    if _embedded(avatar, IMAGE_TYPES):
        clip = _svg(defs, "clipPath", id="sun-photo-mask")
        _svg(clip, "circle", r=37)
        _svg(sun, "circle", r=39, fill="#281b33", stroke="#fff0a8", stroke_width="1.6")
        _image(sun, avatar, id="sun-avatar", x=-37, y=-37, width=74, height=74,
               clip_path="url(#sun-photo-mask)", preserveAspectRatio="xMidYMid slice")


def _surface_level(style, x, y, phase, craters):
    if style == 0:  # Cloud bands, including smaller shear waves.
        return .16 * math.sin(y * .83 + math.sin(x * .30 + phase)) + .08 * math.cos(y * 1.62 - x * .19)
    if style == 1:  # Impact craters with a raised edge and darker center.
        for cx, cy, radius in craters:
            distance = math.hypot(x - cx, y - cy)
            if distance < radius:
                return .13 if distance > radius - 1.1 else -.18
        return .06 * math.cos(x * 1.1 - y * .82 + phase)
    # Irregular continents or ice sheets.
    height = math.sin(x * .43 + math.cos(y * .51 + phase)) + math.sin(y * .55 - x * .24 + phase)
    return .15 if height > .6 else (-.15 if height < -.8 else .01)


def _pixel_sphere(parent, diameter, hue, style, rng):
    # Paint on a small square grid, but run-length encode rows into paths by color.
    radius = 13 if diameter < 80 else 19
    step = diameter / (2 * radius)
    craters = [(rng.uniform(-9, 9), rng.uniform(-8, 8), rng.uniform(1.7, 4)) for _ in range(8)]
    phase = rng.uniform(0, math.tau)
    colors = [colorsys.hls_to_rgb((hue + (7 - level) * .006) % 1, .17 + level * .085, .73)
              for level in range(9)]
    paths = [[] for _ in colors]
    for y in range(-radius, radius):
        row = []
        for x in range(-radius, radius):
            nx, ny = (x + .5) / radius, (y + .5) / radius
            depth = 1 - nx * nx - ny * ny
            level = None
            if depth >= 0:
                light = .72 * math.sqrt(depth) - .46 * nx - .43 * ny
                surface = _surface_level(style, x, y, phase, craters)
                level = max(0, min(8, round(1.75 + 6 * (light + surface + rng.uniform(-.085, .085)))))
                if depth < .12 and nx + ny > .1:
                    level = max(1, level)  # Fine reflected light on the dark limb.
            row.append(level)
        start = 0
        for end, level in enumerate([*row[1:], None], 1):
            if level != row[start]:
                if row[start] is not None:
                    run = end - start
                    paths[row[start]].append(f"M{start - radius} {y}h{run}v1h-{run}z")
                start = end
    art = _svg(parent, "g", shape_rendering="crispEdges", transform=f"scale({step:.6f})", aria_hidden="true")
    for color, commands in zip(colors, paths):
        if commands:
            fill = "#" + "".join(f"{round(channel * 255):02x}" for channel in color)
            _svg(art, "path", d="".join(commands), fill=fill)


def _language_usage(repo):
    languages = [(language, count) for language, count in (repo.get("languages") or {}).items()
                 if type(count) is int and count > 0]
    return sorted(languages, key=lambda entry: (-entry[1], entry[0].casefold(), entry[0]))


def _satellites(planet, diameter, usage, logos):
    available = [(language, count, logos.get(language)) for language, count in usage
                 if _embedded(logos.get(language), LOGO_TYPES)]
    if not available:
        return
    group = _svg(planet, "g", **{"class": "language-satellites"})
    ring = diameter * 2 / 3 + 5
    maximum = min(diameter / 3, 1.8 * ring / len(available))
    highest = usage[0][1]  # Missing artwork must not inflate any remaining language.
    for index, (language, count, url) in enumerate(available):
        fraction = (index + .5) / len(available)
        angle = (fraction - .25) * math.tau
        x, y = ring * math.cos(angle), ring * math.sin(angle)
        size = maximum * (count / highest)
        language = _clean(language)
        arc = f"A{ring:.4f} {ring:.4f} 0 1 1"
        icon = _on_orbit(group, f"translate({x:.4f} {y:.4f})",
                         dict(path=f"M0 0 {arc} {-2*x:.4f} {-2*y:.4f} {arc} 0 0",
                              dur="24s", repeatCount="indefinite", calcMode="paced"))
        _svg(icon, "title").text = f"{language}: {count:,} bytes"
        rim = min(size * .08, 1)
        _svg(icon, "circle", r=(size - rim) / 2, fill="#f1f5ff", stroke="#7890ba", stroke_width=rim)
        _image(icon, url, x=-size / 2, y=-size / 2, width=size, height=size, image_rendering="auto",
               data_language=language, data_bytes=count, preserveAspectRatio="xMidYMid meet")


def _on_orbit(group, position, motion):
    home = _svg(group, "g", transform=position)
    moving = _svg(home, "g")
    _svg(moving, "animateMotion", **motion)
    return moving


def _planet_diameter(repo, kind, scale=1):
    lower, upper = {"major": (47, 59), "minor": (24, 35), "auto": (24, 59)}[kind]
    # Log scaling makes small releases visible without one large repo dominating.
    weight = math.log1p(max(0, repo.get("size", 0))) / 18
    weight += math.log1p(max(0, repo.get("stargazers_count", 0) + repo.get("forks_count", 0))) / 12
    return round(lower + (upper - lower) * min(1, weight * scale), 2)


def _planet(root, repo, kind, index, seed, logos, growth_scale):
    track, angle = SLOTS[index]
    rx, ry = TRACKS[track]
    rng = random.Random(f"{seed}:planet:{repo['name']}")
    theta = math.radians(angle + rng.uniform(-1.7, 1.7))
    dx, dy = rx * math.cos(theta), ry * math.sin(theta)
    diameter = _planet_diameter(repo, kind, growth_scale)
    radius = diameter / 2
    name = _clean(repo["name"])
    planet = _svg(root, "g", data_repo=name, data_track=f"orbit-{track}", data_diameter=f"{diameter:.2f}")
    _svg(planet, "title").text = name
    usage = _language_usage(repo)
    _svg(planet, "desc").text = ("Languages: " + "; ".join(f"{_clean(language)}: {count:,} bytes" for language, count in usage)
                                 if usage else "Language byte counts unavailable.")
    # Relative path starts at the static position and completes one full ellipse.
    arc = f"A{rx} {ry} 0 1 1"
    position = f"translate({SUN_X + dx:.3f} {SUN_Y + dy:.3f})"
    motion = dict(path=f"M0 0 {arc} {-2*dx:.4f} {-2*dy:.4f} {arc} 0 0", dur=f"{75 + track * 19}s",
                  repeatCount="indefinite", calcMode="paced")
    moving = _on_orbit(planet, position, motion)
    _svg(moving, "circle", r=f"{radius + 1.4:.2f}", fill="#131934", stroke="#a6b4d5", stroke_opacity=".38")
    _pixel_sphere(moving, diameter, PLANET_BASES[index], index % 3, rng)
    if index in (0, 3, 6):
        ring = _svg(moving, "g", transform="rotate(-14)", fill="none")
        ring_rx, ring_ry = radius * 1.38, radius * .28
        _svg(ring, "path", d=f"M{-ring_rx:.2f} 0A{ring_rx:.2f} {ring_ry:.2f} 0 0 0 {ring_rx:.2f} 0",
             stroke="#e2dbff", stroke_width="1.4", opacity=".74")
    _satellites(moving, diameter, usage, logos)

    # Draw labels above the whole planet layer so sprites cannot obscure them.
    overlay = ET.Element("g", {"data-repo-label": name})
    moving_label = _on_orbit(overlay, position, motion)
    label = _ellipsize(name, 17)
    label_width = len(label) * 7 + 12
    _svg(moving_label, "rect", x=-label_width / 2, y=f"{radius + 8:.2f}", width=label_width, height=17,
         rx=3, fill="#0b132b", stroke="#3b4e74")
    _text(moving_label, 0, f"{radius + 20:.2f}", label, 11, text_anchor="middle", font_family=FONT)
    return overlay


def render_orbits(config: dict, repos: list[dict], profile: dict, activity: dict,
                  avatar_data: str, logos: dict[str, str]) -> str:
    """Render a profile scene from the supplied data."""
    username = _clean(config.get("username") or profile.get("login") or "")
    name = " ".join(EMOJI.sub("", _clean(profile.get("name") or "")).split()) or username or "Solar Profile"
    seed = config.get("seed", 0)
    planets = _select_repositories(config, repos)
    events = _events(activity) if config.get('comets', True) else []
    show_stars = config.get('streak_stars', True)
    if not config.get('satellites', True):
        logos = {}
    root = ET.Element("svg", {"xmlns": "http://www.w3.org/2000/svg", "xmlns:xlink": "http://www.w3.org/1999/xlink",
                             "width": str(WIDTH), "height": str(HEIGHT), "viewBox": f"0 0 {WIDTH} {HEIGHT}",
                             "role": "img", "aria-labelledby": "scene-title scene-desc"})
    _svg(root, "title", id="scene-title").text = f"{name} — Solar Profile"
    names = ", ".join(_clean(repo["name"]) for repo, _ in planets)
    track_summary = f"Repository planets: {names}." if names else "No repository planets."
    accessible = [track_summary]
    if show_stars:
        accessible.append(f"Contribution streak: {_streak_status(activity.get('streak'))}.")
    if events:
        accessible.append("The latest public event can appear as a comet.")
    _svg(root, "desc", id="scene-desc").text = ' '.join(accessible)
    defs = _frame(root, name, username, len(planets))
    if show_stars:
        _starfield(root, activity, seed)
    _tracks(root)
    _comets(root, events, seed)
    _sun(root, defs, avatar_data, seed)
    sprites = _svg(root, "g", id="repository-planets")
    labels = _svg(root, "g", id="planet-labels", pointer_events="none", aria_hidden="true")
    for index, (repo, kind) in enumerate(planets):
        labels.append(_planet(sprites, repo, kind, index, seed, logos, config.get('growth_scale', 1)))
    if any(image.get("data-language") for image in root.iter("image")):
        _text(root, 44, 443, "SATELLITES  /  LANGUAGE BYTES", 10, MUTED, font_family=FONT, letter_spacing=".8")
    if show_stars:
        _tier_legend(root, activity)
    return ET.tostring(root, encoding="unicode")
