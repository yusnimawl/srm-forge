/* Feed prescribed ADC samples to the PI and the unchanged production bridge.
 * No magnetic state or current is advanced. Times are integer grid indices. */
#include <stdint.h>
#include <math.h>
#include "srm_sim.h"

__attribute__((visibility("default"))) void replay(int n, int step, int t0, const double *amps, const double *settings,
            const double *initial, uint8_t *out, double *commands) {
    int pwm=settings[0], adc=settings[1], ctrl=settings[2];
    int period=1000000000/ctrl, adc_period=1000000000/adc;
    int delay=settings[3], counts=settings[4], event=settings[5];
    int single=settings[6], propagation=settings[7], freeze=settings[8];
    int adc_phase=settings[9], ctrl_phase=settings[10];
    double kp=settings[11], ki=settings[12], quantum=settings[13];
    double on=settings[14], off=settings[15], advance=settings[16];
    double rpm=settings[17], limit=settings[18], z[4], duty[4], sample[4];
    int clamped[4]={0};
    srm_sim_config_t cfg={0};
    cfg.n_phases=4;
    cfg.dt=step*1e-9;
    cfg.controller_clock=1;
    cfg.bus_voltage=295.;
    cfg.pwm_hz=pwm;
    cfg.turn_on_delay=propagation ? 600e-9 : 0.;
    cfg.turn_off_delay=propagation ? 200e-9 : 0.;
    srm_conv_t c;
    srm_conv_init(&c,&cfg);
    for (int j=0;j<4;j++) {
        z[j]=initial[j]; duty[j]=initial[4+j]; sample[j]=amps[j];
        c.ph[j].u_eff=initial[8+j]==3;
        c.ph[j].l_eff=initial[8+j]!=0;
    }
    for (int k=0;k<n;k++) {
        int ns=t0+k*step;
        double t=ns*1e-9;
        if ((ns-adc_phase)%adc_period==0)
            for (int j=0;j<4;j++) sample[j]=amps[4*k+j];
        int update=(ns-ctrl_phase)%period==0;
        double turns=t*rpm/60.;
        if (counts>0) turns=floor(turns*counts)/counts;
        for (int j=0;j<4;j++) {
            double u=6.*turns-j/4.+advance/60.;
            double angle=(u-floor(u))*60.;
            int enabled=angle>=on && angle<off;
            if (update) {
                double measured=quantum*floor(sample[j]/quantum+0.5);
                double e=limit-measured, p=kp*e, v=p+z[j];
                int hold=freeze && ((v>=295. && e>0.) || (v<=0. && e<0.));
                z[j]=enabled ? fmin(295.,fmax(0.,z[j]+(hold ? 0. : ki*e/ctrl))) : 0.;
                commands[4*k+j]=enabled ? (single ? 1. : fmin(1.,fmax(0.,(p+z[j])/295.))) : -1.;
            }
            int idx=k-delay/step;
            if (idx>=0 && (ns-delay-ctrl_phase)%period==0) duty[j]=commands[4*idx+j];
            double d=event ? (enabled ? 1. : -1.) : duty[j];
            if (settings[20] && event) {
                /* Ideal asynchronous current comparator with 1 A hysteresis. */
                if (!enabled || amps[4*k+j]<=limit-1.) clamped[j]=0;
                else if (amps[4*k+j]>=limit-1e-10) clamped[j]=1;
                if (clamped[j]) d=0.;
            }
            if (d<0.) srm_conv_set_direct(&c,j,0,0);
            else srm_conv_set_pwm(&c,j,d,1);
        }
        srm_conv_step(&c,t);
        for (int j=0;j<4;j++) out[4*k+j]=2*c.ph[j].u_eff+c.ph[j].l_eff;
    }
}
