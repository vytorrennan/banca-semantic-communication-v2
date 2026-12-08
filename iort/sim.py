"""Discrete-time smart-home simulation: people with wearables, a mobile robot with a
tray, a counter-mounted arm, IoT devices and the home hub. Every agent publishes
compact JSON messages on its own schedule; the hub coordinates shared activities.

Each message is {"hdr": {"src", "seq", "t"[, "dst"]}, <type>: {...}} where <type>
names the message type (vitals, odom, scan, joints, iot, task, ...). `t` is Unix
time in milliseconds.
"""

import math

import numpy as np

from . import arm as K
from .world import Home

DT = 0.1  # simulation step (s)

OBJECTS = {  # name: (mass kg, grasp width m)
    "cup": (0.30, 0.075),
    "mug": (0.35, 0.085),
    "bottle": (0.55, 0.065),
    "pillbox": (0.12, 0.045),
    "remote": (0.15, 0.040),
    "book": (0.40, 0.030),
    "keys": (0.08, 0.020),
    "glasses": (0.05, 0.015),
    "phone": (0.19, 0.008),
}


def r(x, nd):
    v = round(float(x), nd)
    return 0.0 if v == 0 else v


def wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


class Sim:
    def __init__(self, rng, epoch_ms):
        self.rng = rng
        self.home = Home(rng)
        self.t = 0.0
        self.epoch_ms = epoch_ms
        self.messages = []
        self.seq = {}
        self.objects = {}  # id -> {"cls", "pos": (x, y, z), "on": place or "tray" or "gripper"}
        self.people = []
        self.devices = []
        self.robot = None
        self.arm = None
        self.task_n = int(rng.integers(1000, 9000))

    # ---- messages -----------------------------------------------------------------
    def now_ms(self):
        return self.epoch_ms + int(round(self.t * 1000)) + int(self.rng.integers(0, 4))

    def publish(self, src, kind, body, dst=None):
        key = (src, kind)
        self.seq[key] = self.seq.get(key, int(self.rng.integers(0, 50000))) + 1
        hdr = {"src": src, "seq": self.seq[key], "t": self.now_ms()}
        if dst:
            hdr["dst"] = dst
        self.messages.append({"t": self.t, "src": src, "type": kind, "value": {"hdr": hdr, kind: body}})

    def task(self, act, step, to, cmd, status, obj=None, place=None, xy=None, tid=None):
        body = {"id": tid, "act": act, "step": step, "cmd": cmd, "status": status}
        if obj:
            body["obj"] = obj
        if place:
            body["place"] = place
        if xy is not None:
            body["x"], body["y"] = r(xy[0], 2), r(xy[1], 2)
        self.publish("hub", "task", body, dst=to)

    def new_task_id(self):
        self.task_n += 1
        return f"t{self.task_n}"

    # ---- time ---------------------------------------------------------------------
    def step(self):
        self.t += DT
        for p in self.people:
            p.step(self)
        if self.robot:
            self.robot.step(self)
        if self.arm:
            self.arm.step(self)
        for d in self.devices:
            d.step(self)

    def run(self, script, limit=900.0):
        for _ in script:
            self.step()
            if self.t > limit:
                raise RuntimeError("activity did not finish")
        # A short tail so periodic telemetry after the activity is included.
        for _ in range(int(self.rng.uniform(3, 8) / DT)):
            self.step()


def clip_box(u, v, w, h, width=640, height=480):
    """[x, y, w, h] of a box centred at (u, v), clipped to the image."""
    x0, x1 = int(np.clip(u - w / 2, 0, width - 1)), int(np.clip(u + w / 2, 1, width))
    y0, y1 = int(np.clip(v - h / 2, 0, height - 1)), int(np.clip(v + h / 2, 1, height))
    return [x0, y0, max(1, x1 - x0), max(1, y1 - y0)]


