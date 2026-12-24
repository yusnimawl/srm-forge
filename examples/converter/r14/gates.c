#include "srm_sim.h"
#include <math.h>
#include <stdint.h>

/* Narrow Python interface to the unmodified production SIL converter. */
static srm_conv_t converter;
static srm_sim_config_t cfg;

__attribute__((visibility("default")))
void init(double dt, int ideal) {
    cfg=(srm_sim_config_t){0};
    cfg.n_phases=4;
    cfg.dt=dt;
    cfg.bus_voltage=295;
    cfg.controller_clock=1;
    cfg.pwm_hz=20000;
    if (!ideal) {
        cfg.v_diode=cfg.v_switch=1;
        cfg.turn_on_delay=600e-9;
        cfg.turn_off_delay=200e-9;
    }
    srm_conv_init(&converter,&cfg);
}

__attribute__((visibility("default")))
int advance(int phase, int direct, double duty, double t) {
    if (direct<0) srm_conv_set_pwm(&converter,phase,duty,1);
    else srm_conv_set_direct(&converter,phase,direct/2,direct%2);
    if (phase==3) srm_conv_step(&converter,t);
    return 0;
}

__attribute__((visibility("default")))
int gates(int phase) {
    srm_phase_gates_t g=converter.ph[phase];
    return 2*g.u_eff+g.l_eff;
}

__attribute__((visibility("default")))
double candidate(int phase) {
    return srm_conv_voltage(&converter,phase,1.);
}
