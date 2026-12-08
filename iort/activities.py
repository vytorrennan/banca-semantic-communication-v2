"""Shared activities: one person, the mobile robot, the arm and IoT devices take part
in each one, coordinated by the home hub. Each activity is a generator that yields
once per simulation step."""

import math

import numpy as np

from . import arm as K
from .sim import DT, OBJECTS, Arm, Climate, Motion, Person, Plug, Robot, Sim, Switch, r

ROOMS = ("living", "kitchen", "hall", "bedroom", "bathroom")
ON_COUNTER = ("cup", "mug", "bottle", "pillbox")
LOOSE = ("keys", "glasses", "phone", "remote", "book")
PLACE_WORDS = {"sofa": "the sofa", "table": "the kitchen table", "bed": "the bed", "shelf": "the shelf", "sink": "the sink"}
ROOM_WORDS = {"living": "living room", "kitchen": "kitchen", "hall": "hall", "bedroom": "bedroom", "bathroom": "bathroom"}

FETCH = [
    "bring me the {o}",
    "can you bring me my {o} please",
    "robot, get the {o} from the kitchen",
    "I need the {o}",
    "please bring the {o} to the {p}",
    "fetch my {o}",
]
FIND = ["where are my {o}", "have you seen my {o}", "find my {o} please", "robot, look for the {o}", "I can't find my {o}"]
TEA = ["make me some tea", "put the kettle on please", "I'd like a cup of tea", "boil some water for tea"]
DOOR_IN = ["let them in", "open the door please", "it's fine, open it", "unlock the front door"]
DOOR_OUT = ["tell them to come back later", "don't open it", "I'm not expecting anyone"]
OK = ["I'm okay", "I'm fine, cancel", "no help needed"]


def wait(seconds):
    for _ in range(max(1, int(round(seconds / DT)))):
        yield


def until(cond, timeout=600.0):
    n = 0
    while not cond():
        n += 1
        if n * DT > timeout:
            raise RuntimeError("timed out")
        yield


def plural(o):
    return o if o in ("keys", "glasses") else o


def notify(sim, person, tid, text, level="info"):
    sim.publish("hub", "notify", {"task": tid, "text": text, "level": level}, dst=person.dev)


# ---- building blocks ---------------------------------------------------------------------------
def pick_place(sim, tid, obj, dst, on):
    """Arm picks `obj` from where it lies and places it at map point `dst`."""
    a, rng = sim.arm, sim.rng
    o = sim.objects[obj]
    src = np.array(o["pos"])
    yaw = rng.uniform(-0.6, 0.6)

    def phase(name):
        sim.publish(a.id, "phase", {"task": tid, "phase": name, "obj": obj})

    phase("approach")
    qa, _ = a.solve(src + [0, 0, 0.12], yaw)
    qg, _ = a.solve(src, yaw, seed=qa)
    a.move(qa)
    a.move(qg)
    yield from until(lambda: not a.busy)
    phase("grasp")
    a.gripper(sim, True, obj)
    yield from wait(rng.uniform(0.6, 1.0))
    a.payload, a.held, o["on"] = OBJECTS[o["cls"]][0], obj, "gripper"
    phase("lift")
    dst = np.array(dst)
    yaw2 = rng.uniform(-0.6, 0.6)
    qpd, _ = a.solve(dst + [0, 0, 0.15], yaw2, seed=qa)
    qd, _ = a.solve(dst + [0, 0, 0.01], yaw2, seed=qpd)
    a.move(qa)
    a.move(qpd)
    a.move(qd)
    yield from until(lambda: not a.busy)
    phase("place")
    a.gripper(sim, False)
    yield from wait(rng.uniform(0.5, 0.9))
    a.payload, a.held = 0.0, None
    o["on"], o["pos"] = on, tuple(dst)
    phase("retreat")
    a.move(qpd)
    a.move(K.HOME + rng.normal(0, 0.002, 6))
    yield from until(lambda: not a.busy)
    phase("done")