def truncate(path, stop):
    """The path shortened by `stop` metres at its end."""
    total = sum(math.dist(path[i], path[i + 1]) for i in range(len(path) - 1))
    keep = max(0.0, total - stop)
    out = [path[0]]
    for i in range(len(path) - 1):
        seg = math.dist(path[i], path[i + 1])
        if keep <= seg:
            f = keep / seg if seg else 0
            out.append((path[i][0] + f * (path[i + 1][0] - path[i][0]), path[i][1] + f * (path[i + 1][1] - path[i][1])))
            return out
        keep -= seg
        out.append(path[i + 1])
    return out


class Periodic:
    """Fires every `period` seconds with a random phase."""

    def __init__(self, rng, period):
        self.period = period
        self.next = rng.uniform(0, period)

    def due(self, t, period=None):
        if period is not None and period != self.period:
            self.period = period
            self.next = min(self.next, t + period)
        if t >= self.next - 1e-9:
            self.next = t + self.period
            return True
        return False


# ---- people and wearables ----------------------------------------------------------
HR_REST = {"lying": 62, "sitting": 70, "standing": 78, "walking": 92, "fallen": 115}


class Person:
    def __init__(self, sim, pid, wearable, place, age):
        rng = sim.rng
        self.id = pid
        self.dev = wearable
        self.pos = np.array(place, float)
        self.posture = "sitting"
        self.path = []
        self.speed = rng.uniform(0.6, 1.1) * (0.8 if age > 70 else 1.0)
        self.hr_base = rng.uniform(-8, 8)
        self.hr = HR_REST["sitting"] + self.hr_base
        self.spo2 = int(rng.integers(95, 99))
        self.skin = rng.uniform(32.5, 34.5)
        self.steps = int(rng.integers(500, 9000))
        self.bat = int(rng.integers(35, 100))
        self.stride = rng.uniform(0.6, 0.75)
        self.walked = 0.0
        self.vitals = Periodic(rng, 10.0)
        self.after_walk = "standing"

    def walk_to(self, sim, place, then="standing"):
        self.path = sim.home.path(tuple(self.pos), place)[1:]
        self.posture = "walking"
        self.after_walk = then

    @property
    def moving(self):
        return bool(self.path)

    def step(self, sim):
        rng = sim.rng
        if self.path:
            goal = np.array(self.path[0])
            d = goal - self.pos
            n = float(np.linalg.norm(d))
            stepd = self.speed * DT
            if n <= stepd:
                self.pos = goal
                self.path.pop(0)
                if not self.path:
                    self.posture = self.after_walk
            else:
                self.pos = self.pos + d / n * stepd
            self.walked += stepd
            while self.walked >= self.stride:
                self.walked -= self.stride
                self.steps += 1
        target = HR_REST[self.posture] + self.hr_base
        self.hr += (target - self.hr) * DT / 20 + rng.normal(0, 0.3)
        self.skin += (33.5 - self.skin) * DT / 600 + rng.normal(0, 0.005)
        if self.dev and self.vitals.due(sim.t):
            if rng.random() < 0.02:
                self.bat = max(1, self.bat - 1)
            spo2 = int(np.clip(self.spo2 + rng.integers(-1, 2), 90, 100))
            sim.publish(
                self.dev,
                "vitals",
                {
                    "hr": int(round(self.hr)),
                    "spo2": spo2,
                    "skin_c": r(self.skin, 2),
                    "steps": self.steps,
                    "act": self.posture,
                    "room": sim.home.room_of(self.pos),
                    "bat": self.bat,
                },
            )

    def say(self, sim, utter, cmd, obj=None, place=None):
        body = {"utter": utter, "cmd": cmd, "conf": r(sim.rng.uniform(0.82, 0.99), 2)}
        if obj:
            body["obj"] = obj
        if place:
            body["place"] = place
        sim.publish(self.dev, "intent", body)

    def ack(self, sim, tid, ok=True):
        sim.publish(self.dev, "ack", {"task": tid, "ok": ok, "via": "tap" if sim.rng.random() < 0.7 else "voice"})

    def fall(self, sim):
        """A fall: free fall, impact, then lying still. 1 s of 25 Hz accelerometer (g)."""
        rng = sim.rng
        acc = []
        impact = rng.uniform(2.5, 6.0)
        for k in range(25):
            if k < 8:
                a = [rng.normal(0, 0.05), rng.normal(0, 0.05), 1.0 + rng.normal(0, 0.03)]
            elif k < 12:
                a = [rng.normal(0, 0.1), rng.normal(0, 0.1), rng.uniform(0.0, 0.3)]
            elif k < 14:
                a = [rng.normal(0, 1.5), rng.normal(0, 1.5), impact * rng.uniform(0.8, 1.0)]
            else:
                a = [rng.normal(0.9, 0.05), rng.normal(0, 0.05), rng.normal(0.1, 0.05)]
            acc.append([r(v, 3) for v in a])
        self.path = []
        self.posture = "fallen"
        sim.publish(self.dev, "fall", {"conf": r(rng.uniform(0.75, 0.99), 2), "impact_g": r(impact, 2), "acc": acc})


