"""Numpy twin of the righting controller's quaternion math (no torch on Mac).

Verifies the algebra the controller relies on:
- w = u x z_hat rotated 90 deg brings the cup's lying axis to vertical
- the grasp quat (0, cos(psi/2), sin(psi/2), 0) puts finger travel
  perpendicular to the lying axis with the hand pointing down

    ~/.venvs/hearth-assets/bin/python tests/test_righting_math.py
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def quat_mul(a, b):
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return np.array(
        [
            aw * bw - ax * bx - ay * by - az * bz,
            aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
        ]
    )


def quat_from_angle_axis(angle, axis):
    return np.concatenate([[np.cos(angle / 2)], np.sin(angle / 2) * np.asarray(axis)])


def rotate(q, v):
    w, x, y, z = q
    qv = np.array([x, y, z])
    return v + 2 * np.cross(qv, np.cross(qv, v) + w * v)


def test_righting_quat_math():
    rng = np.random.default_rng(0)
    z_hat = np.array([0.0, 0.0, 1.0])
    for _ in range(200):
        az = rng.uniform(-np.pi, np.pi)
        u = np.array([np.cos(az), np.sin(az), 0.0])  # horizontal lying axis

        # rotation axis: R(90, u x z) @ u == z
        w_axis = np.cross(u, z_hat)
        w_axis = w_axis / np.linalg.norm(w_axis)
        q90 = quat_from_angle_axis(np.pi / 2, w_axis)
        assert np.allclose(rotate(q90, u), z_hat, atol=1e-9)

        # grasp quat: hand z down, finger travel (hand y) perpendicular to u
        psi = np.arctan2(-u[1], -u[0])
        gq = np.array([0.0, np.cos(psi / 2), np.sin(psi / 2), 0.0])
        hand_z = rotate(gq, z_hat)
        hand_y = rotate(gq, np.array([0.0, 1.0, 0.0]))
        assert np.allclose(hand_z, -z_hat, atol=1e-9), hand_z  # pointing down
        assert abs(np.dot(hand_y, u)) < 1e-9, (hand_y, u)  # travel perp to axis
        assert abs(hand_y[2]) < 1e-9  # travel horizontal

        # partial rotation keeps |q|=1 and interpolates the axis monotonically
        prev_z = -1.0
        for ang in np.linspace(0, np.pi / 2, 10):
            q = quat_mul(quat_from_angle_axis(ang, w_axis), gq)
            assert abs(np.linalg.norm(q) - 1.0) < 1e-9
            uz = rotate(quat_from_angle_axis(ang, w_axis), u)[2]
            assert uz >= prev_z - 1e-12
            prev_z = uz

    print("RIGHTING_MATH_OK")


if __name__ == "__main__":
    test_righting_quat_math()