def robot_to(sim, tid, act, step, place, face=None, stop=0.0, label=None):
    rb = sim.robot
    xy = sim.home.places[place] if isinstance(place, str) else place
    sim.task(act, step, rb.id, "goto", "assigned", place=label or (place if isinstance(place, str) else None), xy=xy, tid=tid)
    rb.goto(sim, place, face=face, stop=stop)
    yield from until(lambda: rb.arrived)
    sim.task(act, step, rb.id, "goto", "done", tid=tid)


def face_counter(sim):
    return {"south": -math.pi / 2, "north": math.pi / 2, "east": 0.0, "west": math.pi}[sim.home.sides["counter"]]


def carry(sim):
    """While an object rides on the tray, keep it with the robot."""
    for o in sim.objects.values():
        if o["on"] == "tray":
            o["pos"] = sim.robot.tray()


def deliver(sim, tid, act, step, person, obj):
    rb = sim.robot
    yield from robot_to(sim, tid, act, step, tuple(person.pos), face="target", stop=0.7, label="person")
    rb.load = None
    notify(sim, person, tid, f"Your {obj} is here.")
    yield from wait(sim.rng.uniform(2, 8))
    sim.objects[obj]["on"] = "person"
    sim.objects[obj]["pos"] = (person.pos[0], person.pos[1], 0.7)
    person.ack(sim, tid)


def fetch_from_counter(sim, tid, act, obj):
    rb = sim.robot
    yield from robot_to(sim, tid, act, 1, "counter", face=face_counter(sim))
    rb.looking_for = {obj}
    yield from wait(sim.rng.uniform(1.0, 2.5))
    rb.looking_for = set()
    sim.task(act, 2, sim.arm.id, "pick_place", "assigned", obj=obj, place="tray", tid=tid)
    yield from pick_place(sim, tid, obj, rb.tray(), "tray")
    rb.load = obj
    sim.task(act, 2, sim.arm.id, "pick_place", "done", obj=obj, tid=tid)


# ---- activities ----------------------------------------------------------------------------------
def fetch(sim):
    rng, p = sim.rng, sim.people[0]
    obj = str(rng.choice(["cup", "mug", "bottle"]))
    yield from wait(rng.uniform(2, 8))
    p.say(sim, str(rng.choice(FETCH)).format(o=obj, p=PLACE_WORDS.get(p.at, "sofa")), "fetch", obj=obj, place=p.at)
    yield from wait(rng.uniform(0.3, 1.2))
    tid = sim.new_task_id()
    yield from fetch_from_counter(sim, tid, "fetch", obj)
    yield from deliver(sim, tid, "fetch", 3, p, obj)
    sim.task("fetch", 4, "all", "close", "done", tid=tid)
    sim.robot.goto(sim, "dock")


def medication(sim):
    rng, p = sim.rng, sim.people[0]
    yield from wait(rng.uniform(1, 5))
    tid = sim.new_task_id()
    when = str(rng.choice(["morning", "midday", "evening", "bedtime"]))
    notify(sim, p, tid, f"Time for your {when} medication. The robot is bringing it.", "reminder")
    yield from fetch_from_counter(sim, tid, "medication", "pillbox")
    yield from robot_to(sim, tid, "medication", 3, tuple(p.pos), face="target", stop=0.7, label="person")
    sim.robot.load = None
    notify(sim, p, tid, "Your pillbox is here.", "reminder")
    if rng.random() < 0.25:
        yield from wait(60)
        notify(sim, p, tid, "Please take your medication now.", "warning")
    yield from wait(rng.uniform(3, 10))
    sim.objects["pillbox"]["on"] = "person"
    box = sim.devices_by_id["pillbox"]
    box.set(sim, True, slot=int(rng.integers(1, 15)))
    yield from wait(rng.uniform(4, 12))
    box.set(sim, False, slot=box_slot(sim))
    p.ack(sim, tid)
    sim.task("medication", 4, "all", "close", "done", tid=tid)
    sim.robot.goto(sim, "dock")


