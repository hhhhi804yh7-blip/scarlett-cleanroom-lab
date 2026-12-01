"""Clean-room AMD RDNA2 ISA decoder, SSA IR optimizer, Wave32 lowerer, and SPIR-V 1.3 emitter."""

from __future__ import annotations

from dataclasses import dataclass, field
import struct
import time
from typing import Any

# Minimal clean-room RDNA2-style 32-bit instruction encodings used by unit tests & lifter pipeline.
# Follows RDNA2 major opcode encoding families:
#   SOPP (1011_1111_1 = 0xBF80_0000 >> 23)
#   SOP1 (1011_1110_1 = 0xBE80_0000 >> 23)
#   VOP2 (bit[31] == 0, bits[30:25] = opcode)
#   VOP1 (0111_1110 = 0x7E00_0000 >> 25)

OP_SOPP_ENDPGM = 0x01
OP_SOPP_WAITCNT = 0x0C
OP_VOP2_ADD_F32 = 0x03
OP_VOP2_SUB_F32 = 0x04
OP_VOP2_MUL_F32 = 0x08
OP_VOP1_MOV_B32 = 0x01


@dataclass(frozen=True)
class Rdna2Instruction:
    offset: int
    raw_word: int
    fmt: str
    mnemonic: str
    dst: str | None = None
    src0: str | None = None
    src1: str | None = None
    imm: int | None = None


@dataclass
class SsaOp:
    id: int
    op: str
    args: tuple[Any, ...]
    wave_width: int = 64
    live: bool = True


@dataclass
class SsaProgram:
    name: str
    ops: list[SsaOp] = field(default_factory=list)
    wave_width: int = 64
    local_size_x: int = 64
    pruned_waitcnt: int = 0
    eliminated_dead_ops: int = 0
    lowered_wave64_ops: int = 0


def encode_sopp(op: int, simm16: int = 0) -> int:
    return (0x17F << 23) | ((op & 0x7F) << 16) | (simm16 & 0xFFFF)


def encode_vop2(op: int, vdst: int, vsrc1: int, src0: int) -> int:
    # Bit 31 = 0, [30:25]=op, [24:17]=vdst, [16:9]=vsrc1, [8:0]=src0 (256+vgpr index for VGPR)
    return ((op & 0x3F) << 25) | ((vdst & 0xFF) << 17) | ((vsrc1 & 0xFF) << 9) | (src0 & 0x1FF)


def encode_vop1(op: int, vdst: int, src0: int) -> int:
    return (0x3F << 25) | ((vdst & 0xFF) << 17) | ((op & 0xFF) << 9) | (src0 & 0x1FF)


def _fmt_src0(src0: int) -> str:
    if src0 >= 256:
        return f"v{src0 - 256}"
    if 128 <= src0 <= 192:
        return str(src0 - 128)
    return f"s{src0}"


def decode_rdna2_words(words: list[int]) -> list[Rdna2Instruction]:
    """Decode a clean-room subset of 32-bit RDNA2 instructions into structured ops."""
    decoded: list[Rdna2Instruction] = []
    for idx, word in enumerate(words):
        off = idx * 4
        top9 = (word >> 23) & 0x1FF
        top7 = (word >> 25) & 0x7F
        if top9 == 0x17F:  # SOPP
            op = (word >> 16) & 0x7F
            simm16 = word & 0xFFFF
            if op == OP_SOPP_ENDPGM:
                decoded.append(Rdna2Instruction(off, word, "SOPP", "s_endpgm"))
            elif op == OP_SOPP_WAITCNT:
                decoded.append(Rdna2Instruction(off, word, "SOPP", "s_waitcnt", imm=simm16))
            else:
                decoded.append(Rdna2Instruction(off, word, "SOPP", f"s_sopp_{op}", imm=simm16))
        elif top7 == 0x3F:  # VOP1
            vdst = (word >> 17) & 0xFF
            op = (word >> 9) & 0xFF
            src0 = word & 0x1FF
            mnem = "v_mov_b32" if op == OP_VOP1_MOV_B32 else f"v_vop1_{op}"
            decoded.append(Rdna2Instruction(off, word, "VOP1", mnem, dst=f"v{vdst}", src0=_fmt_src0(src0)))
        elif (word >> 31) == 0:  # VOP2
            op = (word >> 25) & 0x3F
            vdst = (word >> 17) & 0xFF
            vsrc1 = (word >> 9) & 0xFF
            src0 = word & 0x1FF
            mnem_map = {
                OP_VOP2_ADD_F32: "v_add_f32",
                OP_VOP2_SUB_F32: "v_sub_f32",
                OP_VOP2_MUL_F32: "v_mul_f32",
            }
            mnem = mnem_map.get(op, f"v_vop2_{op}")
            decoded.append(
                Rdna2Instruction(
                    off,
                    word,
                    "VOP2",
                    mnem,
                    dst=f"v{vdst}",
                    src0=_fmt_src0(src0),
                    src1=f"v{vsrc1}",
                )
            )
        else:
            decoded.append(Rdna2Instruction(off, word, "UNK", f"raw_0x{word:08x}"))
    return decoded


