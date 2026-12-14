#include "bq_numeric.h"
#include <float.h>
#include <fenv.h>
#include <math.h>
#include <string.h>

static int score_impl(const double *v, const double *points, size_t count,
                 double limit, double gain_limit, double phase_limit,
                 double log10_value, double *result, double *trace, size_t *visited) {
    double ce=0.0, ge=0.0, pe=0.0;
    double ns=v[0]+v[1]+v[2], nc=2*(v[0]+v[2]), nd=v[0]-v[2];
    double ds=1+v[3]+v[4], dc=2*(1+v[4]), dd=1-v[4];
    *visited=0;
    for (size_t i=0;i<count;i++) {
        const double *p=points+6*i;
        double nr=ns-nc*p[1], ni=nd*p[0];
        double dr=ds-dc*p[1], di=dd*p[0];
        double d=dr*dr+di*di;
        if (d==0.0) return -1;
        double hr=(nr*dr+ni*di)/d, hi=(ni*dr-nr*di)/d;
        double r2=p[4];
        double de=sqrt(pow(hr-p[2],2.0)+pow(hi-p[3],2.0))/p[5];
        if (!isfinite(de)) return -1;
        if (trace) trace[i]=de;
        *visited=i+1;
        if (de>ce) ce=de;
        if (ce>limit) { result[0]=ce; result[1]=1e300; result[2]=1e300; return 0; }
        if (r2>1e-20) {
            double rr=(hr*p[2]+hi*p[3])/r2;
            double ri=(hi*p[2]-hr*p[3])/r2;
            double mag2=rr*rr+ri*ri;
            if (mag2<=0.0) { result[0]=result[1]=result[2]=1e300; return 0; }
            double gain=fabs(10*log(mag2)/log10_value);
            double phase=fabs(atan2(ri,rr));
            if (!isfinite(gain) || !isfinite(phase)) return -1;
            if (gain>ge) ge=gain;
            if (phase>pe) pe=phase;
            if (ge>gain_limit || pe>phase_limit) {
                result[0]=result[1]=result[2]=1e300; return 0;
            }
        }
    }
    result[0]=ce; result[1]=ge; result[2]=pe;
    return 0;
}

int bq_environment_ok(void) {
    return sizeof(double)==8 && sizeof(float)==4 && FLT_RADIX==2 &&
        DBL_MANT_DIG==53 && FLT_MANT_DIG==24 && FLT_EVAL_METHOD==0 && fegetround()==FE_TONEAREST;
}

int bq_round_float32(double value, double *rounded) {
    if (!rounded || !isfinite(value)) return BQ_INVALID;
    if (!bq_environment_ok()) return BQ_ENVIRONMENT;
    /* C99 leaves an out-of-range real-to-real cast undefined. Handle the
     * final rounding interval explicitly before converting to float. */
    double magnitude=fabs(value), maximum=(double)FLT_MAX;
    if (magnitude>maximum) {
        double overflow=maximum+ldexp(1.0,FLT_MAX_EXP-FLT_MANT_DIG-1);
        if (magnitude>=overflow) return BQ_RANGE;
        *rounded=copysign(maximum,value);
        return BQ_OK;
    }
    float result=(float)value;
    if (!isfinite(result)) return BQ_RANGE;
    *rounded=(double)result;
    return BQ_OK;
}

int bq_neighbor_float32(double value, int offset, double *neighbor) {
    double rounded;
    int status=bq_round_float32(value,&rounded);
    if (status!=BQ_OK || !neighbor) return status==BQ_OK ? BQ_INVALID : status;
    if (value!=rounded) return BQ_INVALID;
    if (value==0) { *neighbor=value; return BQ_OK; }
    float f=(float)value;
    uint32_t bits;
    memcpy(&bits,&f,sizeof(bits));
    int64_t shifted=(int64_t)bits+(value<0 ? -(int64_t)offset : (int64_t)offset);
    if (shifted<0 || shifted>UINT32_MAX) return BQ_RANGE;
    bits=(uint32_t)shifted;
    memcpy(&f,&bits,sizeof(f));
    if (!isfinite(f)) return BQ_RANGE;
    *neighbor=(double)f;
    return BQ_OK;
}

