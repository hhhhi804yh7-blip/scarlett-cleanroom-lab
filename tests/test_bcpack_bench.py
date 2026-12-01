import unittest

import numpy as np

from scarlett_lab.bcpack_bench import (
    analyze_bc7_mode_histogram,
    decode_bc1_batch_vectorized,
    decode_bc1_block_reference,
)


class TestBcpackBench(unittest.TestCase):
    def test_bc1_vectorized_matches_scalar_reference(self) -> None:
        rng = np.random.default_rng(123)
        blocks = rng.integers(0, 256, size=(64, 8), dtype=np.uint8)
        vec_rgba = decode_bc1_batch_vectorized(blocks)
        self.assertEqual(vec_rgba.shape, (64, 16, 4))
        for i in range(64):
            ref = decode_bc1_block_reference(blocks[i].tobytes())
            got = [tuple(int(v) for v in px) for px in vec_rgba[i]]
            self.assertEqual(got, ref)

    def test_bc7_mode_histogram(self) -> None:
        blocks = np.zeros((10, 16), dtype=np.uint8)
        blocks[0, 0] = 0b00000001  # mode 0
        blocks[1, 0] = 0b00000010  # mode 1
        blocks[2, 0] = 0b00000100  # mode 2
        blocks[3, 0] = 0b10000000  # mode 7
        blocks[4, 0] = 0b00000000  # reserved
        hist = analyze_bc7_mode_histogram(blocks)
        self.assertEqual(hist["mode_0"], 1)
        self.assertEqual(hist["mode_1"], 1)
        self.assertEqual(hist["mode_2"], 1)
        self.assertEqual(hist["mode_7"], 1)
        self.assertEqual(hist["reserved"], 6)


if __name__ == "__main__":
    unittest.main()
