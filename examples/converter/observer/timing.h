#include <stdint.h>
void obs_start(void);
void obs_index(void);
void obs_stop(void);
void obs_sample(uint32_t trigger, uint32_t entry, uint32_t elapsed, uint32_t src);
