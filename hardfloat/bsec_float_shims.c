// Float shims for Bosch's esp32c3 libalgobsec.a on RISC-V targets with an FPU
// (see convert_libalgobsec.py). The library is soft-float: it passes and expects floats as
// their bits in integer registers. The single-float ABI passes uint32_t there too, so each
// shim takes the bits, does the operation in hardware and returns the result's bits.
#include <math.h>
#include <stdint.h>
#include <string.h>

static inline float f_(uint32_t u) {
  float x;
  memcpy(&x, &u, sizeof x);
  return x;
}
static inline uint32_t u_(float x) {
  uint32_t u;
  memcpy(&u, &x, sizeof u);
  return u;
}

#define UNARY(name) \
  uint32_t bsecsf_##name(uint32_t a) { return u_(name(f_(a))); }
#define BINARY(name) \
  uint32_t bsecsf_##name(uint32_t a, uint32_t b) { return u_(name(f_(a), f_(b))); }
UNARY(atanf)
UNARY(expf)
UNARY(fabsf)
UNARY(floorf)
UNARY(log10f)
UNARY(logf)
UNARY(roundf)
UNARY(sinf)
UNARY(sqrtf)
BINARY(fmaxf)
BINARY(fminf)
BINARY(powf)

uint32_t bsecsf___addsf3(uint32_t a, uint32_t b) { return u_(f_(a) + f_(b)); }
uint32_t bsecsf___subsf3(uint32_t a, uint32_t b) { return u_(f_(a) - f_(b)); }
uint32_t bsecsf___mulsf3(uint32_t a, uint32_t b) { return u_(f_(a) * f_(b)); }
uint32_t bsecsf___divsf3(uint32_t a, uint32_t b) { return u_(f_(a) / f_(b)); }

// libgcc comparison results: eq/ne return 0 when equal; lt/le/gt/ge return <0, 0, >0 for
// less, equal, greater. Unordered (NaN) returns 1 for eq/ne, 2 for lt/le (so a < b is false)
// and -2 for gt/ge (so a > b is false).
static int cmp_(uint32_t a, uint32_t b, int unordered) {
  const float x = f_(a), y = f_(b);
  if (isnan(x) || isnan(y))
    return unordered;
  return x < y ? -1 : x > y ? 1 : 0;
}
int bsecsf___eqsf2(uint32_t a, uint32_t b) { return cmp_(a, b, 1) != 0; }
int bsecsf___nesf2(uint32_t a, uint32_t b) { return cmp_(a, b, 1) != 0; }
int bsecsf___ltsf2(uint32_t a, uint32_t b) { return cmp_(a, b, 2); }
int bsecsf___lesf2(uint32_t a, uint32_t b) { return cmp_(a, b, 2); }
int bsecsf___gtsf2(uint32_t a, uint32_t b) { return cmp_(a, b, -2); }
int bsecsf___gesf2(uint32_t a, uint32_t b) { return cmp_(a, b, -2); }

int32_t bsecsf___fixsfsi(uint32_t a) { return (int32_t) f_(a); }
uint32_t bsecsf___fixunssfsi(uint32_t a) { return (uint32_t) f_(a); }
uint32_t bsecsf___floatsisf(int32_t a) { return u_((float) a); }
uint32_t bsecsf___floatunsisf(uint32_t a) { return u_((float) a); }
uint32_t bsecsf___floatdisf(int64_t a) { return u_((float) a); }
uint32_t bsecsf___truncdfsf2(double a) { return u_((float) a); }

// Referenced with -u in CMakeLists.txt: libalgobsec.a comes after this component's archive on
// the link line, so without it ld has already passed the shims when the library needs them.
void bsecsf_shims_anchor(void) {}
