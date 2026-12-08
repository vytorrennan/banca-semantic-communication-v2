"""Fidelity contracts for the IoRT messages, in sembench's structured form.

`exact`: every field must arrive unchanged (a plain bit pipe).
`telemetry`: measured floats may differ by an absolute tolerance no larger than the
sensor's own noise or resolution, or what the consumer needs (see docs/iort/DESIGN.md).
Integers, strings, booleans, identifiers and the header are always exact.
"""

MAX_DETECTIONS = 16
SCAN_BEAMS = 36
FALL_SAMPLES = 25

# path -> (tolerance, reason)
FIELDS = {
    "/odom/pose/x": (0.01, "localization accuracy ~5 cm"),
    "/odom/pose/y": (0.01, "localization accuracy ~5 cm"),
    "/odom/pose/th": (0.005, "heading, 0.3 deg"),
    "/odom/twist/v": (0.01, "wheel odometry noise"),
    "/odom/twist/w": (0.01, "wheel odometry noise"),
    "/nav/remaining_m": (0.05, "progress report"),
    "/nav/goal/x": (0.01, "goal pose"),
    "/nav/goal/y": (0.01, "goal pose"),
    "/nav/goal/th": (0.005, "goal heading"),
    "/state/volt": (0.05, "battery voltage"),
    "/joints/tau": (0.1, "joint torque estimate noise ~0.15 N m"),
    "/joints/qd": (0.005, "velocity noise ~1e-3 rad/s"),
    "/joints/q": (0.001, "monitoring; 1 mrad is ~1 mm at the tool"),
    "/tcp/p": (0.001, "tool position, 1 mm"),
    "/tcp/r": (0.005, "tool orientation, 0.3 deg"),
    "/ft/f": (0.2, "force noise ~0.15 N"),
    "/ft/t": (0.005, "torque noise ~0.004 N m"),
    "/grip/pos": (0.001, "finger opening, 1 mm"),
    "/grip/force": (0.5, "grip force"),
    "/vitals/skin_c": (0.1, "skin temperature sensor resolution"),
    "/fall/conf": (0.01, "classifier score"),
    "/fall/impact_g": (0.05, "peak acceleration"),
    "/fall/acc": (0.02, "accelerometer noise ~0.03-0.05 g"),
    "/intent/conf": (0.01, "speech recognizer score"),
    "/det/objects/conf": (0.01, "detector score"),
    "/det/objects/x": (0.02, "object position noise 2-6 cm"),
    "/det/objects/y": (0.02, "object position noise 2-6 cm"),
    "/scan/ranges": (0.02, "2D LiDAR accuracy +-2-3 cm"),
    "/iot/temp_c": (0.1, "thermometer accuracy +-0.2-0.5 C"),
    "/iot/rh": (1.0, "hygrometer accuracy +-2-3 %"),
    "/iot/power_w": (1.0, "plug power meter"),
    "/iot/kwh": (0.001, "energy counter, 1 Wh"),
}


def tolerances():
    """Concrete JSON-pointer tolerances for every list index the generator can emit."""
    out = {}
    for path, (tol, _) in FIELDS.items():
        if path in ("/joints/q", "/joints/qd", "/joints/tau"):
            out.update({f"{path}/{i}": tol for i in range(6)})
        elif path in ("/tcp/p", "/tcp/r", "/ft/f", "/ft/t"):
            out.update({f"{path}/{i}": tol for i in range(3)})
        elif path == "/scan/ranges":
            out.update({f"{path}/{i}": tol for i in range(SCAN_BEAMS)})
        elif path == "/fall/acc":
            out.update({f"{path}/{k}/{j}": tol for k in range(FALL_SAMPLES) for j in range(3)})
        elif path.startswith("/det/objects/"):
            field = path.rsplit("/", 1)[1]
            out.update({f"/det/objects/{i}/{field}": tol for i in range(MAX_DETECTIONS)})
        else:
            out[path] = tol
    return out


def contract(kind="telemetry"):
    base = {"objective": "fidelity", "deadline_ms": 30000, "require_accepted": True}
    if kind == "exact":
        return dict(base, absolute_tolerances={})
    if kind == "telemetry":
        return dict(base, absolute_tolerances=tolerances())
    raise ValueError(kind)
