"""Find the rooms in a floor plan image with image processing, not AI guesswork.

Estate-agent plans draw walls as thick dark lines. That makes the geometry measurable:

1. Walls: dark pixels thick enough to be walls (thin text, door arcs and window lines are dropped).
2. Doors and windows are gaps in the walls; closing short straight gaps seals each room.
3. Rooms: the enclosed spaces left between the walls. Their positions and proportions come
   straight from the drawing, so neighbours line up the way they do on paper.
4. Doors: a gap that was sealed between two rooms is a door between them.
5. Floors: each separate wall drawing is one floor. Upper floors are lined up over the floor below
   by finding the shift where their walls sit on the walls beneath (walls stack in real houses).

The AI is only asked to name the numbered rooms and read their printed sizes (see floorplan.py).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageDraw, ImageFont

try:
    import cv2
except ImportError:  # pragma: no cover - reported clearly where it's used
    cv2 = None

WORK_SIZE = 1800  # longest side we analyse at; small plans are enlarged, huge ones reduced


class PlanScanError(Exception):
    """The image doesn't look like a floor plan with clear walls."""


@dataclass
class Region:
    n: int                      # number shown on the marked image, from 1
    drawing: int                # which floor drawing it belongs to, from 0
    x: int                      # bounding box in work-image pixels
    y: int
    w: int
    h: int
    area: int
    mask: np.ndarray = field(repr=False)  # boolean mask of the room, cropped to its box
    marker: tuple[int, int] = (0, 0)


@dataclass
class Drawing:
    index: int
    x: int
    y: int
    w: int
    h: int
    walls: np.ndarray = field(repr=False)  # wall mask cropped to this drawing
    offset: tuple[float, float] = (0.0, 0.0)  # pixels, placing it over the drawing below


@dataclass
class PlanScan:
    image: Image.Image            # the plan at work size
    scale_to_original: float
    wall_thickness: float         # pixels
    regions: list[Region]
    drawings: list[Drawing]
    doors: list[tuple[int, int]]  # pairs of region numbers joined by a door


def _need_cv2() -> None:
    if cv2 is None:
        raise PlanScanError("Install opencv-python-headless to read floor plans.")


def _to_work(image: Image.Image) -> tuple[np.ndarray, Image.Image, float]:
    img = image.convert("RGB")
    scale = WORK_SIZE / max(img.size)
    if abs(scale - 1) > 0.05:
        img = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
    else:
        scale = 1.0
    return np.asarray(img).astype(np.int16), img, scale


