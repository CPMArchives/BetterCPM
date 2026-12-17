/* Read-only observation of the CCP's transient handoff, public vectors,
 * and the entry decision in the pinned Investigation 042 XSUB binary. */
#include <stdio.h>
#include <stdlib.h>

static WORD submit_word(WORD p)
{
    return getmem(p) | ((WORD)getmem((WORD)(p + 1)) << 8);
}

static void observe_submit(void)
{
    static FILE *log;
    static int entering, running, xsub;
    static WORD buffer, ret, caller_sp;
    if (PC == COM_JUMP) {
        entering = 1;
        return;
    }
    if (entering) {
        if (PC != 0x100) { fprintf(stderr, "Missing COM entry\n"); exit(87); }
        if (!log) {
            log = fopen("submit.trace", "w");
            if (!log) { perror("submit.trace"); exit(87); }
        }
#ifdef DRI_PROFILE
        fprintf(log, "owner %04X %02X", submit_word(TPATOP), getmem(0x54));
        if (getmem(0x54)) {
            fprintf(log, " %04X %04X %04X %04X %04X", submit_word(0x50),
                    submit_word(0x52), submit_word(0x56), submit_word(submit_word(0x50) + 0x25),
                    submit_word(submit_word(0x50) + 0x27));
        }
        fputc('\n', log);
#endif
        entering = 0;
        running = 1;
        xsub = submit_word(0x100) == 0xbc01 && submit_word(0x104) == 0x0157;
        fprintf(log, "entry %04X %04X ", submit_word(1), submit_word(6));
        for (unsigned i = 0; i < 16; ++i)
            fprintf(log, "%02X", getmem(0x100 + i));
        fputc('\n', log);
    }
    if (!running)
        return;
    if (xsub && (PC == 0x15b || PC == 0x15d || PC == 0x160 || PC == 0x179 || PC == 0x183))
        fprintf(log, "test %04X %02X %04X\n", PC, A, submit_word(6));
    if (PC == 5 && C == 10) {
        buffer = ((WORD)D << 8) | E;
        ret = submit_word(SP);
        caller_sp = SP + 2;
        fprintf(log, "input %04X %04X %u\n", submit_word(1), submit_word(6), getmem(buffer));
    }
    if (buffer && PC == ret && SP == caller_sp) {
        unsigned length = getmem(buffer + 1);
        fprintf(log, "returned %u ", length);
        for (unsigned i = 0; i < length; ++i)
            fprintf(log, "%02X", getmem((WORD)(buffer + 2 + i)));
        fputc('\n', log);
        buffer = 0;
    }
#ifdef DRI_PROFILE
    if (PC == CCP_RETURN) {
        fprintf(log, "ret %04X %04X\n", submit_word(1), submit_word(6));
        running = 0;
        fflush(log);
    }
#endif
    if (PC == WARM_VECTOR) {
        fprintf(log, "warm %04X %04X\n", submit_word(1), submit_word(6));
        running = 0;
        fflush(log);
    }
}
