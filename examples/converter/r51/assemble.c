/* Same six P1 lower entries, element order, and constrained sink as r26. */
#include <stdint.h>

void assemble(int64_t n, const int64_t *tri, const int64_t *pos,
              const double *g, const double *a, const double *area,
              const double *nu, const double *dnu, double *k) {
    for (int64_t e=0; e<n; ++e, tri+=3, pos+=6, g+=6) {
        double x=0., y=0., grad[3];
        for (int i=0; i<3; ++i) {
            x += g[2*i] * a[tri[i]];
            y += g[2*i+1] * a[tri[i]];
        }
        int s=0;
        for (int i=0; i<3; ++i) {
            grad[i]=g[2*i]*x+g[2*i+1]*y;
            for (int j=0; j<=i; ++j) {
                double dot=g[2*i]*g[2*j]+g[2*i+1]*g[2*j+1];
                k[pos[s++]] += (area[e]*nu[e])*dot+
                               (2.*area[e]*dnu[e])*grad[i]*grad[j];
            }
        }
    }
}