def _wall_mask(rgb: np.ndarray) -> tuple[np.ndarray, float]:
    """Dark, unsaturated strokes thick enough to be walls. Returns the mask and the outer wall thickness.

    Thin strokes (door swings, window lines, most text) are removed with a morphological opening
    sized from the walls themselves. Interior walls are often half as thick as outer walls, so the
    opening stays well below the interior wall thickness. Text left inside a room doesn't matter: it
    only makes holes in that room, it can't split it."""
    gray = rgb.mean(axis=2)
    sat = rgb.max(axis=2) - rgb.min(axis=2)
    dark = ((gray < 120) & (sat < 70)).astype(np.uint8)
    if dark.sum() < 50:
        raise PlanScanError("No walls found. Is this a floor plan with dark walls?")
    dist = cv2.distanceTransform(dark, cv2.DIST_L2, 3)
    half = float(np.percentile(dist[dist > 0], 99.5))  # half the thickness of the thickest (outer) walls
    if half < 2:
        raise PlanScanError("The walls are too thin to read. Try a larger or clearer image of the plan.")
    k = max(3, int(round(half * 0.55)))
    walls = cv2.morphologyEx(dark, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(walls, 8)
    min_area = (half * 2) ** 2 * 4
    keep = np.zeros(n, bool)
    keep[1:] = stats[1:, cv2.CC_STAT_AREA] >= min_area
    return keep[lab].astype(np.uint8), half * 2


def _thin(mask: np.ndarray) -> np.ndarray:
    """Zhang-Suen thinning: shrink walls to one-pixel centre lines (vectorised, no extra packages)."""
    img = (mask > 0).astype(np.uint8)
    img = np.pad(img, 1)
    while True:
        changed = False
        for step in (0, 1):
            p2, p3, p4 = img[:-2, 1:-1], img[:-2, 2:], img[1:-1, 2:]
            p5, p6, p7 = img[2:, 2:], img[2:, 1:-1], img[2:, :-2]
            p8, p9 = img[1:-1, :-2], img[:-2, :-2]
            neighbours = [p2, p3, p4, p5, p6, p7, p8, p9]
            b = sum(n.astype(np.int16) for n in neighbours)
            ring = neighbours + [p2]
            a = sum(((ring[i] == 0) & (ring[i + 1] == 1)).astype(np.int16) for i in range(8))
            if step == 0:
                c1, c2 = p2 * p4 * p6, p4 * p6 * p8
            else:
                c1, c2 = p2 * p4 * p8, p2 * p6 * p8
            core = img[1:-1, 1:-1]
            remove = (core == 1) & (b >= 2) & (b <= 6) & (a == 1) & (c1 == 0) & (c2 == 0)
            if remove.any():
                core[remove] = 0
                changed = True
        if not changed:
            return img[1:-1, 1:-1]


_NEIGHBOURS = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def _wall_ends(skeleton: np.ndarray, min_branch: int) -> list[tuple[int, int, int, int]]:
    """Free ends of walls, each with the axis direction it points in: (y, x, dy, dx)."""
    sk = skeleton.astype(np.uint8)
    count = cv2.filter2D(sk, -1, np.ones((3, 3), np.float32), borderType=cv2.BORDER_CONSTANT) - sk
    ends = []
    h, w = sk.shape
    for y, x in zip(*np.nonzero((sk == 1) & (count == 1))):
        # walk back along the wall to find the direction it runs in, and skip tiny spurs
        path = [(y, x)]
        prev, cur = None, (y, x)
        for _ in range(min_branch * 2):
            nxt = [(cur[0] + dy, cur[1] + dx) for dy, dx in _NEIGHBOURS
                   if 0 <= cur[0] + dy < h and 0 <= cur[1] + dx < w and sk[cur[0] + dy, cur[1] + dx]
                   and (cur[0] + dy, cur[1] + dx) != prev and (cur[0] + dy, cur[1] + dx) not in path]
            if len(nxt) != 1:
                break  # reached a junction or the end of a short piece
            prev, cur = cur, nxt[0]
            path.append(cur)
        if len(path) < min_branch:
            continue  # a spur from a wall corner, not a real wall end
        vy, vx = y - path[-1][0], x - path[-1][1]
        if abs(vx) >= 2.5 * abs(vy) and vx:
            ends.append((int(y), int(x), 0, 1 if vx > 0 else -1))
        elif abs(vy) >= 2.5 * abs(vx) and vy:
            ends.append((int(y), int(x), 1 if vy > 0 else -1, 0))
    return ends


def _seal_gaps(walls: np.ndarray, thickness: float) -> np.ndarray:
    """Close doorways and windows: from each free wall end, look straight ahead; if another wall is
    within a doorway's width, the gap between them is an opening, so draw the wall across it.
    Only the gap itself is filled, never the room beside it."""
    longest = int(max(12, min(thickness * 13, max(walls.shape) * 0.16)))  # up to a garage door
    skeleton = _thin(walls)
    sealed = walls.copy()
    t = max(2, int(round(thickness * 0.6)))
    h, w = walls.shape
    for y, x, dy, dx in _wall_ends(skeleton, min_branch=max(3, int(thickness * 0.8))):
        # step out of this wall's own end first
        k = 1
        while k < longest and 0 <= y + dy * k < h and 0 <= x + dx * k < w and walls[y + dy * k, x + dx * k]:
            k += 1
        start = k
        while k < longest and 0 <= y + dy * k < h and 0 <= x + dx * k < w and not walls[y + dy * k, x + dx * k]:
            k += 1
        if k >= longest or not (0 <= y + dy * k < h and 0 <= x + dx * k < w) or k - start < 2:
            continue
        cv2.line(sealed, (int(x + dx * start), int(y + dy * start)), (int(x + dx * k), int(y + dy * k)), 1, t)
    return sealed


def _drawings(rgb: np.ndarray, walls: np.ndarray, thickness: float) -> list[tuple]:
    """Each separate building outline is one floor drawing. Found from everything that isn't paper
    (walls and room fills), joined up, so a floor stays one piece even where walls have gaps."""
    gray = rgb.mean(axis=2)
    ink = ((gray < 236) | (walls > 0)).astype(np.uint8)
    k = int(thickness * 1.5) | 1
    joined = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones((k, k), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(joined, 8)
    found = []
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        wall_px = int(walls[y:y + h, x:x + w][lab[y:y + h, x:x + w] == i].sum())
        if w * h < walls.size * 0.02 or wall_px < thickness * thickness * 20:
            continue  # captions, logos and the small print are not floors
        blob = (lab[y:y + h, x:x + w] == i).astype(np.uint8)
        found.append((x, y, w, h, (blob > 0) & (walls[y:y + h, x:x + w] > 0), _filled(blob)))
    found.sort(key=lambda d: (d[0], d[1]) if _side_by_side(found) else (d[1], d[0]))
    return found


def _filled(blob: np.ndarray) -> np.ndarray:
    """The building's footprint: the outline with every enclosed hole filled in. Windows and wide
    doors in outer walls then can't let a room 'leak' into the outside."""
    padded = cv2.copyMakeBorder(blob, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0)
    outside = padded.copy()
    mask = np.zeros((padded.shape[0] + 2, padded.shape[1] + 2), np.uint8)
    cv2.floodFill(outside, mask, (0, 0), 2)
    return (outside[1:-1, 1:-1] != 2)


def _side_by_side(found) -> bool:
    if len(found) < 2:
        return True
    xs = [d[0] + d[2] / 2 for d in found]
    ys = [d[1] + d[3] / 2 for d in found]
    return (max(xs) - min(xs)) >= (max(ys) - min(ys))


def _colour_keys(rgb: np.ndarray) -> np.ndarray:
    """A label per pixel for its fill colour. Plans without room colours give one key everywhere."""
    smooth = cv2.medianBlur(rgb.astype(np.uint8), 5).astype(np.int32)
    q = smooth // 40
    return q[..., 0] * 64 + q[..., 1] * 8 + q[..., 2]


def _split_by_colour(component: np.ndarray, keys: np.ndarray, min_area: float) -> list[np.ndarray]:
    """Split one walled-in space where its fill colour changes (two rooms joined by an unsealed door).
    Small coloured bits, such as worktops, wardrobes and stairs, are folded into the piece around them,
    so fixtures never become rooms of their own."""
    ys, xs = np.nonzero(component)
    if len(xs) < min_area * 2:
        return [component]
    values, counts = np.unique(keys[component], return_counts=True)
    big = [v for v, c in zip(values, counts) if c >= min_area]
    if len(big) < 2:
        return [component]
    pieces = []
    for v in big:
        m = (component & (keys == v)).astype(np.uint8)
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        n, lab, stats, _ = cv2.connectedComponentsWithStats(m, 4)
        for i in range(1, n):
            if stats[i, cv2.CC_STAT_AREA] >= min_area:
                pieces.append(lab == i)
    if len(pieces) < 2:
        return [component]
    # hand every leftover pixel to the nearest big piece
    owner = np.zeros(component.shape, np.int32)
    for k, p in enumerate(pieces, start=1):
        owner[p & component & (owner == 0)] = k
    dist_to = []
    for k in range(1, len(pieces) + 1):
        dist_to.append(cv2.distanceTransform((owner != k).astype(np.uint8), cv2.DIST_L2, 3))
    nearest = np.argmin(np.stack(dist_to), axis=0) + 1
    owner[component & (owner == 0)] = nearest[component & (owner == 0)]
    return [(owner == k) & component for k in range(1, len(pieces) + 1)]


def _regions(sealed: np.ndarray, drawings, thickness: float, rgb: np.ndarray | None = None) -> tuple[list[Region], np.ndarray]:
    """Rooms are the walled-in spaces. The space that reaches the edge of the image is outside."""
    owner_of = np.full(sealed.shape, -1, np.int16)
    for k, (x, y, w, h, _walls, ink_fill) in enumerate(drawings):
        owner_of[y:y + h, x:x + w][ink_fill] = k
    space = (sealed == 0).astype(np.uint8)
    n, lab0, stats0, _ = cv2.connectedComponentsWithStats(space, 4)
    h_img, w_img = sealed.shape
    min_area = max((thickness * 3) ** 2, sealed.size * 0.0006)
    keys = _colour_keys(rgb) if rgb is not None else None

    pieces = []
    for i in range(1, n):
        x, y, w, h, area = stats0[i]
        if area < min_area or x <= 0 or y <= 0 or x + w >= w_img or y + h >= h_img:
            continue  # too small, or it reaches the edge of the image: outside the building
        sub = lab0[y:y + h, x:x + w] == i
        parts = _split_by_colour(sub, keys[y:y + h, x:x + w], min_area) if keys is not None else [sub]
        for part in parts:
            ys, xs = np.nonzero(part)
            if len(xs) < min_area:
                continue
            px, py = x + xs.min(), y + ys.min()
            pw, ph = xs.max() - xs.min() + 1, ys.max() - ys.min() + 1
            if min(pw, ph) < thickness * 1.5:
                continue  # slivers between walls
            owners = owner_of[y + ys, x + xs]
            owners = owners[owners >= 0]
            owner = int(np.bincount(owners).argmax()) if len(owners) else -1
            if owner < 0:
                continue
            mask = part[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
            pieces.append((owner, int(px), int(py), int(pw), int(ph), int(len(xs)), mask))

    row = max(8, int(thickness * 4))
    pieces.sort(key=lambda r: (r[0], (r[2] + r[4] // 3) // row, r[1]))
    regions = []
    lab = np.zeros(sealed.shape, np.int32)
    for n_, (owner, x, y, w, h, area, mask) in enumerate(pieces, start=1):
        regions.append(Region(n=n_, drawing=owner, x=x, y=y, w=w, h=h, area=area, mask=mask))
        lab[y:y + h, x:x + w][mask] = n_
    return regions, lab


def _doors(walls: np.ndarray, sealed: np.ndarray, regions: list[Region], lab: np.ndarray, thickness: float):
    """A sealed gap with a room on each side is a door between them."""
    gaps = ((sealed > 0) & (walls == 0)).astype(np.uint8)
    region_of = np.zeros(lab.shape, np.int32)
    for r in regions:
        sub = region_of[r.y:r.y + r.h, r.x:r.x + r.w]
        sub[r.mask] = r.n
    n, glab, stats, _ = cv2.connectedComponentsWithStats(gaps, 8)
    reach = int(thickness) + 2
    pairs: set[tuple[int, int]] = set()
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if max(w, h) < thickness * 1.5:
            continue  # tiny chink, not an opening
        x0, y0 = max(0, x - reach), max(0, y - reach)
        x1, y1 = min(lab.shape[1], x + w + reach), min(lab.shape[0], y + h + reach)
        zone = cv2.dilate((glab[y0:y1, x0:x1] == i).astype(np.uint8), np.ones((reach * 2 + 1,) * 2, np.uint8))
        touching = set(np.unique(region_of[y0:y1, x0:x1][zone > 0])) - {0}
        if len(touching) == 2:
            a, b = sorted(touching)
            pairs.add((int(a), int(b)))
    return sorted(pairs)


def _align(drawings: list[Drawing]) -> None:
    """Place each upper floor where its walls best sit on the walls of the floor below."""
    if len(drawings) < 2:
        return
    base = drawings[0]
    step = max(1, max(base.w, base.h) // 220)
    base_small = base.walls[::step, ::step].astype(np.uint8)
    dist_to_wall = cv2.distanceTransform((1 - base_small).astype(np.uint8), cv2.DIST_L2, 3)
    bh, bw = base_small.shape
    for upper in drawings[1:]:
        small = upper.walls[::step, ::step]
        ys, xs = np.nonzero(small)
        if len(xs) == 0:
            continue
        if len(xs) > 4000:
            pick = np.linspace(0, len(xs) - 1, 4000).astype(int)
            xs, ys = xs[pick], ys[pick]
        uh, uw = small.shape
        best, best_score = (0, 0), float("inf")

        def score(ox: int, oy: int) -> float:
            px, py = xs + ox, ys + oy
            inside = (px >= 0) & (py >= 0) & (px < bw) & (py < bh)
            if inside.mean() < 0.85:
                return float("inf")  # upper floors don't hang far outside the floor below
            d = np.full(len(px), 40.0)
            d[inside] = dist_to_wall[py[inside], px[inside]]
            return float(np.minimum(d, 40).mean())

        coarse = 3
        for oy in range(-uh // 4, bh - uh + uh // 4 + 1, coarse):
            for ox in range(-uw // 4, bw - uw + uw // 4 + 1, coarse):
                s = score(ox, oy)
                if s < best_score:
                    best, best_score = (ox, oy), s
        cx, cy = best
        for oy in range(cy - coarse, cy + coarse + 1):
            for ox in range(cx - coarse, cx + coarse + 1):
                s = score(ox, oy)
                if s < best_score:
                    best, best_score = (ox, oy), s
        # offset of the upper drawing's top-left from the base drawing's top-left, in work pixels
        upper.offset = (best[0] * step, best[1] * step)


def _place_markers(regions: list[Region], thickness: float) -> None:
    """Put each number badge in the room's top-left area, clear of the centred room label."""
    for r in regions:
        dist = cv2.distanceTransform(r.mask.astype(np.uint8), cv2.DIST_L2, 3)
        radius = max(10, int(thickness * 1.2))
        ys, xs = np.nonzero(dist >= min(radius + 2, dist.max()))
        if len(xs) == 0:
            r.marker = (r.x + r.w // 2, r.y + r.h // 2)
            continue
        i = int(np.argmin(xs + ys))  # closest usable point to the top-left corner
        r.marker = (r.x + int(xs[i]), r.y + int(ys[i]))


def scan_plan(image: Image.Image) -> PlanScan:
    _need_cv2()
    rgb, work, scale = _to_work(image)
    walls, thickness = _wall_mask(rgb)
    sealed = _seal_gaps(walls, thickness)
    found = _drawings(rgb, walls, thickness)
    if not found:
        raise PlanScanError("No floor drawings found in the image.")
    regions, lab = _regions(sealed, found, thickness, rgb)
    if len(regions) < 2:
        raise PlanScanError("Too few rooms found. The plan may be too small, blurred or hand-drawn.")
    doors = _doors(walls, sealed, regions, lab, thickness)
    drawings = [Drawing(index=k, x=int(d[0]), y=int(d[1]), w=int(d[2]), h=int(d[3]), walls=d[4]) for k, d in enumerate(found)]
    _align(drawings)
    _place_markers(regions, thickness)
    return PlanScan(image=work, scale_to_original=scale, wall_thickness=thickness,
                    regions=regions, drawings=drawings, doors=doors)


def _font(size: int):
    for name in ("DejaVuSans-Bold.ttf", "arialbd.ttf", "Arial Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def marked_image(scan: PlanScan) -> Image.Image:
    """The plan with each found room outlined and numbered, for the AI to name."""
    img = scan.image.copy()
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    radius = max(12, int(scan.wall_thickness * 1.3))
    font = _font(int(radius * 1.25))
    for r in scan.regions:
        draw.rectangle((r.x, r.y, r.x + r.w, r.y + r.h), outline=(220, 30, 60, 200), width=max(2, radius // 6))
    for r in scan.regions:
        cx, cy = r.marker
        draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=(220, 30, 60, 235))
        draw.text((cx, cy), str(r.n), font=font, fill=(255, 255, 255, 255), anchor="mm")
    letters = "ABCDEFGH"
    for d in scan.drawings:
        draw.text((d.x + d.w / 2, max(0, d.y - radius * 2.2)), f"Drawing {letters[d.index]}",
                  font=font, fill=(30, 60, 200, 255), anchor="mm")
    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    return img
