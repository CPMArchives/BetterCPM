/* Private guarded simulator only. Follow each BIOS call to its return.
 * The LAYERS transient sets the marker after selecting alternative DMA. */
#include <stdio.h>
#include <stdlib.h>

static unsigned layer_word(WORD p)
{
    return getmem(p) | ((unsigned)getmem((WORD)(p + 1)) << 8);
}

static void observe_layers(void)
{
    static FILE *log;
    static unsigned vector, ret, caller_sp, arg, route, phase, col, pending, ch;
    static int port, raw;
    if (!vector && (PC < BIOS_ENTRY + 6 || PC > BIOS_ENTRY + 36
                    || (PC - BIOS_ENTRY) % 3 || layer_word(0x3ffc) != 0xa73c))
        return;
    if (layer_word(DMA_ADDR) != 0x4000 || PC == BIOS_ENTRY + 36) {
        fprintf(stderr, "Unexpected character DMA change at %04X\n", PC);
        exit(87);
    }
    if (!vector) {
        if (!log) {
            log = fopen("layers.trace", "w");
            if (!log) { perror("layers.trace"); exit(87); }
        }
        vector = PC - BIOS_ENTRY;
        ret = layer_word(SP);
        caller_sp = (WORD)(SP + 2);
        arg = C;
        route = getmem(3);
        phase = getmem(0x3fff);
        col = getmem(COLUMN_ADDR);
        pending = getmem(PENDING_ADDR);
        ch = getmem(PENDCH_ADDR);
        port = raw = -1;
        return;
    }
    if (port >= 0 && raw < 0)
        raw = A;                        /* before the BIOS parity mask */
    if (vector == 21 && getmem(PC) == 0xdb && getmem((WORD)(PC + 1)) != 0) {
        if (port >= 0) { fprintf(stderr, "Extra READER input\n"); exit(87); }
        port = getmem((WORD)(PC + 1));
    }
    if (PC == ret && SP == caller_sp) {
        fprintf(log, "%u %u %u %u %u %u %u %u %d %d\n", phase, vector, route,
                arg, A, col, pending, ch, port, raw);
        fflush(log);
        vector = 0;
    }
}
