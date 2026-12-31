/* Shadow requests only. No physical gate or trip output. Forward rotation, 1024 counts. */
#ifndef SRM_OBSERVER_H
#define SRM_OBSERVER_H
#include <stdint.h>
#define OBS_CPR 1024u
#define OBS_EDGES 48u
typedef struct {
    uint16_t count[OBS_EDGES];
    uint8_t mask[OBS_EDGES];
    unsigned cursor, active, clamped, fault;
} observer_t;

unsigned obs_enabled(unsigned count);
int obs_init(observer_t *o, unsigned rpm_tenths);
int obs_due(observer_t *o, unsigned count, int reverse);
unsigned obs_current(observer_t *o, const int32_t ma[4], int valid);
#endif
