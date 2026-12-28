#include <math.h>
#include <stdint.h>

/* The existing Hermite knots and coefficients are supplied by BHCurve. */
void evaluate(int64_t n, int64_t count, const int64_t *ids, const double *b2,
              const double *knots, const double *coef, const double *par,
              double *nu, double *dn) {
    const double small=par[0], nu0=par[1], mu=par[2], k=par[3];
    const double gap=par[4], hn=par[5], s=par[6];
    for (int64_t j=0;j<n;j++) {
        int64_t i=ids[j];
        double b=sqrt(b2[i]), h, slope;
        if (b<small) {
            nu[i]=nu0;
            dn[i]=0.;
            continue;
        }
        if (b<=knots[count]) {
            int64_t lo=0,hi=count;
            while (hi-lo>1) {
                int64_t m=(lo+hi)/2;
                if (b<knots[m]) hi=m;
                else lo=m;
            }
            const double *c=coef+4*lo;
            double x=b-knots[lo], x2=x*x;
            h=c[3]+c[2]*x+c[1]*x2+c[0]*(x2*x);
            slope=c[2]+(2.*c[1])*x+(3.*c[0])*x2;
        } else {
            double db=b-knots[count],q=mu-(db-gap)*k;
            double x=2.*db/(q+sqrt(q*q+4.*mu*k*db)), u=1.+k*x;
            h=hn+x;
            slope=1./(mu+s/(u*u));
        }
        nu[i]=h/b;
        dn[i]=(slope*b-h)/(2.*(b*b*b));
    }
}

void norm2(int64_t n,const int64_t *tri,const double *g,const double *a,
           double *b2,double *grad) {
    for (int64_t e=0;e<n;e++,tri+=3,g+=6,grad+=3) {
        double x=0.,y=0.;
        for (int i=0;i<3;i++) {
            x+=g[2*i]*a[tri[i]];
            y+=g[2*i+1]*a[tri[i]];
        }
        b2[e]=x*x+y*y;
        for (int i=0;i<3;i++) grad[i]=g[2*i]*x+g[2*i+1]*y;
    }
}

void scatter(int64_t n,const int64_t *tri,const double *grad,
             const double *area,const double *nu,double *r) {
    for (int64_t e=0;e<n;e++,tri+=3,grad+=3)
        for (int i=0;i<3;i++) r[tri[i]]+=(nu[e]*area[e])*grad[i];
}
