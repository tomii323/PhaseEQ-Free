/* Experimental numerical kernels, not a complete coefficient selector.
 * Coefficients: b0,b1,b2,a1,a2 with denominator 1+a1*z^-1+a2*z^-2.
 * Requires IEEE binary64 calculations, binary32 output and FE_TONEAREST.
 * No allocation, application state, NumPy, SciPy or device dependencies.
 */
#ifndef PHASEEQ_BQ_NUMERIC_H
#define PHASEEQ_BQ_NUMERIC_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

enum bq_status {
    BQ_OK=0, BQ_REJECTED=1, BQ_INVALID=-1, BQ_NONFINITE=-2,
    BQ_RANGE=-3, BQ_CAPACITY=-4, BQ_ENVIRONMENT=-5
};
enum bq_preference { BQ_CANDIDATE=0, BQ_BASELINE_TIE=1, BQ_BASELINE_ERROR=2,
                     BQ_BASELINE_NONFINITE=3 };
typedef struct { double sine, half; unsigned char near_pi; } bq_audible_point;
typedef struct {
    double raw[8], baseline[8], candidate[8];
    double baseline_error, candidate_error;
    size_t visited;
    int status;
} bq_audible_state;
typedef struct {
    double metrics[3];
    size_t visited;
    int stopped;
} bq_score_state;

int bq_environment_ok(void);
int bq_round_float32(double value, double *rounded);
int bq_neighbor_float32(double value, int offset, double *neighbor);
int bq_quantize_5_23(double value, int32_t *code);
int bq_stable_5_23(const int32_t code[5]);

/* points is count consecutive rows [sin, sin(w/2)^2, Hre, Him, |H|^2, scale].
 * trace is optional; its capacity must be at least count when supplied.
 * visited reports the evaluated prefix, including the rejecting point.
 */
int bq_score_float32(const double values[5], const double *points, size_t count,
                    double limit, double gain_limit, double phase_limit,
                    double log10_value, double result[3],
                    double *trace, size_t *visited);
void bq_score_begin(bq_score_state *state);
int bq_score_update(bq_score_state *state, const double values[5],
                    const double *points, size_t count, double limit,
                    double gain_limit, double phase_limit, double log10_value);

/* Scalar Underground-compatible audible basis. A common grid has 40001
 * entries; the caller may cache all entries or feed bounded blocks.
 * The local/detail grid is supplied by the host through point_at().
 */
int bq_audible_point_at(double frequency, double sample_rate, bq_audible_point *point);
int bq_audible_common_block(double sample_rate, size_t first, size_t count,
                            bq_audible_point *points);
int bq_audible_begin(bq_audible_state *state, const double raw[5],
                     const double baseline[5], const double candidate[5]);
int bq_audible_update(bq_audible_state *state,
                      const bq_audible_point *points, size_t count);
int bq_audible_preference(const bq_audible_state *state);

#ifdef __cplusplus
}
#endif
#endif
