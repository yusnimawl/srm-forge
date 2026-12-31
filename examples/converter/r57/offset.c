#include <stdint.h>
#include "srm_sim.h"

/* Only shift the carrier. Encoder, comparator, initial state and supervisor
 * stay on absolute time. Exercise the production bridge for every interval. */
__attribute__((visibility("default"))) void shift(int n, int step, int offset, const double *d,
                                                  uint8_t *gates, double *voltage)
{
    srm_sim_config_t cfg = {0};
    cfg.n_phases = 4;
    cfg.dt = step * 1e-9;
    cfg.bus_voltage = 295;
    cfg.pwm_hz = 20000;
    cfg.controller_clock = 1;
    cfg.turn_on_delay = 600e-9;
    cfg.turn_off_delay = 200e-9;
    cfg.v_diode = cfg.v_switch = 1;
    srm_conv_t bridge;
    srm_conv_init(&bridge, &cfg);
    for (int k = 0; k < n; k++) {
        for (int j = 0; j < 4; j++) {
            double duty = d[4*k + j];
            if (duty < 0.) srm_conv_set_direct(&bridge, j, 0, 0);
            else srm_conv_set_pwm(&bridge, j, duty, 1);
        }
        srm_conv_step(&bridge, (k*step + offset)*1e-9);
        for (int j = 0; j < 4; j++) {
            gates[4*k+j] = 2*bridge.ph[j].u_eff + bridge.ph[j].l_eff;
            voltage[4*k+j] = srm_conv_voltage(&bridge, j, 1.);
        }
    }
}
