/* Blink an LED on GPIO17 (header pin 11). Build: gcc -O2 blink.c -lpizero -o blink */
#include <pizero.h>

int main(void)
{
    if (pz_init() < 0)
        return 1;
    pz_gpio_mode(17, PZ_OUT);
    for (;;) {
        pz_gpio_write(17, 1);
        pz_delay_us(500000);
        pz_gpio_write(17, 0);
        pz_delay_us(500000);
    }
}
