/* Portable C99 <math.h> host wrappers for std/math (zero host capabilities). */
#ifndef WYSNA_HOST_MATH_H
#define WYSNA_HOST_MATH_H

#define WYSNA_DEFINE_MATH_UNARY(name, c_fn) \
    WYSNA_RT_FN double name(double x) { return c_fn(x); }

#define WYSNA_DEFINE_MATH_BINARY(name, c_fn) \
    WYSNA_RT_FN double name(double x, double y) { return c_fn(x, y); }

WYSNA_DEFINE_MATH_UNARY(wysna_host_math_sqrt, sqrt)
WYSNA_DEFINE_MATH_UNARY(wysna_host_math_sin, sin)
WYSNA_DEFINE_MATH_UNARY(wysna_host_math_cos, cos)
WYSNA_DEFINE_MATH_UNARY(wysna_host_math_tan, tan)
WYSNA_DEFINE_MATH_UNARY(wysna_host_math_asin, asin)
WYSNA_DEFINE_MATH_UNARY(wysna_host_math_acos, acos)
WYSNA_DEFINE_MATH_UNARY(wysna_host_math_atan, atan)
WYSNA_DEFINE_MATH_UNARY(wysna_host_math_floor, floor)
WYSNA_DEFINE_MATH_UNARY(wysna_host_math_ceil, ceil)
WYSNA_DEFINE_MATH_UNARY(wysna_host_math_round, round)
WYSNA_DEFINE_MATH_UNARY(wysna_host_math_trunc, trunc)
WYSNA_DEFINE_MATH_UNARY(wysna_host_math_fabs, fabs)
WYSNA_DEFINE_MATH_UNARY(wysna_host_math_log, log)
WYSNA_DEFINE_MATH_UNARY(wysna_host_math_log2, log2)
WYSNA_DEFINE_MATH_UNARY(wysna_host_math_log10, log10)
WYSNA_DEFINE_MATH_UNARY(wysna_host_math_exp, exp)

WYSNA_DEFINE_MATH_BINARY(wysna_host_math_pow, pow)
WYSNA_DEFINE_MATH_BINARY(wysna_host_math_atan2, atan2)
WYSNA_DEFINE_MATH_BINARY(wysna_host_math_hypot, hypot)
WYSNA_DEFINE_MATH_BINARY(wysna_host_math_fmod, fmod)

WYSNA_RT_FN int64_t wysna_host_math_is_nan(double x) { return isnan(x) ? 1 : 0; }
WYSNA_RT_FN int64_t wysna_host_math_is_inf(double x) { return isinf(x) ? 1 : 0; }
WYSNA_RT_FN int64_t wysna_host_math_is_finite(double x) { return isfinite(x) ? 1 : 0; }

#undef WYSNA_DEFINE_MATH_UNARY
#undef WYSNA_DEFINE_MATH_BINARY

#endif /* WYSNA_HOST_MATH_H */
