import os
import struct
import sys
import unittest

from scarlett_lab.gpu_probe import VulkanComputeContext
from scarlett_lab.rdna2_lifter import (
    OP_SOPP_ENDPGM,
    OP_SOPP_WAITCNT,
    OP_VOP1_MOV_B32,
    OP_VOP2_ADD_F32,
    build_sample_rdna2_fma_like_kernel,
    decode_rdna2_words,
    emit_spirv_compute,
    encode_sopp,
    encode_vop1,
    encode_vop2,
    lift_rdna2_to_ssa,
    optimize_ssa_ir,
)


class TestRdna2Lifter(unittest.TestCase):
    def test_encode_decode_roundtrip(self) -> None:
        words = [
            encode_vop1(OP_VOP1_MOV_B32, 3, 256 + 1),
            encode_vop2(OP_VOP2_ADD_F32, 0, 3, 256 + 0),
            encode_sopp(OP_SOPP_WAITCNT, 0x0F70),
            encode_sopp(OP_SOPP_ENDPGM, 0),
        ]
        insts = decode_rdna2_words(words)
        self.assertEqual([i.mnemonic for i in insts], ["v_mov_b32", "v_add_f32", "s_waitcnt", "s_endpgm"])
        self.assertEqual(insts[0].dst, "v3")
        self.assertEqual(insts[0].src0, "v1")
        self.assertEqual(insts[2].imm, 0x0F70)

    def test_ssa_optimization_and_spirv_structure(self) -> None:
        decoded = decode_rdna2_words(build_sample_rdna2_fma_like_kernel())
        ssa = lift_rdna2_to_ssa(decoded, name="test_kernel", initial_wave_width=64)
        opt = optimize_ssa_ir(ssa, target_wave_width=32)

        self.assertEqual(opt.pruned_waitcnt, 2)
        self.assertEqual(opt.eliminated_dead_ops, 1)
        self.assertEqual(opt.lowered_wave64_ops, 1)
        self.assertEqual(opt.local_size_x, 32)

        spv = emit_spirv_compute(opt)
        self.assertEqual(spv[0], 0x07230203)
        self.assertEqual(spv[1], 0x00010300)
        bound = spv[3]
        self.assertGreater(bound, 10)

        # Walk every SPIR-V instruction word count cleanly to EOF
        cursor = 5
        while cursor < len(spv):
            wc = spv[cursor] >> 16
            self.assertGreaterEqual(wc, 1)
            cursor += wc
        self.assertEqual(cursor, len(spv))

    @unittest.skipIf(os.environ.get("SCARLETT_CI_NO_GPU") == "1" or sys.platform != "win32", "Requires Windows + physical Vulkan GPU")
    def test_live_vulkan_gpu_execution(self) -> None:
        decoded = decode_rdna2_words(build_sample_rdna2_fma_like_kernel())
        ssa = lift_rdna2_to_ssa(decoded, name="live_gpu_test", initial_wave_width=64)
        opt = optimize_ssa_ir(ssa, target_wave_width=32)
        spv = emit_spirv_compute(opt)

        in_a = [float(i) * 0.5 + 1.0 for i in range(1024)]
        in_b = [float(i % 17) * 0.25 + 0.5 for i in range(1024)]
        expected = [((a * b) + a) - b for a, b in zip(in_a, in_b)]

        with VulkanComputeContext() as ctx:
            res = ctx.run_spirv_compute(spv, in_a, in_b, local_size_x=opt.local_size_x)

        max_err = max(abs(g - e) for g, e in zip(res["output"], expected))
        self.assertLess(max_err, 1e-4)
        self.assertGreater(res["pipeline_cache_bytes"], 0)


if __name__ == "__main__":
    unittest.main()
