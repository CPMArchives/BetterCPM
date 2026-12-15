/* Read the live inner CCP's editor and dispatch state in the private
 * qualification build. Packing and warm reconstruction can move the CCP. */
#include <stdio.h>
#include <stdlib.h>

static void observe_ccp(void)
{
    static FILE *log;
    static int active;
    const unsigned base = getmem(CCPBASE) | ((unsigned)getmem(CCPBASE + 1) << 8);
    if (!base || base + CCP_DATA + 127 > 0x10000 || PC < base)
        return;
    const unsigned offset = PC - base;
    if (offset == CCP_READLN && getmem(PC) == 0xaf) {
        if (!log) {
            log = fopen("ccp.trace", "w");
            if (!log) { perror("ccp.trace"); exit(87); }
        }
        active = 1;
        fprintf(log, "read %c %u\n", 'A' + getmem(DRIVE), getmem(USERNO));
        return;
    }
    if (!active)
        return;
    switch (offset) {
    case EDIT_KEY:
        if (getmem(PC) != 0xfe || getmem(PC + 1) != 13) {
            fprintf(stderr, "Unexpected editor CR comparison\n");
            exit(87);
        }
        fprintf(log, "key %02X\n", A);
        break;
    case CCP_EDFIN:
    case CCP_DISPATCH: {
        const unsigned count = getmem(base + CCP_COUNT);
        if (count > 127) { fprintf(stderr, "Invalid command length\n"); exit(87); }
        fprintf(log, "%s %u", offset == CCP_EDFIN ? "finish" : "dispatch", count);
        for (unsigned i = 0; i < count; ++i)
            fprintf(log, " %02X", getmem(base + CCP_DATA + i));
        fputc('\n', log);
        break;
    }
    case V_COMMAND:    fputs("verb\n", log); break;
    case CCP_NAVIGATE: fputs("navigate\n", log); break;
    case CCP_CORE:     fputs("core\n", log); break;
    case CPX_DISPATCH: fputs("cpx\n", log); break;
    case CCP_LOAD:
        fputs("load\n", log);
        active = 0;
        break;
    case CCP_LOOP:
        fputs("loop\n", log);
        active = 0;
        break;
    }
}
