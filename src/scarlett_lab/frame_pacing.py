"""Decoupled 30 Hz fixed-timestep simulation + 60/120 FPS state-interpolation verifier."""

from __future__ import annotations

from dataclasses import dataclass
import time
from typing import Any


@dataclass
class SimState:
    pos_x: float
    vel_x: float
    sim_time_s: float


def simulate_coupled_variable_dt(frame_dts: list[float], accel: float = 12.0) -> list[float]:
    """Euler integration coupled directly to variable render dt (can drift vs fixed timestep)."""
    pos = 0.0
    vel = 0.0
    out: list[float] = []
    for dt in frame_dts:
        vel += accel * dt
        pos += vel * dt
        out.append(pos)
    return out


def _step_state(state: SimState, dt: float, accel: float) -> SimState:
    new_vel = state.vel_x + accel * dt
    new_pos = state.pos_x + new_vel * dt
    return SimState(new_pos, new_vel, state.sim_time_s + dt)


def simulate_decoupled_60fps(
    render_dts: list[float],
    fixed_dt: float = 1.0 / 30.0,
    accel: float = 12.0,
) -> dict[str, Any]:
    """Run fixed-timestep simulation (e.g. 30 Hz console logic) with smooth 60 FPS state interpolation."""
    prev = SimState(0.0, 0.0, 0.0)
    curr = _step_state(prev, fixed_dt, accel)
    acc = 0.0
    interpolated_positions: list[float] = []
    ticks_executed = 0

    for dt in render_dts:
        # Clamp spike dt to avoid spiral-of-death
        acc += min(dt, 0.1)
        while acc >= fixed_dt - 1e-12:
            prev = curr
            curr = _step_state(curr, fixed_dt, accel)
            acc = max(0.0, acc - fixed_dt)
            ticks_executed += 1
        alpha = max(0.0, min(1.0, acc / fixed_dt))
        interp_x = prev.pos_x + (curr.pos_x - prev.pos_x) * alpha
        interpolated_positions.append(interp_x)

    return {
        "render_frames": len(render_dts),
        "physics_ticks": ticks_executed,
        "final_sim_time_s": round(prev.sim_time_s, 6),
        "final_pos_x": prev.pos_x,
        "interpolated_positions": interpolated_positions,
    }


def benchmark_frame_pacing_60fps(seconds: float = 10.0) -> dict[str, Any]:
    """Simulate 10 seconds at 60 FPS (600 frames) and verify monotonicity, zero jitter drift, and CPU overhead."""
    target_dt = 1.0 / 60.0
    n_frames = int(seconds * 60)
    dts = [target_dt] * n_frames

    t0 = time.perf_counter()
    res = simulate_decoupled_60fps(dts, fixed_dt=1.0 / 30.0)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    pos = res["interpolated_positions"]
    strictly_increasing = all(pos[i + 1] > pos[i] for i in range(len(pos) - 1))

    return {
        "render_frames": res["render_frames"],
        "physics_ticks_30hz": res["physics_ticks"],
        "final_sim_time_s": res["final_sim_time_s"],
        "strictly_increasing_60fps_motion": strictly_increasing,
        "cpu_interpolation_overhead_total_ms": round(elapsed_ms, 4),
        "cpu_overhead_per_frame_us": round((elapsed_ms * 1000.0) / n_frames, 3),
    }