# ---- mobile robot ----------------------------------------------------------------------
class Robot:
    FOV = math.radians(35)
    BEAMS = 36

    def __init__(self, sim, rid, place):
        rng = sim.rng
        self.id = rid
        self.x, self.y = place
        self.th = rng.uniform(-math.pi, math.pi)
        self.v = self.w = 0.0
        self.path = []
        self.goal = None
        self.status = "idle"
        self.bat = int(rng.integers(40, 100))
        self.volt = 11.1 + 1.5 * self.bat / 100
        self.load = None
        self.odom = Periodic(rng, 5.0)
        self.scan = Periodic(rng, 10.0)
        self.cam = Periodic(rng, 2.0)
        self.state = Periodic(rng, 30.0)
        self.nav = Periodic(rng, 5.0)
        self.drift = np.zeros(3)
        self.seen = {}
        self.looking_for = set()
        self.last_goal = None

    @property
    def pose(self):
        return (self.x, self.y, self.th)

    def goto(self, sim, place, face=None, stop=0.0):
        """Plan to a named place or (x, y); with `stop`, halt that far short of it."""
        target = sim.home.places[place] if isinstance(place, str) else place
        path = sim.home.path((self.x, self.y), tuple(target))
        if stop > 0:
            path = truncate(path, stop)
            target = path[-1]
        self.path = path[1:]
        if face is None:
            face = self.th
        elif face == "target":
            face = math.atan2(place[1] - target[1], place[0] - target[0])
        self.goal = (target[0], target[1], face)
        self.status = "active"
        self.publish_nav(sim)

    @property
    def arrived(self):
        return self.status in ("succeeded", "idle")

    def remaining(self):
        pts = [(self.x, self.y)] + list(self.path)
        return sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))

    def publish_nav(self, sim):
        body = {"status": self.status, "remaining_m": r(self.remaining(), 2)}
        if self.goal is not None:
            body["goal"] = {"x": r(self.goal[0], 2), "y": r(self.goal[1], 2), "th": r(wrap(self.goal[2]), 3)}
        sim.publish(self.id, "nav", body)

    def step(self, sim):
        rng = sim.rng
        if self.path:
            gx, gy = self.path[0]
            d = math.hypot(gx - self.x, gy - self.y)
            err = wrap(math.atan2(gy - self.y, gx - self.x) - self.th)
            if d < 0.05:
                self.path.pop(0)
            if abs(err) > 0.5:
                self.v, self.w = 0.0, float(np.clip(2.0 * err, -1.2, 1.2))
            else:
                self.v = min(0.4, 0.8 * d + 0.05)
                self.w = float(np.clip(1.5 * err, -1.2, 1.2))
            if not self.path:
                self.v = 0.0
        elif self.goal is not None and self.status == "active":
            err = wrap(self.goal[2] - self.th)
            if abs(err) > 0.03:
                self.v, self.w = 0.0, float(np.clip(1.5 * err, -1.0, 1.0))
            else:
                self.v = self.w = 0.0
                self.status = "succeeded"
                self.publish_nav(sim)
        else:
            self.v = self.w = 0.0
        self.th = wrap(self.th + self.w * DT)
        self.x += self.v * math.cos(self.th) * DT
        self.y += self.v * math.sin(self.th) * DT
        moving = abs(self.v) > 1e-3 or abs(self.w) > 1e-3
        if moving:
            self.drift += rng.normal(0, [0.002, 0.002, 0.001])
            self.drift *= 0.98  # localization keeps correcting odometry drift
        self.bat_tick(moving)
        if self.odom.due(sim.t, 1.0 if moving else 5.0):
            sim.publish(
                self.id,
                "odom",
                {
                    "pose": {
                        "x": r(self.x + self.drift[0], 3),
                        "y": r(self.y + self.drift[1], 3),
                        "th": r(wrap(self.th + self.drift[2]), 4),
                    },
                    "twist": {"v": r(self.v + rng.normal(0, 0.003) * moving, 3), "w": r(self.w + rng.normal(0, 0.005) * moving, 3)},
                },
            )
        if self.scan.due(sim.t, 2.0 if moving else 10.0):
            self.publish_scan(sim)
        if self.status == "active" and self.nav.due(sim.t, 5.0):
            self.publish_nav(sim)
        if self.cam.due(sim.t, 1.0 if moving or self.looking_for else 3.0):
            self.publish_detections(sim)
        if self.state.due(sim.t):
            sim.publish(
                self.id,
                "state",
                {
                    "mode": "navigating" if self.status == "active" else "idle",
                    "bat": self.bat,
                    "volt": r(self.volt, 2),
                    "charging": False,
                    "load": self.load,
                },
            )

    def bat_tick(self, moving):
        self.volt -= (2e-5 if moving else 5e-6) * DT * 10
        self.bat = int(np.clip(round((self.volt - 11.1) / 1.5 * 100), 0, 100))

    def publish_scan(self, sim):
        rng = sim.rng
        angles = np.linspace(-math.pi, math.pi, self.BEAMS, endpoint=False)
        discs = [(p.pos[0], p.pos[1], 0.22) for p in sim.people]
        ranges = sim.home.raycast(self.pose, angles, 8.0, discs)
        out = []
        for v in ranges:
            if not np.isfinite(v) or rng.random() < 0.01:
                out.append(None)  # no return
            else:
                out.append(r(v + rng.normal(0, 0.01), 3))
        sim.publish(self.id, "scan", {"amin": -3.1416, "inc": 0.1745, "rmax": 8.0, "ranges": out})

    def in_view(self, sim, p, max_range=4.0):
        dx, dy = p[0] - self.x, p[1] - self.y
        dist = math.hypot(dx, dy)
        bearing = wrap(math.atan2(dy, dx) - self.th)
        if dist < 0.3 or dist > max_range or abs(bearing) > self.FOV:
            return None
        if not sim.home.visible((self.x, self.y), p):
            return None
        return dist, bearing

    def publish_detections(self, sim):
        rng = sim.rng
        found = []
        things = [(o, v["cls"], v["pos"]) for o, v in sim.objects.items() if v["on"] not in ("tray", "gripper")]
        things += [(p.id, "person_lying" if p.posture == "fallen" else "person", tuple(p.pos)) for p in sim.people]
        for oid, cls, pos in things:
            view = self.in_view(sim, pos)
            if view is None:
                continue
            dist, bearing = view
            small = cls in ("keys", "glasses", "phone", "pillbox", "remote")
            if rng.random() < (0.25 if small else 0.08) * dist / 4:
                continue  # missed detection
            conf = float(np.clip(rng.normal(0.95 - 0.08 * dist - (0.1 if small else 0), 0.04), 0.3, 0.999))
            f = 525.0
            u = 320 - f * math.tan(bearing)
            size = (0.5 if cls.startswith("person") else 0.12) * f / dist
            w = int(np.clip(size * (2.5 if cls == "person_lying" else 1.0), 4, 640))
            h = int(np.clip(size * (0.6 if cls == "person_lying" else 3.0 if cls == "person" else 1.0), 4, 480))
            v = 300 if cls.startswith("person") else 330
            noise = rng.normal(0, 0.02 + 0.01 * dist, 2)
            found.append(
                {
                    "cls": cls,
                    "id": oid,
                    "conf": r(conf, 3),
                    "x": r(pos[0] + noise[0], 2),
                    "y": r(pos[1] + noise[1], 2),
                    "bbox": clip_box(u, v, w, h),
                }
            )
            self.seen[oid] = sim.t
        key = tuple(sorted(d["id"] for d in found))
        if found or self.seen.get("_last") != key:
            sim.publish(self.id, "det", {"cam": "rgb", "objects": found})
        self.seen["_last"] = key

    def tray(self):
        """Tray centre in the map frame (0.15 m behind the robot centre, 0.42 m high)."""
        return (self.x - 0.15 * math.cos(self.th), self.y - 0.15 * math.sin(self.th), 0.42)


