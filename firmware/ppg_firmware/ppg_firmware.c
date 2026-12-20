/*
 * PPG-Pulsmonitor: Firmware für das LaunchPad LP-MSPM0G3507
 *
 * Misst 100-mal pro Sekunde die Spannung an Pin PA25 und sendet jede Messung
 * als Textzeile "t_ms,raw" über USB an den PC (115200 Baud), z. B. "1230,2048".
 *
 *   t_ms  Zeit seit dem Start in Millisekunden
 *   raw   ADC-Wert von 0 (0 V) bis 4095 (etwa 3,3 V)
 *
 * Pins, Timer, ADC und UART sind in ppg_firmware.syscfg eingestellt.
 * Achtung: An PA25 dürfen nie mehr als 3,3 V anliegen.
 */

#include "ti_msp_dl_config.h"

#define SAMPLE_PERIOD_MS (10U)  /* 100 Hz, passend zum Timer in der .syscfg */
#define LED_TOGGLE_SAMPLES (50U) /* LED alle 0,5 s umschalten */

/* Austausch zwischen Interrupt und Hauptprogramm */
static volatile bool gNewSample      = false;
static volatile uint16_t gRaw        = 0;
static volatile uint32_t gSampleCount = 0;

/* Sendet eine Zahl als Dezimalziffern, z. B. 2048 -> '2' '0' '4' '8' */
static void uart_send_number(uint32_t value)
{
    char digits[10]; /* uint32_t hat höchstens 10 Ziffern */
    uint32_t n = 0;

    /* Ziffern entstehen von hinten nach vorne ... */
    do {
        digits[n++] = (char) ('0' + (value % 10U));
        value /= 10U;
    } while (value > 0U);

    /* ... und werden deshalb rückwärts gesendet */
    while (n > 0U) {
        DL_UART_Main_transmitDataBlocking(UART_0_INST, (uint8_t) digits[--n]);
    }
}

int main(void)
{
    SYSCFG_DL_init(); /* alle Einstellungen aus der .syscfg übernehmen */

    NVIC_EnableIRQ(ADC12_0_INST_INT_IRQN);
    DL_TimerG_startCounter(TIMER_0_INST);

    while (1) {
        /* Schlafen, bis der Interrupt eine neue Messung meldet */
        while (!gNewSample) {
            __WFE();
        }

        /* Wert und Nummer zusammen kopieren, ohne dass ein Interrupt stört */
        __disable_irq();
        uint16_t raw   = gRaw;
        uint32_t count = gSampleCount;
        gNewSample     = false;
        __enable_irq();

        uart_send_number(count * SAMPLE_PERIOD_MS);
        DL_UART_Main_transmitDataBlocking(UART_0_INST, ',');
        uart_send_number(raw);
        DL_UART_Main_transmitDataBlocking(UART_0_INST, '\n');

        /* Lebenszeichen: rote LED1 blinkt einmal pro Sekunde */
        if ((count % LED_TOGGLE_SAMPLES) == 0U) {
            DL_GPIO_togglePins(GPIO_LEDS_PORT, GPIO_LEDS_STATUS_PIN);
        }
    }
}

/* Läuft automatisch, sobald der ADC eine Messung fertig hat */
void ADC12_0_INST_IRQHandler(void)
{
    switch (DL_ADC12_getPendingInterrupt(ADC12_0_INST)) {
        case DL_ADC12_IIDX_MEM0_RESULT_LOADED:
            gRaw = DL_ADC12_getMemResult(ADC12_0_INST, DL_ADC12_MEM_IDX_0);
            gSampleCount++;
            gNewSample = true;
            /* ADC scharf schalten: nächste Messung beim nächsten Timer-Takt */
            DL_ADC12_enableConversions(ADC12_0_INST);
            break;
        default:
            break;
    }
}