int bq_quantize_5_23(double value, int32_t *code) {
    if (!code || !isfinite(value)) return BQ_INVALID;
    double x=value*8388608.0;
    if (!isfinite(x) || x < -134217730.0 || x > 134217730.0) return BQ_RANGE;
    double low=floor(x), fraction=x-low;
    int64_t n=(int64_t)low;
    if (fraction>0.5 || (fraction==0.5 && (n%2)!=0)) ++n;
    if (n<-(INT64_C(1)<<27) || n>((INT64_C(1)<<27)-1)) return BQ_RANGE;
    *code=(int32_t)n;
    return BQ_OK;
}

int bq_stable_5_23(const int32_t code[5]) {
    if (!code) return 0;
    int64_t a1=code[3], a2=code[4], scale=INT64_C(1)<<23;
    return scale+a1+a2>0 && scale-a1+a2>0 && scale-a2>0;
}

int bq_score_float32(const double values[5], const double *points, size_t count,
                    double limit, double gain_limit, double phase_limit,
                    double log10_value, double result[3],
                    double *trace, size_t *visited) {
    if (!values || !result || !visited || (!points && count) || count>SIZE_MAX/6 ||
        !(limit>=0) || !(gain_limit>=0) || !(phase_limit>=0) ||
        !isfinite(log10_value) || log10_value<=0) return BQ_INVALID;
    if (!bq_environment_ok()) return BQ_ENVIRONMENT;
    for (size_t i=0;i<5;i++) if (!isfinite(values[i])) return BQ_INVALID;
    if (score_impl(values,points,count,limit,gain_limit,phase_limit,
                   log10_value,result,trace,visited)) return BQ_NONFINITE;
    return result[1]==1e300 && result[2]==1e300 ? BQ_REJECTED : BQ_OK;
}

void bq_score_begin(bq_score_state *state) {
    if (state) { memset(state,0,sizeof(*state)); }
}

int bq_score_update(bq_score_state *state, const double values[5],
                    const double *points, size_t count, double limit,
                    double gain_limit, double phase_limit, double log10_value) {
    if (!state) return BQ_INVALID;
    if (state->stopped) return BQ_REJECTED;
    if (count>SIZE_MAX-state->visited) return BQ_INVALID;
    double result[3];size_t visited=0;
    int status=bq_score_float32(values,points,count,limit,gain_limit,phase_limit,
                               log10_value,result,NULL,&visited);
    if (status<0) return status;
    state->visited+=visited;
    for (size_t i=0;i<3;i++) if (result[i]>state->metrics[i]) state->metrics[i]=result[i];
    state->stopped=status==BQ_REJECTED;
    return status;
}

/* Compatibility entry for the isolated Python/ctypes benchmark only. */
int phaseeq_score(const double *v, const double *points, size_t count,
                 double limit, double gain_limit, double phase_limit,
                 double log10_value, double *result, double *trace, size_t *visited) {
    int status=bq_score_float32(v,points,count,limit,gain_limit,phase_limit,
                               log10_value,result,trace,visited);
    return status<0 ? -1 : 0;
}

/* Scalar expansion and endpoint formulas follow Underground's portable
 * audible evaluator; this backend is separate from PhaseEQ's NumPy evaluator.
 */
static double sum3(double a, double b, double c) {
    double s=a+b, z=s-a;
    double e=(a-(s-z))+(b-z);
    double t=s+c;
    z=t-s;
    e=e+(s-(t-z))+(c-z);
    return t+e;
}

static void terms(const double *v, double *t) {
    t[0]=sum3(v[0],v[1],v[2]);t[1]=2*(v[0]+v[2]);t[2]=v[0]-v[2];
    t[3]=sum3(1.0,v[3],v[4]);t[4]=2*(1+v[4]);t[5]=1-v[4];
    t[6]=-sum3(v[0],-v[1],v[2]);t[7]=-sum3(1.0,-v[3],v[4]);
}

int bq_audible_point_at(double f, double fs, bq_audible_point *point) {
    if (!point || !isfinite(f) || !isfinite(fs) || fs<=40 || f<0 || f>fs)
        return BQ_INVALID;
    double pi=3.14159265358979323846264338327950288;
    point->near_pi=(unsigned char)(f>=fs/4 && f<=3*fs/4);
    double w=2*pi*f/fs;
    if (point->near_pi) w=2*pi*(f-fs/2)/fs;
    point->sine=sin(w);
    if (point->near_pi) point->sine=-point->sine;
    point->half=pow(sin(w/2),2.0);
    return BQ_OK;
}