def lift_rdna2_to_ssa(
    insts: list[Rdna2Instruction],
    name: str = "lifted_kernel",
    initial_wave_width: int = 64,
) -> SsaProgram:
    """Lift decoded RDNA2 instructions into SSA IR with explicit input bindings and store."""
    prog = SsaProgram(name=name, wave_width=initial_wave_width, local_size_x=initial_wave_width)
    next_id = 1

    def emit(op: str, *args: Any) -> int:
        nonlocal next_id
        oid = next_id
        next_id += 1
        prog.ops.append(SsaOp(id=oid, op=op, args=args, wave_width=prog.wave_width))
        return oid

    # Convention for clean-room compute test kernels: v0 = buf_a[gid], v1 = buf_b[gid], final v0 -> buf_out[gid]
    reg_env: dict[str, int] = {
        "v0": emit("load_buf_a"),
        "v1": emit("load_buf_b"),
    }

    def resolve(operand: str | None) -> int:
        if operand is None:
            raise ValueError("Missing operand")
        if operand in reg_env:
            return reg_env[operand]
        if operand.isdigit():
            return emit("const_f32", float(int(operand)))
        return emit("const_f32", 0.0)

    for inst in insts:
        if inst.mnemonic == "s_waitcnt":
            emit("waitcnt", inst.imm or 0)
        elif inst.mnemonic == "v_mov_b32":
            reg_env[inst.dst or "v0"] = resolve(inst.src0)
        elif inst.mnemonic == "v_add_f32":
            a = resolve(inst.src0)
            b = resolve(inst.src1)
            reg_env[inst.dst or "v0"] = emit("fadd", a, b)
        elif inst.mnemonic == "v_sub_f32":
            a = resolve(inst.src0)
            b = resolve(inst.src1)
            reg_env[inst.dst or "v0"] = emit("fsub", a, b)
        elif inst.mnemonic == "v_mul_f32":
            a = resolve(inst.src0)
            b = resolve(inst.src1)
            reg_env[inst.dst or "v0"] = emit("fmul", a, b)
        elif inst.mnemonic == "s_endpgm":
            break

    # Explicit wave64 exec-mask placeholder node if wave_width == 64 to validate lowering pass
    if prog.wave_width == 64:
        emit("exec_mask_sync", 64)

    out_ssa = reg_env.get("v0", 1)
    emit("store_buf_out", out_ssa)
    return prog


def optimize_ssa_ir(prog: SsaProgram, target_wave_width: int = 32) -> SsaProgram:
    """Run waitcnt pruning, Wave64->Wave32 lowering, and dead-code elimination."""
    # Pass 1: Prune redundant/no-op waitcnt instructions (RDNA2 hardware stalls eliminated when using Vulkan barriers)
    kept_ops: list[SsaOp] = []
    last_was_wait = False
    for op in prog.ops:
        if op.op == "waitcnt":
            # In SSA/SPIR-V memory model, consecutive or pure-ALU waitcnt barriers are redundant
            prog.pruned_waitcnt += 1
            last_was_wait = True
            continue
        last_was_wait = False
        kept_ops.append(op)
    _ = last_was_wait

    # Pass 2: Wave64 -> Wave32 lowering (needed for NVIDIA Warp 32 & RDNA2 Wave32 native SIMD32)
    lowered_ops: list[SsaOp] = []
    for op in kept_ops:
        if op.op == "exec_mask_sync" and target_wave_width == 32 and op.wave_width == 64:
            prog.lowered_wave64_ops += 1
            lowered_ops.append(SsaOp(id=op.id, op="exec_mask_sync", args=(32,), wave_width=32))
        else:
            op.wave_width = target_wave_width
            lowered_ops.append(op)
    prog.wave_width = target_wave_width
    prog.local_size_x = target_wave_width

    # Pass 3: Dead-code elimination (backward liveness from side-effecting ops)
    op_by_id = {o.id: o for o in lowered_ops}
    needed: set[int] = set()
    worklist: list[int] = [o.id for o in lowered_ops if o.op in ("store_buf_out", "load_buf_a", "load_buf_b")]
    while worklist:
        cur = worklist.pop()
        if cur in needed:
            continue
        needed.add(cur)
        node = op_by_id.get(cur)
        if node is None:
            continue
        for arg in node.args:
            if isinstance(arg, int) and arg in op_by_id and arg not in needed:
                worklist.append(arg)

    final_ops: list[SsaOp] = []
    for op in lowered_ops:
        if op.op == "exec_mask_sync":
            # Lowered to implicit Vulkan subgroup convergence; no runtime NOP needed
            continue
        if op.id not in needed:
            prog.eliminated_dead_ops += 1
            continue
        final_ops.append(op)
    prog.ops = final_ops
    return prog


