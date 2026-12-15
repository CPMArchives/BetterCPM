/* Included only in the private guarded simulator. Observe real BIOS calls
 * and the accumulator at IN/OUT boundaries without performing any I/O
 * on behalf of the guest. The probe marks direct calls at 3FFEh. */
#include <stdio.h>
#include <stdlib.h>

static unsigned console_word(WORD addr)
{
    return getmem(addr) | ((unsigned)getmem((WORD)(addr + 1)) << 8);
}

static void observe_console(void)
{
    static FILE *log;
    static unsigned vector, ret, caller_sp, route, arg, empty, ready;
    static int pending, input, port, output;
    if (vector) {
        /* At the next instruction A still holds the unmasked IN result. */
        if (pending == 1) {
            if (A == 0 && !ready)
                ++empty;
            else if (A == 0xff && !ready)
                ++ready;
            else
                goto unexpected;
        } else if (pending == 2) {
            if (input != -1 || !ready)
                goto unexpected;
            input = A;
        }
        pending = 0;
        if (PC == ret && SP == caller_sp) {
            fprintf(log, "%u %u %u %u %u %u %d %d %d\n",
                    vector, route, arg, A, empty, ready, input, port, output);
            vector = 0;
            return;
        }
        if (getmem(PC) == 0xdb) {             /* IN A,(0) or IN A,(1) */
            unsigned source = getmem((WORD)(PC + 1));
            if (source > 1)
                goto unexpected;
            pending = source + 1;
        } else if (getmem(PC) == 0xd3) {      /* OUT (n),A */
            port = getmem((WORD)(PC + 1));
            if (output != -1 || (port != 1 && port != 3))
                goto unexpected;
            output = A;
        }
    }
    if (PC < BIOS_ENTRY + 6 || PC > BIOS_ENTRY + 18 || (PC - BIOS_ENTRY) % 3
        || SP > 0x3800 || console_word(0x3ffe) != 0xa95a)
        return;
    if (vector)
        goto unexpected;
    if (!log) {
        log = fopen("console.trace", "w");
        if (!log) { perror("console.trace"); exit(87); }
    }
    vector = PC - BIOS_ENTRY;
    ret = console_word(SP);
    caller_sp = (WORD)(SP + 2);
    route = getmem(3);
    arg = C;
    empty = ready = 0;
    input = port = output = -1;
    return;

unexpected:
    fprintf(stderr, "Unexpected console I/O or nested vector at %04X\n", PC);
    exit(87);
}
