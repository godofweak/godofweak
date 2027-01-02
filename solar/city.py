"""Turn each public contribution day into one pixel-art building or empty plot."""
from calendar import day_abbr, month_abbr
from datetime import date, timedelta
from math import log2
from xml.etree import ElementTree as ET

WIDTH, HEIGHT = 930, 612
GREENS = (('#246847', '#1b5039', '#123629'), ('#39945a', '#267246', '#194c36'),
          ('#64c675', '#389455', '#246540'), ('#a0eb86', '#54b962', '#358246'))


def _node(parent, tag, **attrs):
    return ET.SubElement(parent, tag, {k.replace('_', '-'): str(v) for k, v in attrs.items()})


def _rect(parent, x, y, width, height, color, **attrs):
    return _node(parent, 'rect', x=x, y=y, width=width, height=height, fill=color, **attrs)


def _text(parent, x, y, text, size, color='#e4e9f2', **attrs):
    _node(parent, 'text', x=x, y=y, font_size=size, fill=color, **attrs).text = text


def _poly(parent, points, color, **attrs):
    return _node(parent, 'polygon', points=' '.join(f'{x},{y}' for x, y in points), fill=color, **attrs)


def _project(week, row):
    # 2:1 axes retain crisp, stepped diagonals in the pixel-art projection.
    return 144 + 14 * (week - row), 150 + 7 * (week + row)


def _corners(x, y, run, rise):
    return ((x, y), (x + run, y + rise), (x, y + 2 * rise), (x - run, y + rise))


def _building(plot, x, ground, count):
    # A floor per contribution on ordinary days; pack exceptional days into a bounded skyline.
    floors = count if count <= 8 else min(16, 8 + int(log2(count - 7)))
    height = floors * 5 + 2
    roof, left, right = GREENS[sum(count >= threshold for threshold in (3, 6, 10))]
    plot.set('data-floors', str(floors))
    tower = _node(plot, 'g', data_height=height, **{'class': 'building'})
    base = _corners(x, ground, 9, 4)
    top = tuple((sx, sy - height) for sx, sy in base)
    for a, b, color in ((3, 2, left), (2, 1, right)):
        _poly(tower, (top[a], top[b], base[b], base[a]), color)
    _poly(tower, top, roof)
    brightness = min(.98, .25 + .115 * log2(count + 1))
    for floor in range(floors):
        y = ground + 4 - floor * 5
        _poly(tower, ((x - 7, y), (x - 2, y + 2), (x - 2, y + 4), (x - 7, y + 2)),
              '#c9ffa2', opacity=f'{brightness:.3f}', **{'class': 'window'})


def _plot(grid, day, week, row, count, elapsed):
    known = type(count) is int and count >= 0
    state = 'active' if known and count else 'empty' if known else 'unavailable' if elapsed else 'outside'
    x, y = _project(week, row)
    plot = _node(grid, 'g', data_day=day.isoformat(), data_state=state, data_week=week,
                 data_row=row, data_weekday=day.weekday())
    if known:
        plot.set('data-contributions', str(count))
    hint = f'{count:,} {"contribution" if count == 1 else "contributions"}' if known else (
        'Data unavailable' if elapsed else 'Outside the tracked dates')
    _node(plot, 'title').text = f'{day.isoformat()} · {hint}'
    color = {'active': '#315c49', 'empty': '#3e5054', 'unavailable': '#29364a', 'outside': '#1c293a'}[state]
    _poly(plot, _corners(x, y, 12, 6), color)
    if state == 'active':
        return plot, x, y + 2, count
    return None


def _year_grid(year):
    first, last = date(year, 1, 1), date(year, 12, 31)
    start_row = (first.weekday() + 1) % 7  # Sunday first, as on GitHub.
    columns = ((last - first).days + start_row) // 7 + 1
    if columns == 54:
        # A leap year starting Saturday would otherwise spill into a 54th visual column.
        return first, last, first.weekday(), 0, 53
    return first, last, start_row, 6, columns


def render_city(year: int, counts: dict, created: date, through: date) -> str:
    """Render one projected block plot per day, ordered by calendar week and weekday."""
    root = ET.Element('svg', {'xmlns': 'http://www.w3.org/2000/svg', 'width': str(WIDTH), 'height': str(HEIGHT),
                              'viewBox': f'0 0 {WIDTH} {HEIGHT}', 'role': 'img', 'aria-labelledby': 'title description',
                              'font-family': 'ui-monospace, Consolas, monospace'})
    _node(root, 'title', id='title').text = f'Contribution City — {year}'
    _node(root, 'desc', id='description').text = ('An isometric contribution calendar with seven weekday rows and one column per week. '
                                                'Taller, brighter green towers mean more contributions. Gray plots are zero; '
                                                'dark plots are unavailable or outside the tracked dates.')
    _rect(root, 0, 0, WIDTH, HEIGHT, '#101629', rx=12)
    _rect(root, 2, 2, WIDTH - 4, HEIGHT - 4, 'none', rx=10, stroke='#4c647d')
    _text(root, 20, 35, 'CONTRIBUTION CITY', 25, '#f3d69a', font_weight='bold')
    _text(root, 905, 35, str(year), 26, '#9ae0d5', text_anchor='end', font_weight='bold')
    _text(root, 20, 59, 'GITHUB ACTIVITY / WEEK BY WEEK', 13, '#9eb2c6')
    _text(root, 692, 64, 'LESS', 12, '#9eb2c6')
    for index, color in enumerate(('#3e5054', *(tier[0] for tier in GREENS))):
        _poly(root, _corners(745 + index * 24, 53, 8, 4), color)
    _text(root, 863, 64, 'MORE', 12, '#9eb2c6')
    first, last, offset, start_weekday, columns = _year_grid(year)
    outline = (_project(0, 0), _project(columns, 0), _project(columns, 7), _project(0, 7))
    platform = _node(root, 'g', shape_rendering='crispEdges')
    _poly(platform, outline, '#142239')
    for a, b, color in ((3, 2, '#233850'), (2, 1, '#17253d')):
        x1, y1 = outline[a]
        x2, y2 = outline[b]
        _poly(platform, (outline[a], outline[b], (x2, y2 + 6), (x1, y1 + 6)), color)
    grid = _node(root, 'g', id='city-plots', data_columns=columns, data_rows=7, shape_rendering='crispEdges')
    first_tile = first - timedelta(days=offset)
    towers = []
    # Paint the ground fully before sorting towers from back to front.
    for week in range(columns):
        for row in range(7):
            day = first_tile + timedelta(days=week * 7 + row)
            if not first <= day <= last:
                _poly(grid, _corners(*_project(week, row), 12, 6), '#172133')
                continue
            tower = _plot(grid, day, week, row, counts.get(day.isoformat()), created <= day <= through)
            if tower:
                towers.append(tower)
    for plot, x, y, count in sorted(towers, key=lambda tower: (tower[2], tower[1])):
        grid.remove(plot)
        grid.append(plot)
        _building(plot, x, y, count)
    for row in (1, 3, 5):
        x, y = _project(0, row)
        _text(root, x - 20, y + 10, day_abbr[(start_weekday + row) % 7], 12, '#9eb2c6', text_anchor='end')
    for month in range(1, 13):
        week = ((date(year, month, 1) - first).days + offset) // 7
        x, y = _project(week, 6)
        _text(root, x - 2, y + 30, month_abbr[month].upper(), 15, '#bce8e9', font_weight='bold')
    return ET.tostring(root, encoding='unicode')
