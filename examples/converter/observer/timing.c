/* TIM4 CC3 compare observer. CCR3 has no pin mapping and does not drive the bridge. */
#include "srm_hal_stm32.h"
#include "hil_config.h"
#include "compare.h"

#if !defined(HIL_POSITION_ENCODER) || HIL_ENCODER_CPR != 1024
#error "Requires the isolated 1024-count encoder fixture"
#endif
static observer_t observer;
static volatile unsigned armed, indexed, at_index;
volatile struct {
    uint32_t trigger, entry, elapsed, source, event;
    uint16_t count, expected;
} obs_dma[256], obs_edge[256];
volatile uint32_t obs_samples, obs_events, obs_late, obs_acquisition_max, obs_isr_max;

void obs_stop(void)
{
    TIM4->DIER &= ~TIM_DIER_CC3IE;
    armed = 0;
}
void obs_start(void)
{
    obs_stop();
    indexed = obs_samples = obs_events = obs_late = obs_acquisition_max = obs_isr_max = 0;
    if (!obs_init(&observer, 189618u)) return;
    TIM4->CCMR2 = 0;
    TIM4->CCER &= ~TIM_CCER_CC3E;
    HAL_NVIC_SetPriority(TIM4_IRQn, 2, 0);
    HAL_NVIC_EnableIRQ(TIM4_IRQn);
    armed = 1;
}
void obs_index(void)
{
    if (!armed) return;
    if (indexed && (observer.cursor != 0 || obs_events - at_index != OBS_EDGES)) {
        obs_late++;
        obs_stop();
        return;
    }
    at_index = obs_events;
    indexed = 1;
    observer.active = obs_enabled(0);
    TIM4->CCR3 = observer.count[0];
    TIM4->SR = ~TIM_SR_CC3IF;
    TIM4->DIER |= TIM_DIER_CC3IE;
}
void TIM4_IRQHandler(void)
{
    uint32_t t = DWT->CYCCNT;
    if (!(TIM4->SR & TIM_SR_CC3IF)) return;
    TIM4->SR = ~TIM_SR_CC3IF;
    if (!armed || !indexed) return;
    unsigned n = obs_events & 255u;
    unsigned count = TIM4->CNT;
    obs_edge[n].entry = t;
    obs_edge[n].count = count;
    obs_edge[n].expected = TIM4->CCR3;
    if (!obs_due(&observer, count, TIM4->CR1 & TIM_CR1_DIR)) {
        obs_late++;
        obs_stop();
        return;
    }
    TIM4->CCR3 = observer.count[observer.cursor];
    if (TIM4->CNT != count) {
        obs_late++;
        obs_stop();
        return;
    }
    obs_edge[n].event = observer.active;
    obs_edge[n].elapsed = DWT->CYCCNT - t;
    obs_events++;
}
void obs_sample(uint32_t trigger, uint32_t entry, uint32_t elapsed, uint32_t src)
{
    unsigned n = obs_samples & 255u;
    obs_dma[n].trigger = trigger;
    obs_dma[n].entry = entry;
    obs_dma[n].elapsed = elapsed;
    obs_dma[n].source = src;
    if (entry-trigger > obs_acquisition_max) obs_acquisition_max = entry-trigger;
    if (elapsed > obs_isr_max) obs_isr_max = elapsed;
    obs_samples++;
}
