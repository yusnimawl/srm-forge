#include <stdint.h>
/* Independent count-domain supervisor for the unmodified production bridge. */
void schedule(int n, int dt, const int32_t *angles, const double *amps, double *out)
{
    int hold[4] = {0};
    for (int k=0; k<n; ++k) {
        /* 14,851.2 rpm corresponds to 1,013,841.92 counts per second. */
        int ticks = ((int64_t)k*dt*4096*148512)/(600000000000LL);
        for (int j=0; j<4; ++j) {
            const int32_t *a = angles + (k*dt>=25625000 ? 24 : 0) + 6*j;
            int u = (3*ticks+2048-512*j)%2048;
            int freewheel = (u>=a[2] && u<a[3]) || (u>=a[4] && u<a[5]);
            int idx = k*4+j;
            if (u<a[0] || u>=a[1]) {
                out[idx]=-1;
                hold[j]=0;
            } else {
                hold[j] = amps[idx]>=150.-1e-10 || (hold[j] && amps[idx]>149.);
                out[idx]=freewheel || hold[j] ? 0 : 1;
            }
        }
    }
}
