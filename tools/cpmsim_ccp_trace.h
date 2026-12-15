/* Read the live inner CCP's editor and dispatch state in the private
 * qualification build. Packing and warm reconstruction can move the CCP. */
#include <stdio.h>
#include <stdlib.h>

static void observe_ccp(void)
{
    static FILE *log;
    static int active;
#ifdef RESIDENT_BDOS
    /* Calls through the public jump while the CCP or a CPX owns dispatch.
     * Stop at transient lookup, before a COM can issue its own calls. */
    static unsigned close_pc, close_sp;
    if (close_pc && PC == close_pc && SP == close_sp) {
        fprintf(log, "closed %02X\n", A);
        close_pc = 0;
    }
    if (active == 2 && PC == 5 && C >= 15 && C <= 23) {
        if (C == 16) {
            close_pc = getmem(SP) | ((unsigned)getmem((WORD)(SP + 1)) << 8);
            close_sp = (WORD)(SP + 2);
        }
        fprintf(log, "bdos %u %c%u", C, 'A' + getmem(DRIVE), getmem(USERNO));
        if (C == 17) {
            const WORD fcb = (D << 8) | E;
            for (unsigned i = 0; i < 12; ++i)
                fprintf(log, " %02X", getmem(fcb + i));
        }
        fputc('\n', log);
    }
#endif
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
    case CCP_DISPATCH:
    case V_COMMAND: {
        if (offset == V_COMMAND) active = 2;
        const unsigned count = getmem(base + CCP_COUNT);
        if (count > 127) { fprintf(stderr, "Invalid command length\n"); exit(87); }
        const char *stage = offset == CCP_EDFIN ? "finish" :
                            offset == CCP_DISPATCH ? "dispatch" : "verb";
        fprintf(log, "%s %u", stage, count);
        for (unsigned i = 0; i < count; ++i)
            fprintf(log, " %02X", getmem(base + CCP_DATA + i));
        fputc('\n', log);
        break;
    }
    case CCP_SAVE:
        fputs("save\n", log);
#ifdef RESIDENT_BDOS
        fputs("pages ", log);
        for (unsigned i = 0x100; i < 0x300; ++i)
            fprintf(log, "%02X", getmem(i));
        fputc('\n', log);
#endif
        break;
    case CPX_RETURN:
        if (F & C_FLAG)
            fputs("handled\n", log);
        break;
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