int bq_audible_common_block(double fs, size_t first, size_t count,
                            bq_audible_point *points) {
    if ((!points && count) || !isfinite(fs) || fs<=40 || first>40001 || count>40001-first)
        return BQ_INVALID;
    double high=fs/2<20000.0 ? fs/2 : 20000.0;
    double logarithm=log(high/20);
    for (size_t i=0;i<count;i++) {
        double f=20*exp(logarithm*(double)(first+i)/40000);
        int status=bq_audible_point_at(f,fs,&points[i]);
        if (status) return status;
    }
    return BQ_OK;
}

int bq_audible_begin(bq_audible_state *state, const double raw[5],
                     const double baseline[5], const double candidate[5]) {
    if (!state || !raw || !baseline || !candidate) return BQ_INVALID;
    if (!bq_environment_ok()) return BQ_ENVIRONMENT;
    for (size_t i=0;i<5;i++)
        if (!isfinite(raw[i]) || !isfinite(baseline[i]) || !isfinite(candidate[i])) return BQ_INVALID;
    memset(state,0,sizeof(*state));
    terms(raw,state->raw);terms(baseline,state->baseline);terms(candidate,state->candidate);
    return BQ_OK;
}

static int audible_response(const double *t, const bq_audible_point *p,
                             double *re, double *im) {
    double nr=t[0]-t[1]*p->half, dr=t[3]-t[4]*p->half;
    if (p->near_pi) { nr=t[6]+t[1]*p->half;dr=t[7]+t[4]*p->half; }
    double ni=t[2]*p->sine, di=t[5]*p->sine, d=dr*dr+di*di;
    if (d==0) return BQ_NONFINITE;
    *re=(nr*dr+ni*di)/d;*im=(ni*dr-nr*di)/d;
    return fabs(*re)<1e300 && fabs(*im)<1e300 ? BQ_OK : BQ_NONFINITE;
}

int bq_audible_update(bq_audible_state *state,
                      const bq_audible_point *points, size_t count) {
    if (!state) return BQ_INVALID;
    if ((!points && count) || count>SIZE_MAX-state->visited) return state->status=BQ_INVALID;
    if (state->status<0) return state->status;
    for (size_t i=0;i<count;i++) {
        double rr,ri,br,bi,cr,ci;
        const bq_audible_point *p=points+i;
        if (!isfinite(p->sine) || !isfinite(p->half) || p->near_pi>1) return state->status=BQ_INVALID;
        if (audible_response(state->raw,p,&rr,&ri) ||
            audible_response(state->baseline,p,&br,&bi)) {
            state->status=BQ_NONFINITE;return state->status;
        }
        double scale=sqrt(pow(rr,2.0)+pow(ri,2.0));
        if (scale<1.0) scale=1.0;
        double be=sqrt(pow(br-rr,2.0)+pow(bi-ri,2.0))/scale;
        if (!isfinite(be)) { state->status=BQ_NONFINITE;return state->status; }
        if (be>state->baseline_error) state->baseline_error=be;
        if (audible_response(state->candidate,p,&cr,&ci)) state->candidate_error=1e300;
        else {
            double ce=sqrt(pow(cr-rr,2.0)+pow(ci-ri,2.0))/scale;
            if (!isfinite(ce)) state->candidate_error=1e300;
            else if (ce>state->candidate_error) state->candidate_error=ce;
        }
        ++state->visited;
    }
    return BQ_OK;
}

int bq_audible_preference(const bq_audible_state *state) {
    if (!state) return BQ_INVALID;
    if (state->status<0) return state->status;
    if (!state->visited) return BQ_INVALID;
    if (state->candidate_error==1e300) return BQ_BASELINE_NONFINITE;
    if (state->candidate_error==state->baseline_error) return BQ_BASELINE_TIE;
    return state->candidate_error>state->baseline_error ? BQ_BASELINE_ERROR : BQ_CANDIDATE;
}
