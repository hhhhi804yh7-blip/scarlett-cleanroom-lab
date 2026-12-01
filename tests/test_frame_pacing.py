import unittest

from scarlett_lab.frame_pacing import (
    benchmark_frame_pacing_60fps,
    simulate_coupled_variable_dt,
    simulate_decoupled_60fps,
)


class TestFramePacing(unittest.TestCase):
    def test_decoupled_60fps_matches_exact_physics_across_frame_rates(self) -> None:
        res_60 = simulate_decoupled_60fps([1.0 / 60.0] * 120, fixed_dt=1.0 / 30.0)
        res_120 = simulate_decoupled_60fps([1.0 / 120.0] * 240, fixed_dt=1.0 / 30.0)
        self.assertEqual(res_60["physics_ticks"], 60)
        self.assertEqual(res_120["physics_ticks"], 60)
        self.assertAlmostEqual(res_60["final_pos_x"], res_120["final_pos_x"], places=9)

    def test_coupled_variable_dt_drifts_while_decoupled_stays_exact(self) -> None:
        jitter_dts = [0.008, 0.025, 0.016, 0.017, 0.034] * 20  # sum = 2.000s
        coupled = simulate_coupled_variable_dt(jitter_dts)
        decoupled = simulate_decoupled_60fps(jitter_dts, fixed_dt=1.0 / 30.0)
        exact_30hz = simulate_decoupled_60fps([1.0 / 30.0] * 60, fixed_dt=1.0 / 30.0)
        self.assertAlmostEqual(decoupled["final_pos_x"], exact_30hz["final_pos_x"], places=9)
        self.assertNotAlmostEqual(coupled[-1], exact_30hz["final_pos_x"], places=1)

    def test_60fps_benchmark_is_monotonic(self) -> None:
        res = benchmark_frame_pacing_60fps(seconds=2.0)
        self.assertEqual(res["render_frames"], 120)
        self.assertTrue(res["strictly_increasing_60fps_motion"])


if __name__ == "__main__":
    unittest.main()
