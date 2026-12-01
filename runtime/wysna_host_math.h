/* Portable C99 <math.h> host wrappers for std/math (zero host capabilities). */
#ifndef WYSNA_HOST_MATH_H
#define WYSNA_HOST_MATH_H

WYSNA_RT_FN double wysna_host_math_sqrt(double x) { return sqrt(x); }
WYSNA_RT_FN double wysna_host_math_sin(double x) { return sin(x); }
WYSNA_RT_FN double wysna_host_math_cos(double x) { return cos(x); }
WYSNA_RT_FN double wysna_host_math_tan(double x) { return tan(x); }
WYSNA_RT_FN double wysna_host_math_asin(double x) { return asin(x); }
WYSNA_RT_FN double wysna_host_math_acos(double x) { return acos(x); }
WYSNA_RT_FN double wysna_host_math_atan(double x) { return atan(x); }
WYSNA_RT_FN double wysna_host_math_floor(double x) { return floor(x); }
WYSNA_RT_FN double wysna_host_math_ceil(double x) { return ceil(x); }
WYSNA_RT_FN double wysna_host_math_round(double x) { return round(x); }
WYSNA_RT_FN double wysna_host_math_trunc(double x) { return trunc(x); }
WYSNA_RT_FN double wysna_host_math_fabs(double x) { return fabs(x); }
WYSNA_RT_FN double wysna_host_math_log(double x) { return log(x); }
WYSNA_RT_FN double wysna_host_math_log2(double x) { return log2(x); }
WYSNA_RT_FN double wysna_host_math_log10(double x) { return log10(x); }
WYSNA_RT_FN double wysna_host_math_exp(double x) { return exp(x); }

WYSNA_RT_FN double wysna_host_math_pow(double x, double y) { return pow(x, y); }
WYSNA_RT_FN double wysna_host_math_atan2(double y, double x) { return atan2(y, x); }
WYSNA_RT_FN double wysna_host_math_hypot(double x, double y) { return hypot(x, y); }
WYSNA_RT_FN double wysna_host_math_fmod(double x, double y) { return fmod(x, y); }

WYSNA_RT_FN int64_t wysna_host_math_is_nan(double x) { return isnan(x) ? 1 : 0; }
WYSNA_RT_FN int64_t wysna_host_math_is_inf(double x) { return isinf(x) ? 1 : 0; }
WYSNA_RT_FN int64_t wysna_host_math_is_finite(double x) { return isfinite(x) ? 1 : 0; }

#endif /* WYSNA_HOST_MATH_H */
