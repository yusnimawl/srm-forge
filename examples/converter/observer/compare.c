#include "compare.h"

unsigned obs_enabled(unsigned count)
{
    /* ceil((angle - half_count - propagation) * 1024 / 60), r54 at 18961.8 rpm. */
    unsigned mask = 0;
    for (unsigned k = 0; k < 4; k++) {
        unsigned phase = (6u * count - 256u * k) & 1023u;
        if (phase >= 295u && phase < 819u) mask |= 1u << k;
    }
    return mask;
}

int obs_init(observer_t *o, unsigned rpm_tenths)
{
    *o = (observer_t){.fault=1};
    if (rpm_tenths != 189618u || (uint64_t)rpm_tenths * OBS_CPR > 400000ull * 600u) return 0;
    unsigned n = 0;
    for (unsigned c = 0; c < OBS_CPR; c++) {
        unsigned mask = obs_enabled(c);
        if (mask == obs_enabled(c - 1u)) continue;
        if (n >= OBS_EDGES) return 0;
        o->count[n] = c;
        o->mask[n++] = mask;
    }
    if (n != OBS_EDGES || o->count[0] == 0) return 0;
    /* Require an index before the first compare. */
    o->fault = 0;
    return 1;
}

int obs_due(observer_t *o, unsigned count, int reverse)
{
    if (o->fault || reverse || o->cursor >= OBS_EDGES || count != o->count[o->cursor]) {
        o->active = 0;
        o->fault = 1;
        return 0;
    }
    o->active = o->mask[o->cursor];
    o->clamped &= o->active;
    o->cursor = (o->cursor + 1u) % OBS_EDGES;
    return 1;
}

unsigned obs_current(observer_t *o, const int32_t ma[4], int valid)
{
    if (!valid || !ma) o->fault = 1;
    if (o->fault) return 0;
    unsigned request = 0;
    for (unsigned k = 0; k < 4; k++) {
        const unsigned bit = 1u << k;
        if (ma[k] < 0 || ma[k] >= 170000) {
            o->fault = 1;
            return 0;
        }
        if (!(o->active & bit)) continue;
        if (ma[k] >= 125290) o->clamped |= bit;
        if (ma[k] <= 124290) o->clamped &= ~bit;
        request |= ((o->clamped & bit) ? 1u : 3u) << (2*k);
    }
    return request;
}
