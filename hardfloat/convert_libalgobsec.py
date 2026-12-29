#!/usr/bin/env python3
"""Convert Bosch's soft-float esp32c3 libalgobsec.a for RISC-V targets with an FPU.

Bosch ships no BSEC2 build for the ESP32-S31 or ESP32-P4, and their esp32c3 build uses the
soft-float ABI (floats passed in integer registers), which ld refuses to link with the
single-float (ilp32f) code ESP-IDF builds for chips with an FPU. The BSEC2 API only takes
pointers, so the only places a float crosses a register boundary are the library's calls to
single-precision libm functions and libgcc's float helpers. This script:
  1. renames those calls to bsecsf_*, implemented in bsec_float_shims.c, which take and return
     the float's bits as uint32_t (passed in integer registers under ilp32f too),
  2. removes .riscv.attributes, whose rv32imc ISA tags would otherwise be merged,
  3. marks every object as single-float ABI so ld accepts it.
Doubles are passed in integer registers under both ABIs, so double calls are left alone.
Any other outside call fails the conversion, so a new Bosch release can't silently pass a
float the wrong way.

Usage: convert_libalgobsec.py <nm> <objcopy> <input libalgobsec.a> <output .a>
"""
import os
import shutil
import struct
import subprocess
import sys

# Calls with a single-precision float argument or result: renamed to bsecsf_<name>.
SHIMMED = [
    "atanf", "expf", "fabsf", "floorf", "fmaxf", "fminf", "log10f", "logf", "powf",
    "roundf", "sinf", "sqrtf",
    "__addsf3", "__subsf3", "__mulsf3", "__divsf3",
    "__eqsf2", "__nesf2", "__ltsf2", "__lesf2", "__gtsf2", "__gesf2",
    "__fixsfsi", "__fixunssfsi", "__floatsisf", "__floatunsisf", "__floatdisf", "__truncdfsf2",
]
# Calls whose arguments and results are integers, pointers or doubles: the same under both ABIs.
ABI_NEUTRAL = {
    "memcpy", "memmove", "memset", "ceil", "fabs", "floor", "fmod", "pow", "trunc",
    "__adddf3", "__subdf3", "__muldf3", "__divdf3",
    "__eqdf2", "__nedf2", "__ltdf2", "__ledf2", "__gtdf2", "__gedf2",
    "__fixdfsi", "__fixdfdi", "__fixunsdfsi", "__floatsidf", "__floatunsidf", "__floatdidf",
}
EF_RISCV_FLOAT_ABI = 0x6
EF_RISCV_FLOAT_ABI_SINGLE = 0x2
EM_RISCV = 243
ET_REL = 1


def symbols(nm, archive, *flags):
    out = subprocess.run([nm, *flags, archive], capture_output=True, text=True, check=True).stdout
    return {line.split()[-1] for line in out.splitlines() if len(line.split()) >= 2}


def main(nm, objcopy, src, dst):
    # Global definitions only: a local symbol in one object can't satisfy another object's import.
    external = symbols(nm, src, "-u") - symbols(nm, src, "-g", "--defined-only")
    unknown = external - set(SHIMMED) - ABI_NEUTRAL
    if unknown:
        sys.exit("libalgobsec.a calls functions with no known float ABI: " + ", ".join(sorted(unknown)))

    tmp = dst + ".tmp"
    redefs = dst + ".redefine-syms"
    shutil.copyfile(src, tmp)
    with open(redefs, "w") as f:
        f.writelines(f"{name} bsecsf_{name}\n" for name in SHIMMED)
    subprocess.run([objcopy, f"--redefine-syms={redefs}", "--remove-section=.riscv.attributes", tmp],
                   check=True)
    os.remove(redefs)

    # Set the float ABI in each ELF member's e_flags (offset 36 of the ELF32 header).
    data = bytearray(open(tmp, "rb").read())
    if data[:8] != b"!<arch>\n":
        sys.exit(f"{src} is not an ar archive")
    pos = 8
    patched = 0
    while pos < len(data):
        if data[pos + 58:pos + 60] != b"`\n":
            sys.exit(f"{src}: bad ar member header at offset {pos}")
        size = int(data[pos + 48:pos + 58].decode().strip())
        body = pos + 60
        if size < 0 or body + size > len(data):
            sys.exit(f"{src}: ar member at offset {pos} runs past the end")
        if data[body:body + 4] == b"\x7fELF":
            # ELF32, little-endian, relocatable, RISC-V: the only layout offset 36 is right for.
            e_type, e_machine = struct.unpack_from("<HH", data, body + 16)
            if size < 52 or data[body + 4] != 1 or data[body + 5] != 1 or e_type != ET_REL or e_machine != EM_RISCV:
                sys.exit(f"{src}: member at offset {pos} is not an ELF32 little-endian RISC-V object")
            flags = struct.unpack_from("<I", data, body + 36)[0]
            if flags & EF_RISCV_FLOAT_ABI:
                sys.exit(f"{src} is not soft-float (e_flags {flags:#x})")
            struct.pack_into("<I", data, body + 36, flags | EF_RISCV_FLOAT_ABI_SINGLE)
            patched += 1
        pos = body + size + (size & 1)
    if not patched:
        sys.exit(f"{src} has no RISC-V objects to convert")
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, dst)


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    main(*sys.argv[1:])