# ---- counter-mounted arm ----------------------------------------------------------------
class Arm:
    def __init__(self, sim, aid):
        h = sim.home
        x0, y0, x1, y1 = h.furniture["counter"]
        side = h.sides["counter"]
        facing = {"south": math.pi / 2, "north": -math.pi / 2, "east": math.pi, "west": 0.0}[side]
        # Base near the counter's front edge, at counter height.
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        self.base = np.array([cx + 0.15 * math.cos(facing), cy + 0.15 * math.sin(facing), 0.90])
        self.yaw = facing
        self.id = aid
        self.q = K.HOME.copy() + sim.rng.normal(0, 0.002, 6)
        self.qd = np.zeros(6)
        self.plan = []  # list of (q_target, duration)
        self.seg = None
        self.payload = 0.0
        self.held = None
        self.grip = 0.085
        self.contact = 0.0
        self.joints = Periodic(sim.rng, 10.0)
        self.ft = Periodic(sim.rng, 10.0)
        self.tcp = Periodic(sim.rng, 10.0)
        self.events = []

    def to_base(self, p):
        """Map-frame point (x, y, z) to the arm base frame."""
        dx, dy, dz = p[0] - self.base[0], p[1] - self.base[1], p[2] - self.base[2]
        c, s = math.cos(-self.yaw), math.sin(-self.yaw)
        return np.array([c * dx - s * dy, s * dx + c * dy, dz])

    def solve(self, p, yaw=0.0, seed=None):
        q, err = K.ik(self.to_base(p), K.down(yaw), self.q if seed is None else seed)
        return q, err

    def move(self, q):
        q0 = self.plan[-1][0] if self.plan else self.q
        self.plan.append((np.array(q), K.move_time(q0, q)))

    @property
    def busy(self):
        return bool(self.plan) or self.seg is not None

    def step(self, sim):
        rng = sim.rng
        if self.seg is None and self.plan:
            q1, dur = self.plan.pop(0)
            self.seg = (self.q.copy(), q1, dur, sim.t)
        if self.seg is not None:
            q0, q1, dur, t0 = self.seg
            self.q, self.qd = K.quintic(q0, q1, dur, sim.t - t0)
            if sim.t - t0 >= dur:
                self.q, self.qd, self.seg = q1.copy(), np.zeros(6), None
        moving = self.seg is not None
        self.contact *= 0.6
        if self.joints.due(sim.t, 0.5 if moving else 10.0):
            tau = K.gravity(self.q, self.payload) + rng.normal(0, 0.15, 6)
            sim.publish(
                self.id,
                "joints",
                {
                    "q": [r(v + rng.normal(0, 2e-5), 5) for v in self.q],
                    "qd": [r(v + rng.normal(0, 1e-3) * moving, 4) for v in self.qd],
                    "tau": [r(v, 2) for v in tau],
                },
            )
        if self.tcp.due(sim.t, 1.0 if moving else 30.0):
            T = K.fk(self.q)
            rv = K.rotvec(T[:3, :3])
            sim.publish(self.id, "tcp", {"p": [r(v, 4) for v in T[:3, 3]], "r": [r(v, 4) for v in rv]})
        grasping = self.held is not None or self.contact > 0.05
        if self.ft.due(sim.t, 0.5 if grasping or moving else 30.0):
            T = K.fk(self.q)
            fz = -(self.payload) * K.G
            f_base = np.array([0.0, 0.0, fz]) + np.array([0.0, 0.0, -self.contact])
            f = T[:3, :3].T @ f_base + rng.normal(0, 0.15, 3)
            tq = np.cross([0, 0, 0.05], f) + rng.normal(0, 0.004, 3)
            sim.publish(self.id, "ft", {"f": [r(v, 2) for v in f], "t": [r(v, 3) for v in tq]})

    def gripper(self, sim, close, obj=None):
        if close:
            width = OBJECTS[sim.objects[obj]["cls"]][1]
            self.grip = width - 0.002
            force = r(sim.rng.uniform(20, 40), 1)
            self.contact = sim.rng.uniform(5, 15)
        else:
            self.grip = 0.085
            force = 0.0
            self.contact = sim.rng.uniform(2, 6)
        sim.publish(self.id, "grip", {"pos": r(self.grip, 4), "force": force, "obj": bool(close)})