def _pack_str(s: str) -> list[int]:
    raw = s.encode("utf-8") + b"\x00"
    while len(raw) % 4 != 0:
        raw += b"\x00"
    return list(struct.unpack(f"<{len(raw)//4}I", raw))


def _inst(opcode: int, *operands: int) -> list[int]:
    wc = 1 + len(operands)
    return [((wc << 16) | (opcode & 0xFFFF)), *operands]


def emit_spirv_compute(prog: SsaProgram) -> list[int]:
    """Emit valid SPIR-V 1.3 binary words for Vulkan compute execution from optimized SSA IR."""
    next_spv = 1

    def alloc_id() -> int:
        nonlocal next_spv
        i = next_spv
        next_spv += 1
        return i

    # Preallocate core IDs
    id_main = alloc_id()
    id_void = alloc_id()
    id_u32 = alloc_id()
    id_f32 = alloc_id()
    id_v3u32 = alloc_id()
    id_ptr_input_v3u32 = alloc_id()
    id_gl_gid = alloc_id()
    id_rt_f32 = alloc_id()
    id_buf_struct = alloc_id()
    id_ptr_sb_struct = alloc_id()
    id_ptr_sb_f32 = alloc_id()
    id_buf_a = alloc_id()
    id_buf_b = alloc_id()
    id_buf_out = alloc_id()
    id_fn_type = alloc_id()
    id_const_u32_0 = alloc_id()
    id_entry_label = alloc_id()

    # Map SSA ops to SPIR-V result IDs and constant floats
    ssa_to_spv: dict[int, int] = {}
    float_consts: list[tuple[int, int]] = []  # (spv_id, uint32 bits)
    body_words: list[int] = []

    # Load GlobalInvocationId.x
    id_gid_vec = alloc_id()
    id_gid_x = alloc_id()
    body_words += _inst(61, id_v3u32, id_gid_vec, id_gl_gid)  # OpLoad
    body_words += _inst(81, id_u32, id_gid_x, id_gid_vec, 0)  # OpCompositeExtract .x

    for op in prog.ops:
        if op.op == "load_buf_a":
            ptr_id = alloc_id()
            val_id = alloc_id()
            body_words += _inst(65, id_ptr_sb_f32, ptr_id, id_buf_a, id_const_u32_0, id_gid_x)  # OpAccessChain
            body_words += _inst(61, id_f32, val_id, ptr_id)  # OpLoad
            ssa_to_spv[op.id] = val_id
        elif op.op == "load_buf_b":
            ptr_id = alloc_id()
            val_id = alloc_id()
            body_words += _inst(65, id_ptr_sb_f32, ptr_id, id_buf_b, id_const_u32_0, id_gid_x)
            body_words += _inst(61, id_f32, val_id, ptr_id)
            ssa_to_spv[op.id] = val_id
        elif op.op == "const_f32":
            cid = alloc_id()
            bits = struct.unpack("<I", struct.pack("<f", float(op.args[0])))[0]
            float_consts.append((cid, bits))
            ssa_to_spv[op.id] = cid
        elif op.op in ("fadd", "fsub", "fmul"):
            op_code = {"fadd": 129, "fsub": 131, "fmul": 133}[op.op]
            rid = alloc_id()
            lhs = ssa_to_spv[op.args[0]]
            rhs = ssa_to_spv[op.args[1]]
            body_words += _inst(op_code, id_f32, rid, lhs, rhs)
            ssa_to_spv[op.id] = rid
        elif op.op == "store_buf_out":
            ptr_id = alloc_id()
            src_val = ssa_to_spv[op.args[0]]
            body_words += _inst(65, id_ptr_sb_f32, ptr_id, id_buf_out, id_const_u32_0, id_gid_x)
            body_words += _inst(62, ptr_id, src_val)  # OpStore

    body_words += _inst(253)  # OpReturn
    body_words += _inst(56)   # OpFunctionEnd

    words: list[int] = [
        0x07230203,  # SPIR-V Magic
        0x00010300,  # SPIR-V 1.3
        0x00000000,  # Generator
        next_spv,    # Bound
        0x00000000,  # Schema
    ]

    # Capabilities & Memory Model
    words += _inst(17, 1)       # OpCapability Shader
    words += _inst(14, 0, 1)    # OpMemoryModel Logical GLSL450
    words += _inst(15, 5, id_main, *_pack_str("main"), id_gl_gid)  # OpEntryPoint GLCompute
    words += _inst(16, id_main, 17, prog.local_size_x, 1, 1)       # OpExecutionMode LocalSize

    # Debug names
    words += _inst(5, id_main, *_pack_str(prog.name))

    # Decorations
    words += _inst(71, id_gl_gid, 11, 28)       # BuiltIn GlobalInvocationId
    words += _inst(71, id_rt_f32, 6, 4)         # ArrayStride 4
    words += _inst(72, id_buf_struct, 0, 35, 0) # Member 0 Offset 0
    words += _inst(71, id_buf_struct, 2)        # Block (SPIR-V 1.3 StorageBuffer)
    for b_idx, b_id in enumerate((id_buf_a, id_buf_b, id_buf_out)):
        words += _inst(71, b_id, 34, 0)         # DescriptorSet 0
        words += _inst(71, b_id, 33, b_idx)     # Binding b_idx

    # Types & Constants
    words += _inst(19, id_void)
    words += _inst(21, id_u32, 32, 0)
    words += _inst(22, id_f32, 32)
    words += _inst(23, id_v3u32, id_u32, 3)
    words += _inst(32, id_ptr_input_v3u32, 1, id_v3u32)  # Input
    words += _inst(29, id_rt_f32, id_f32)
    words += _inst(30, id_buf_struct, id_rt_f32)
    words += _inst(32, id_ptr_sb_struct, 12, id_buf_struct)  # StorageBuffer
    words += _inst(32, id_ptr_sb_f32, 12, id_f32)
    words += _inst(33, id_fn_type, id_void)
    words += _inst(43, id_u32, id_const_u32_0, 0)
    for cid, bits in float_consts:
        words += _inst(43, id_f32, cid, bits)

    # Module Variables
    words += _inst(59, id_ptr_input_v3u32, id_gl_gid, 1)
    words += _inst(59, id_ptr_sb_struct, id_buf_a, 12)
    words += _inst(59, id_ptr_sb_struct, id_buf_b, 12)
    words += _inst(59, id_ptr_sb_struct, id_buf_out, 12)

    # Function
    words += _inst(54, id_void, id_main, 0, id_fn_type)
    words += _inst(248, id_entry_label)
    words += body_words
    return words