def box_slot(sim):
    return int(sim.rng.integers(1, 15))


def fall(sim):
    rng, p = sim.rng, sim.people[0]
    room = str(rng.choice(["kitchen", "bedroom", "bathroom", "hall"]))
    dest = sim.home.random_point(room)
    yield from wait(rng.uniform(1, 4))
    p.walk_to(sim, dest)
    total = sum(math.dist(a, b) for a, b in zip([tuple(p.pos)] + p.path, p.path))
    yield from wait(max(1.0, rng.uniform(0.6, 1.0) * total / p.speed))
    yield from until(lambda: sim.home.room_of(p.pos) == room or not p.moving, timeout=120)
    p.fell_at = sim.t
    p.fall(sim)
    yield from wait(rng.uniform(1, 3))
    tid = sim.new_task_id()
    sim.publish("hub", "alert", {"task": tid, "level": "check", "reason": "fall", "room": sim.home.room_of(p.pos)})
    yield from robot_to(sim, tid, "fall", 1, tuple(p.pos), face="target", stop=0.9, label="person")
    sim.robot.looking_for = {p.id}
    yield from wait(rng.uniform(1.5, 3))
    sim.robot.looking_for = set()
    notify(sim, p, tid, "Are you OK? Tap to cancel the alert.", "alert")
    if rng.random() < 0.55:
        yield from wait(rng.uniform(4, 15))
        p.say(sim, str(rng.choice(OK)), "cancel")
        p.ack(sim, tid)
        yield from wait(rng.uniform(5, 20))
        p.posture = "standing"
        sim.task("fall", 2, "all", "close", "done", tid=tid)
    else:
        yield from wait(30)
        sim.publish(
            "hub", "alert", {"task": tid, "level": "emergency", "reason": "fall, no response", "room": sim.home.room_of(p.pos), "to": "caregiver"}
        )
        yield from wait(rng.uniform(5, 15))
        sim.task("fall", 2, "all", "close", "escalated", tid=tid)


def visitor(sim):
    rng, p = sim.rng, sim.people[0]
    yield from wait(rng.uniform(2, 6))
    bell = sim.devices_by_id["bell-front"]
    bell.set(sim, True, person=True)
    tid = sim.new_task_id()
    notify(sim, p, tid, "Someone is at the front door.", "info")
    door_xy = sim.home.places["door"]
    yield from robot_to(sim, tid, "visitor", 1, "hall", face=math.atan2(door_xy[1] - sim.home.places["hall"][1], door_xy[0] - sim.home.places["hall"][0]))
    yield from wait(rng.uniform(2, 6))
    if rng.random() < 0.7:
        p.say(sim, str(rng.choice(DOOR_IN)), "open_door")
        sim.task("visitor", 2, "lock-front", "unlock", "assigned", tid=tid)
        sim.devices_by_id["lock-front"].set(sim, False, by="hub")
        yield from wait(rng.uniform(2, 5))
        sim.devices_by_id["door-front"].set(sim, True)
        guest = Person(sim, "visitor", None, door_xy, 40)
        guest.posture = "standing"
        sim.people.append(guest)
        sim.objects_seen_visitor = True
        yield from wait(rng.uniform(1, 3))
        guest.walk_to(sim, sim.home.places["hall"])
        yield from wait(rng.uniform(3, 6))
        sim.devices_by_id["door-front"].set(sim, False)
        yield from wait(rng.uniform(5, 10))
        sim.devices_by_id["lock-front"].set(sim, True, by="auto")
        sim.task("visitor", 2, "lock-front", "unlock", "done", tid=tid)
        sim.robot.looking_for = {"visitor"}
        guest.walk_to(sim, sim.home.places["sofa"])
        yield from wait(rng.uniform(4, 10))
        sim.robot.looking_for = set()
    else:
        p.say(sim, str(rng.choice(DOOR_OUT)), "decline")
        sim.publish(sim.robot.id, "say", {"task": tid, "text": "Sorry, nobody can come to the door now. Please come back later."})
        yield from wait(rng.uniform(4, 8))
    sim.task("visitor", 3, "all", "close", "done", tid=tid)
    sim.robot.goto(sim, "dock")