# ---- IoT devices ---------------------------------------------------------------------------
class Motion:
    """PIR sensor: reports motion on, then off after 30 s without movement."""

    def __init__(self, sim, room):
        self.id = f"pir-{room}"
        self.room = room
        self.on = False
        self.last = -1e9
        self.bat = int(sim.rng.integers(20, 100))

    def step(self, sim):
        movers = [p for p in sim.people if p.moving or p.posture == "fallen" and sim.t - getattr(p, "fell_at", -99) < 2]
        here = any(sim.home.room_of(p.pos) == self.room for p in movers)
        rb = sim.robot
        if rb is not None and sim.home.room_of((rb.x, rb.y)) == self.room and abs(rb.v) > 0.05:
            here = True
        if here:
            self.last = sim.t
        if here and not self.on:
            self.on = True
            sim.publish("hub-zb", "iot", {"dev": self.id, "room": self.room, "motion": True, "bat": self.bat})
        elif self.on and sim.t - self.last > 30:
            self.on = False
            sim.publish("hub-zb", "iot", {"dev": self.id, "room": self.room, "motion": False, "bat": self.bat})


class Climate:
    def __init__(self, sim, room):
        rng = sim.rng
        self.id = f"th-{room}"
        self.room = room
        self.temp = rng.uniform(19.5, 24.5)
        self.rh = rng.uniform(35, 60)
        self.tick = Periodic(rng, 60.0)
        self.heat = 0.0

    def step(self, sim):
        rng = sim.rng
        self.temp += self.heat * DT / 600 + rng.normal(0, 0.002)
        self.rh += rng.normal(0, 0.01) + self.heat * DT / 300
        if self.tick.due(sim.t):
            sim.publish("hub-zb", "iot", {"dev": self.id, "room": self.room, "temp_c": r(self.temp, 2), "rh": r(self.rh, 1)})


