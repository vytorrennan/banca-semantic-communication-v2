"""A UR5e-class 6-DOF arm: DH kinematics, damped least-squares IK, quintic joint
trajectories, gravity joint torques and a wrist force/torque model."""

import math

import numpy as np

# UR5e standard DH parameters (Universal Robots): d, a, alpha.
D = np.array([0.1625, 0.0, 0.0, 0.1333, 0.0997, 0.0996])
A = np.array([0.0, -0.425, -0.3922, 0.0, 0.0, 0.0])
ALPHA = np.array([math.pi / 2, 0.0, 0.0, math.pi / 2, -math.pi / 2, 0.0])
# Link masses (kg, UR5e datasheet split) placed at link midpoints, plus the gripper.
MASS = np.array([3.761, 8.058, 2.846, 1.37, 1.3, 0.365])
GRIPPER_KG = 0.925  # Robotiq 2F-85
TOOL = 0.16  # flange to fingertip centre (m)
G = 9.81
HOME = np.array([0.0, -1.5708, 1.5708, -1.5708, -1.5708, 0.0])


def frames(q):
    """Homogeneous transforms of every joint frame, base first."""
    T = np.eye(4)
    out = [T]
    for i in range(6):
        ct, st = math.cos(q[i]), math.sin(q[i])
        ca, sa = math.cos(ALPHA[i]), math.sin(ALPHA[i])
        Ti = np.array(
            [
                [ct, -st * ca, st * sa, A[i] * ct],
                [st, ct * ca, -ct * sa, A[i] * st],
                [0, sa, ca, D[i]],
                [0, 0, 0, 1],
            ]
        )
        T = T @ Ti
        out.append(T)
    return out


def fk(q):
    """Tool-centre pose in the base frame (4x4)."""
    T = frames(q)[-1].copy()
    T[:3, 3] += T[:3, 2] * TOOL
    return T


def rotvec(R):
    """Axis-angle vector of a rotation matrix (UR 'rx, ry, rz')."""
    c = max(-1.0, min(1.0, (np.trace(R) - 1) / 2))
    th = math.acos(c)
    if th < 1e-9:
        return np.zeros(3)
    if math.pi - th < 1e-6:
        # Near pi: axis from the largest diagonal term.
        k = int(np.argmax(np.diag(R)))
        v = R[:, k] + np.eye(3)[k]
        return th * v / np.linalg.norm(v)
    w = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]]) / (2 * math.sin(th))
    return th * w


def down(yaw):
    """Tool z pointing down, rotated by yaw about the vertical."""
    cy, sy = math.cos(yaw), math.sin(yaw)
    return np.array([[cy, sy, 0], [sy, -cy, 0], [0, 0, -1.0]])


def ik(target_p, target_R, q0, iters=300):
    """Damped least squares on position + orientation error; returns (q, error_m)."""
    q = np.array(q0, float)
    lam = 0.05
    for _ in range(iters):
        T = fk(q)
        ep = target_p - T[:3, 3]
        eR = 0.5 * (
            np.cross(T[:3, 0], target_R[:, 0]) + np.cross(T[:3, 1], target_R[:, 1]) + np.cross(T[:3, 2], target_R[:, 2])
        )
        e = np.concatenate([ep, 0.5 * eR])
        if np.linalg.norm(ep) < 2e-4 and np.linalg.norm(eR) < 2e-3:
            break
        J = np.zeros((6, 6))
        h = 1e-6
        for i in range(6):
            dq = q.copy()
            dq[i] += h
            Td = fk(dq)
            J[:3, i] = (Td[:3, 3] - T[:3, 3]) / h
            dR = Td[:3, :3] @ T[:3, :3].T
            J[3:, i] = 0.5 * np.array([dR[2, 1] - dR[1, 2], dR[0, 2] - dR[2, 0], dR[1, 0] - dR[0, 1]]) / h
        dq = J.T @ np.linalg.solve(J @ J.T + lam**2 * np.eye(6), e)
        q += np.clip(dq, -0.2, 0.2)
        q = (q + math.pi) % (2 * math.pi) - math.pi
    return q, float(np.linalg.norm(target_p - fk(q)[:3, 3]))


def gravity(q, payload=0.0):
    """Static joint torques (N m) from link and payload weight: tau = dU/dq."""

    def potential(qq):
        fr = frames(qq)
        u = 0.0
        for i in range(6):
            mid = (fr[i][:3, 3] + fr[i + 1][:3, 3]) / 2
            u += MASS[i] * G * mid[2]
        tcp = fk(qq)[:3, 3]
        u += (GRIPPER_KG + payload) * G * tcp[2]
        return u

    u0 = potential(q)
    tau = np.zeros(6)
    for i in range(6):
        dq = np.array(q, float)
        dq[i] += 1e-6
        tau[i] = (potential(dq) - u0) / 1e-6
    return tau


def quintic(q0, q1, duration, t):
    """Position and velocity on a rest-to-rest quintic joint trajectory."""
    s = min(max(t / duration, 0.0), 1.0)
    pos = 10 * s**3 - 15 * s**4 + 6 * s**5
    vel = (30 * s**2 - 60 * s**3 + 30 * s**4) / duration
    return q0 + (q1 - q0) * pos, (q1 - q0) * vel


def move_time(q0, q1, vmax=1.0):
    """Duration so the quintic peak speed (1.875 x mean) stays under vmax rad/s."""
    return max(1.0, 1.875 * float(np.max(np.abs(q1 - q0))) / vmax)