def tea(sim):
    rng, p = sim.rng, sim.people[0]
    yield from wait(rng.uniform(2, 6))
    p.say(sim, str(rng.choice(TEA)), "tea")
    tid = sim.new_task_id()
    kettle = sim.devices_by_id["plug-kettle"]
    sim.task("tea", 1, kettle.id, "power", "assigned", tid=tid)
    kettle.set(sim, True)
    sim.climate["kitchen"].heat = 0.6
    sim.task("tea", 2, sim.arm.id, "pick_place", "assigned", obj="mug", place="kettle", tid=tid)
    yield from pick_place(sim, tid, "mug", sim.kettle_spot, "counter")
    sim.task("tea", 2, sim.arm.id, "pick_place", "done", obj="mug", tid=tid)
    yield from until(lambda: sim.t - sim.tea_t0 > sim.boil_s, timeout=400)
    kettle.set(sim, False)
    sim.climate["kitchen"].heat = 0.0
    sim.task("tea", 1, kettle.id, "power", "done", tid=tid)
    notify(sim, p, tid, "Your water has boiled. The mug is next to the kettle.")
    yield from wait(rng.uniform(3, 10))
    p.ack(sim, tid)
    p.walk_to(sim, sim.home.places["counter"])
    yield from until(lambda: not p.moving, timeout=120)
    yield from wait(rng.uniform(10, 30))
    sim.task("tea", 3, "all", "close", "done", tid=tid)


def find(sim):
    rng, p, rb = sim.rng, sim.people[0], sim.robot
    obj = sim.lost
    yield from wait(rng.uniform(2, 6))
    p.say(sim, str(rng.choice(FIND)).format(o=obj), "find", obj=obj)
    tid = sim.new_task_id()
    rb.looking_for = {obj}
    where = sim.home.room_of(sim.objects[obj]["pos"])
    order = sorted(ROOMS, key=lambda k: math.dist(sim.home.centre(k), (rb.x, rb.y)))
    order = [k for k in order if k != where][: int(rng.integers(0, 3))] + [where]
    step = 0
    for room in order:
        step += 1
        yield from robot_to(sim, tid, "find", step, sim.home.random_point(room, 0.7), label=room)
        for k in range(8):
            if obj in rb.seen:
                break
            rb.goal = (rb.x, rb.y, rb.th + math.pi / 4)
            rb.status = "active"
            yield from until(lambda: rb.arrived, timeout=30)
            yield from wait(1.2)
        if obj in rb.seen:
            break
    rb.looking_for = set()
    if obj in rb.seen:
        near = min(PLACE_WORDS, key=lambda k: math.dist(sim.home.places[k], sim.objects[obj]["pos"][:2]))
        notify(sim, p, tid, f"Your {obj} are in the {ROOM_WORDS[where]}, near {PLACE_WORDS[near]}." if obj in ("keys", "glasses") else f"Your {obj} is in the {ROOM_WORDS[where]}, near {PLACE_WORDS[near]}.")
        status = "done"
    else:
        notify(sim, p, tid, f"I could not find your {obj}.", "warning")
        status = "failed"
    yield from wait(rng.uniform(2, 6))
    p.ack(sim, tid, ok=status == "done")
    sim.task("find", step + 1, "all", "close", status, tid=tid)
    rb.goto(sim, "dock")


ACTIVITIES = {"fetch": (fetch, 0.25), "medication": (medication, 0.15), "fall": (fall, 0.15), "visitor": (visitor, 0.15), "tea": (tea, 0.15), "find": (find, 0.15)}