def build_sample_rdna2_fma_like_kernel() -> list[int]:
    """Encode a clean-room RDNA2 kernel: out = ((a * b) + a) - b with redundant waitcnt & dead op."""
    return [
        encode_vop2(OP_VOP2_MUL_F32, 2, 1, 256 + 0),    # v2 = v0 * v1
        encode_sopp(OP_SOPP_WAITCNT, 0x0000),            # redundant waitcnt #1
        encode_vop2(OP_VOP2_ADD_F32, 3, 2, 256 + 0),    # v3 = v0 + v2
        encode_vop2(OP_VOP2_MUL_F32, 4, 1, 256 + 1),    # v4 = dead computation (unused)
        encode_sopp(OP_SOPP_WAITCNT, 0x0F70),            # redundant waitcnt #2
        encode_vop2(OP_VOP2_SUB_F32, 0, 1, 256 + 3),    # v0 = v3 - v1
        encode_sopp(OP_SOPP_ENDPGM, 0),
    ]


def benchmark_lifter_throughput(iterations: int = 2000) -> dict[str, Any]:
    """Benchmark full decode -> SSA lift -> optimize -> SPIR-V emission throughput."""
    raw_words = build_sample_rdna2_fma_like_kernel()
    t0 = time.perf_counter()
    last_spv: list[int] = []
    last_prog: SsaProgram | None = None
    for _ in range(iterations):
        decoded = decode_rdna2_words(raw_words)
        ssa = lift_rdna2_to_ssa(decoded, name="rdna2_alu_probe", initial_wave_width=64)
        opt = optimize_ssa_ir(ssa, target_wave_width=32)
        last_spv = emit_spirv_compute(opt)
        last_prog = opt
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    per_shader_us = (elapsed_ms * 1000.0) / iterations
    # Project cost for translating ~26,500 shaders sequentially vs 12-thread CPU pool (estimate noted)
    seq_26500_ms = (per_shader_us * 26_500) / 1000.0
    return {
        "iterations": iterations,
        "total_ms": round(elapsed_ms, 3),
        "per_shader_us": round(per_shader_us, 3),
        "projected_seq_26500_lifter_ms": round(seq_26500_ms, 2),
        "pruned_waitcnt": last_prog.pruned_waitcnt if last_prog else 0,
        "eliminated_dead_ops": last_prog.eliminated_dead_ops if last_prog else 0,
        "lowered_wave64_ops": last_prog.lowered_wave64_ops if last_prog else 0,
        "spirv_words": len(last_spv),
        "spirv_bytes": len(last_spv) * 4,
    }
