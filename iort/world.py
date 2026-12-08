"""A randomized apartment: rooms, walls with door gaps, furniture, an occupancy grid,
A* paths and 2D LiDAR raycasting.

Coordinates are metres in the map frame, origin at the south-west corner.
"""

import heapq
import math

import numpy as np

RES = 0.05  # occupancy grid resolution (m)

# Room template (x0, y0, x1, y1) in a 10 x 8 m flat, scaled per home.
TEMPLATE = {
    "living": (0.0, 0.0, 5.5, 4.5),
    "kitchen": (5.5, 0.0, 10.0, 4.5),
    "hall": (0.0, 4.5, 3.0, 8.0),
    "bedroom": (3.0, 4.5, 7.5, 8.0),
    "bathroom": (7.5, 4.5, 10.0, 8.0),
}
# Doors between rooms: (room a, room b, wall-centre fraction along the shared wall).
DOORS = [("living", "kitchen"), ("living", "hall"), ("hall", "bedroom"), ("bedroom", "bathroom"), ("kitchen", "bathroom")]
DOOR_WIDTH = 0.9


class Home:
    def __init__(self, rng):
        self.rng = rng
        sx = rng.uniform(0.9, 1.15)
        sy = rng.uniform(0.9, 1.15)
        self.width = 10.0 * sx
        self.height = 8.0 * sy
        self.rooms = {k: (a * sx, b * sy, c * sx, d * sy) for k, (a, b, c, d) in TEMPLATE.items()}
        self.nx = int(math.ceil(self.width / RES)) + 1
        self.ny = int(math.ceil(self.height / RES)) + 1
        for _ in range(50):
            self.occ = np.zeros((self.nx, self.ny), bool)
            self.walls = []
            self._build_walls()
            self.furniture = {}
            self._nav = None
            try:
                self._place_furniture()
            except RuntimeError:
                continue
            self.places = self._named_places()
            if self._connected():
                break
        else:
            raise RuntimeError("could not lay out a connected home")
        self.front_door = (self.rooms["hall"][0] + 0.15, (self.rooms["hall"][1] + self.rooms["hall"][3]) / 2)

    def _connected(self):
        from scipy import ndimage

        nav = self.nav_grid()
        lab, _ = ndimage.label(~nav)
        ids = {int(lab[int(p[0] / RES), int(p[1] / RES)]) for p in self.places.values()}
        return 0 not in ids and len(ids) == 1

    # ---- geometry -------------------------------------------------------------------
    def _seg(self, x0, y0, x1, y1, t=0.1):
        self.walls.append((x0, y0, x1, y1))
        n = int(max(abs(x1 - x0), abs(y1 - y0)) / (RES / 2)) + 1
        for s in np.linspace(0, 1, n):
            x = x0 + s * (x1 - x0)
            y = y0 + s * (y1 - y0)
            i0, i1 = int((x - t / 2) / RES), int((x + t / 2) / RES)
            j0, j1 = int((y - t / 2) / RES), int((y + t / 2) / RES)
            self.occ[max(0, i0) : min(self.nx, i1 + 1), max(0, j0) : min(self.ny, j1 + 1)] = True

    def _build_walls(self):
        W, H = self.width, self.height
        for seg in ((0, 0, W, 0), (W, 0, W, H), (W, H, 0, H), (0, H, 0, 0)):
            self._seg(*seg)
        # Interior walls with door gaps.
        gaps = {}
        for a, b in DOORS:
            ra, rb = self.rooms[a], self.rooms[b]
            if abs(ra[2] - rb[0]) < 1e-6 or abs(rb[2] - ra[0]) < 1e-6:  # vertical shared wall
                x = ra[2] if abs(ra[2] - rb[0]) < 1e-6 else ra[0]
                lo, hi = max(ra[1], rb[1]), min(ra[3], rb[3])
                c = self.rng.uniform(lo + 0.7, hi - 0.7)
                gaps.setdefault(("v", round(x, 6)), []).append((c - DOOR_WIDTH / 2, c + DOOR_WIDTH / 2))
            else:  # horizontal shared wall
                y = ra[3] if abs(ra[3] - rb[1]) < 1e-6 else ra[1]
                lo, hi = max(ra[0], rb[0]), min(ra[2], rb[2])
                c = self.rng.uniform(lo + 0.7, hi - 0.7)
                gaps.setdefault(("h", round(y, 6)), []).append((c - DOOR_WIDTH / 2, c + DOOR_WIDTH / 2))
        self.door_points = []
        lines = {}
        for x0, y0, x1, y1 in self.rooms.values():
            for seg in (("h", y0, x0, x1), ("h", y1, x0, x1), ("v", x0, y0, y1), ("v", x1, y0, y1)):
                kind, at, lo, hi = seg
                if (kind == "h" and at in (0, self.height)) or (kind == "v" and at in (0, self.width)):
                    continue
                if abs(at) < 1e-6 or abs(at - (self.height if kind == "h" else self.width)) < 1e-6:
                    continue
                lines.setdefault((kind, round(at, 6)), []).append((lo, hi))
        for (kind, at), spans in lines.items():
            lo, hi = min(s[0] for s in spans), max(s[1] for s in spans)
            cuts = sorted(gaps.get((kind, at), []))
            pos = lo
            for g0, g1 in cuts:
                self.door_points.append((at, (g0 + g1) / 2) if kind == "v" else ((g0 + g1) / 2, at))
                if g0 > pos:
                    self._seg(*((at, pos, at, g0) if kind == "v" else (pos, at, g0, at)))
                pos = g1
            if hi > pos:
                self._seg(*((at, pos, at, hi) if kind == "v" else (pos, at, hi, at)))

    def _box(self, name, room, w, d, sides):
        """Place a w x d box against one of `sides` of `room`, clear of every door."""
        x0, y0, x1, y1 = self.rooms[room]
        for _ in range(200):
            where = sides[int(self.rng.integers(len(sides)))]
            if where in ("south", "north"):
                cx = self.rng.uniform(x0 + w / 2 + 0.15, x1 - w / 2 - 0.15)
                cy = y0 + d / 2 + 0.1 if where == "south" else y1 - d / 2 - 0.1
                bw, bd = w, d
            else:
                cy = self.rng.uniform(y0 + w / 2 + 0.15, y1 - w / 2 - 0.15)
                cx = x1 - d / 2 - 0.1 if where == "east" else x0 + d / 2 + 0.1
                bw, bd = d, w
            box = (cx - bw / 2, cy - bd / 2, cx + bw / 2, cy + bd / 2)
            clear = all(
                box[2] < dx - 1.1 or box[0] > dx + 1.1 or box[3] < dy - 1.1 or box[1] > dy + 1.1
                for dx, dy in self.door_points
            )
            apart = all(
                box[2] < o[0] - 0.7 or box[0] > o[2] + 0.7 or box[3] < o[1] - 0.7 or box[1] > o[3] + 0.7
                for o in self.furniture.values()
            )
            if clear and apart:
                break
        else:
            raise RuntimeError(f"no room for {name}")
        self.furniture[name] = box
        self.sides[name] = where
        i0, i1 = int(box[0] / RES), int(box[2] / RES)
        j0, j1 = int(box[1] / RES), int(box[3] / RES)
        self.occ[i0 : i1 + 1, j0 : j1 + 1] = True

    def _place_furniture(self):
        self.sides = {}
        self._box("sofa", "living", 2.0, 0.85, ["south", "east"])
        self._box("tv", "living", 1.4, 0.4, ["west", "north"])
        self._box("counter", "kitchen", 2.4, 0.6, ["south", "east"])
        self._box("table", "kitchen", 1.2, 0.8, ["north", "west", "east"])
        self._box("bed", "bedroom", 1.6, 2.0, ["north", "east", "west"])
        self._box("shelf", "bedroom", 1.0, 0.35, ["south", "north", "east", "west"])
        self._box("sink", "bathroom", 0.6, 0.45, ["east", "north", "south"])

    def _free_near(self, box, side, gap=0.55):
        x0, y0, x1, y1 = box
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        p = {"north": (cx, y1 + gap), "south": (cx, y0 - gap), "east": (x1 + gap, cy), "west": (x0 - gap, cy)}[side]
        return p

    def front(self, name, gap=0.55):
        """The free point in front of a piece of furniture (facing away from its wall)."""
        facing = {"south": "north", "north": "south", "east": "west", "west": "east"}[self.sides[name]]
        return self._free_near(self.furniture[name], facing, gap)

    def _named_places(self):
        places = {
            **{k: self.front(k) for k in ("sofa", "counter", "table", "bed", "shelf", "sink")},
            "hall": self.centre("hall"),
            "door": (self.rooms["hall"][0] + 0.7, (self.rooms["hall"][1] + self.rooms["hall"][3]) / 2),
            "dock": self.random_point("living", 0.6),
        }
        return places

    def centre(self, room):
        x0, y0, x1, y1 = self.rooms[room]
        return ((x0 + x1) / 2, (y0 + y1) / 2)

    def room_of(self, p):
        for k, (x0, y0, x1, y1) in self.rooms.items():
            if x0 <= p[0] <= x1 and y0 <= p[1] <= y1:
                return k
        return "outside"

    def random_point(self, room, margin=0.5):
        nav = self.nav_grid()
        x0, y0, x1, y1 = self.rooms[room]
        for _ in range(500):
            p = (self.rng.uniform(x0 + margin, x1 - margin), self.rng.uniform(y0 + margin, y1 - margin))
            if not nav[int(p[0] / RES), int(p[1] / RES)]:
                return p
        return self.centre(room)

    # ---- navigation -----------------------------------------------------------------
    def nav_grid(self, radius=0.22):
        if self._nav is None:
            k = int(math.ceil(radius / RES))
            occ = self.occ
            infl = occ.copy()
            for di in range(-k, k + 1):
                for dj in range(-k, k + 1):
                    if di * di + dj * dj > k * k:
                        continue
                    infl |= np.roll(np.roll(occ, di, 0), dj, 1)
            self._nav = infl
        return self._nav

    def path(self, a, b, step=2):
        """A* on the inflated grid (every `step` cells), returned as waypoints in metres."""
        nav = self.nav_grid()
        # A coarse cell is blocked if any fine cell under it is.
        px, py = (-nav.shape[0]) % step, (-nav.shape[1]) % step
        padded = np.pad(nav, ((0, px), (0, py)), constant_values=True)
        g = padded.reshape(padded.shape[0] // step, step, padded.shape[1] // step, step).any((1, 3))
        res = RES * step

        def cell(p):
            i, j = int(p[0] / res), int(p[1] / res)
            i = min(max(i, 0), g.shape[0] - 1)
            j = min(max(j, 0), g.shape[1] - 1)
            if g[i, j]:  # snap to nearest free cell
                free = np.argwhere(~g)
                d = (free[:, 0] - i) ** 2 + (free[:, 1] - j) ** 2
                i, j = map(int, free[int(np.argmin(d))])
            return i, j

        s, t = cell(a), cell(b)
        openq = [(0.0, s)]
        came = {s: None}
        cost = {s: 0.0}
        moves = [(1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1), (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142)]
        while openq:
            _, c = heapq.heappop(openq)
            if c == t:
                break
            for di, dj, w in moves:
                n = (c[0] + di, c[1] + dj)
                if not (0 <= n[0] < g.shape[0] and 0 <= n[1] < g.shape[1]) or g[n]:
                    continue
                nc = cost[c] + w
                if nc < cost.get(n, 1e18):
                    cost[n] = nc
                    came[n] = c
                    heapq.heappush(openq, (nc + math.hypot(n[0] - t[0], n[1] - t[1]), n))
        if t not in came:
            return [a, b]
        cells = []
        c = t
        while c is not None:
            cells.append(c)
            c = came[c]
        cells.reverse()
        pts = [tuple(a)] + [((i + 0.5) * res, (j + 0.5) * res) for i, j in cells] + [tuple(b)]
        # Shortcut: keep a waypoint only where line of sight breaks.
        out = [pts[0]]
        k = 0
        while k < len(pts) - 1:
            j = len(pts) - 1
            while j > k + 1 and not self._clear(pts[k], pts[j]):
                j -= 1
            out.append(pts[j])
            k = j
        return out

    def _clear(self, a, b):
        nav = self.nav_grid()
        n = int(math.hypot(b[0] - a[0], b[1] - a[1]) / (RES / 2)) + 2
        xs = np.linspace(a[0], b[0], n)
        ys = np.linspace(a[1], b[1], n)
        ix, iy = self.cells(xs, ys)
        return not nav[ix, iy].any()

    def cells(self, xs, ys):
        """Grid indices of map points, clipped to the grid (points on the outer edge)."""
        ix = np.clip((np.asarray(xs) / RES).astype(int), 0, self.nx - 1)
        iy = np.clip((np.asarray(ys) / RES).astype(int), 0, self.ny - 1)
        return ix, iy

    # ---- sensing ----------------------------------------------------------------------
    def raycast(self, pose, angles, max_range=8.0, extra=()):
        """Ranges from pose (x, y, th) along angles (robot frame). `extra`: (x, y, r) discs."""
        x, y, th = pose
        steps = np.arange(0.05, max_range, RES / 2)
        a = th + np.asarray(angles)
        px = x + np.outer(np.cos(a), steps)
        py = y + np.outer(np.sin(a), steps)
        ix = np.clip((px / RES).astype(int), 0, self.nx - 1)
        iy = np.clip((py / RES).astype(int), 0, self.ny - 1)
        hit = self.occ[ix, iy] | (px < 0) | (py < 0) | (px > self.width) | (py > self.height)
        for ox, oy, r in extra:
            hit |= (px - ox) ** 2 + (py - oy) ** 2 <= r * r
        first = np.where(hit.any(1), hit.argmax(1), len(steps) - 1)
        rng = steps[first]
        rng[~hit.any(1)] = np.inf
        return rng

    def visible(self, a, b):
        n = int(math.hypot(b[0] - a[0], b[1] - a[1]) / (RES / 2)) + 2
        xs = np.linspace(a[0], b[0], n)[1:-1]
        ys = np.linspace(a[1], b[1], n)[1:-1]
        ix, iy = self.cells(xs, ys)
        cells = self.occ[ix, iy]
        # Furniture is low; only walls block the camera. Ignore the last 0.6 m (the target's own box).
        far = np.hypot(xs - b[0], ys - b[1]) > 0.6
        return not (cells & far & self._wall_mask()[ix, iy]).any()

    def _wall_mask(self):
        if not hasattr(self, "_walls_only"):
            m = self.occ.copy()
            for x0, y0, x1, y1 in self.furniture.values():
                m[int(x0 / RES) : int(x1 / RES) + 1, int(y0 / RES) : int(y1 / RES) + 1] = False
            self._walls_only = m
        return self._walls_only