# ---- episodes ------------------------------------------------------------------------------------
def build(rng, epoch_ms, activity):
    sim = Sim(rng, epoch_ms)
    h = sim.home
    start = str(rng.choice(["sofa", "sofa", "sofa", "bed", "table"]))
    age = int(rng.integers(60, 92)) if rng.random() < 0.6 else int(rng.integers(25, 60))
    p = Person(sim, "p1", "watch-1", h.places[start], age)
    p.at = start
    p.posture = "lying" if start == "bed" and rng.random() < 0.5 else "sitting"
    sim.people.append(p)
    if rng.random() < 0.35:
        other = str(rng.choice([k for k in ("sofa", "table", "bed", "shelf") if k != start]))
        q = Person(sim, "p2", "watch-2", h.places[other], int(rng.integers(25, 90)))
        sim.people.append(q)
        sim.wanderer = q
    sim.robot = Robot(sim, "tb-1", h.places["dock"])
    sim.arm = Arm(sim, "arm-1")
    # Objects on the counter, within reach of the arm: along the counter, behind the base.
    a = sim.arm
    along = np.array([-math.sin(a.yaw), math.cos(a.yaw)])
    back = -np.array([math.cos(a.yaw), math.sin(a.yaw)])
    offsets = rng.permutation([-0.55, -0.35, 0.35, 0.55, 0.15])
    for i, cls in enumerate(ON_COUNTER):
        xy = a.base[:2] + along * offsets[i] + back * rng.uniform(0.0, 0.12)
        sim.objects[cls] = {"cls": cls, "pos": (xy[0], xy[1], 0.95), "on": "counter"}
    xy = a.base[:2] + along * offsets[4] + back * 0.05
    sim.kettle_spot = (xy[0], xy[1], 0.95)
    sim.lost = str(rng.choice(LOOSE))
    for cls in LOOSE:
        place = str(rng.choice(["sofa", "table", "bed", "shelf", "sink"]))
        px, py = h.places[place]
        sim.objects[cls] = {"cls": cls, "pos": (px + rng.normal(0, 0.2), py + rng.normal(0, 0.2), 0.5), "on": place}
    sim.climate = {room: Climate(sim, room) for room in ROOMS}
    sim.devices = [Motion(sim, room) for room in ROOMS] + list(sim.climate.values())
    sim.devices += [
        Plug(sim, "kettle", 2000),
        Plug(sim, "tv", 95) if rng.random() < 0.5 else Plug(sim, "lamp", 9),
        Switch(sim, "door-front", "open", False, "hall"),
        Switch(sim, "lock-front", "locked", True, "hall"),
        Switch(sim, "bell-front", "ring", False, "hall"),
        Switch(sim, "pillbox", "open", False, "kitchen"),
    ]
    sim.devices_by_id = {d.id: d for d in sim.devices}
    sim.boil_s = rng.uniform(80, 160)
    sim.tea_t0 = 0.0
    if activity == "tea":
        sim.tea_t0 = None
    script = ACTIVITIES[activity][0](sim)
    return sim, script, background(sim)


def background(sim):
    """A second person (if any) moves around now and then; the TV/lamp plug may switch."""
    rng = sim.rng
    q = getattr(sim, "wanderer", None)
    plug = [d for d in sim.devices if isinstance(d, Plug) and d.id != "plug-kettle"][0]
    while True:
        if q is not None and not q.moving and rng.random() < DT / 40:
            q.walk_to(sim, sim.home.places[str(rng.choice(["sofa", "table", "bed", "shelf", "sink"]))], then="sitting")
        if rng.random() < DT / 120:
            plug.set(sim, not plug.on)
        yield


def episode(rng, epoch_ms, activity):
    """Run one episode; returns (sim, messages sorted by time)."""
    sim, script, bg = build(rng, epoch_ms, activity)

    def both():
        for _ in script:
            next(bg)
            carry(sim)
            if getattr(sim, "tea_t0", 0.0) is None and sim.devices_by_id["plug-kettle"].on:
                sim.tea_t0 = sim.t
            yield

    sim.run(both())
    sim.messages.sort(key=lambda m: m["value"]["hdr"]["t"])
    return sim
