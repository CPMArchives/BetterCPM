/* Serial-only IMSAI: VIO is absent. No guest device behavior is emulated here. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
int slf;
uint8_t bg_color[3], fg_color[3];
static void absent(void) {
    fputs("Unconfigured IMSAI VIO accessed\n", stderr);
    exit(1);
}
void imsai_vio_init(void) { absent(); }
void imsai_vio_off(void) {}
unsigned char imsai_vio_kbd_status_in(void) { absent(); return 0; }
int imsai_vio_kbd_in(void) { absent(); return -1; }