class Plug:
    def __init__(self, sim, name, watts):
        self.id = f"plug-{name}"
        self.watts = watts
        self.on = False
        self.kwh = r(sim.rng.uniform(0, 40), 3)
        self.tick = Periodic(sim.rng, 10.0)
        self.power = 0.0

    def set(self, sim, on):
        self.on = on
        self.power = self.watts * sim.rng.uniform(0.95, 1.03) if on else 0.0
        self.report(sim)

    def report(self, sim):
        sim.publish("hub-zb", "iot", {"dev": self.id, "on": self.on, "power_w": r(self.power, 1), "kwh": r(self.kwh, 3)})

    def step(self, sim):
        if self.on:
            self.kwh += self.power * DT / 3.6e6
            self.power += sim.rng.normal(0, 2)
            if self.tick.due(sim.t):
                self.report(sim)


class Switch:
    """Contact, lock, doorbell, pillbox and light devices: event-driven."""

    def __init__(self, sim, dev, field, value, room=None):
        self.id = dev
        self.field = field
        self.value = value
        self.room = room
        self.bat = int(sim.rng.integers(20, 100))

    def set(self, sim, value, **extra):
        self.value = value
        body = {"dev": self.id}
        if self.room:
            body["room"] = self.room
        body[self.field] = value
        body.update(extra)
        body["bat"] = self.bat
        sim.publish("hub-zb", "iot", body)

    def step(self, sim):
        pass
