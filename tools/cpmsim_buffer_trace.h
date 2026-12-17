/* Private qualification build. Follow each Function 10 from CALL 5 to
 * its own return frame or the public warm restart. Never supply input. */
#include <stdio.h>
#include <stdlib.h>

static WORD buffer_word(WORD p)
{
    return getmem(p) | ((WORD)getmem((WORD)(p + 1)) << 8);
}

static void observe_buffer(void)
{
    static FILE *log;
    static int entering, running, reading;
    static WORD buf, ret, caller_sp;
    static unsigned reads;
    if (PC == COM_JUMP) {
        entering = 1;
        return;
    }
    if (entering) {
        if (PC != 0x100 || running) exit(87);
        if (!log) {
            log = fopen("buffer.trace", "w");
            if (!log) { perror("buffer.trace"); exit(87); }
        }
        entering = 0;
        running = 1;
        fprintf(log, "entry %04X %04X\n", buffer_word(1), buffer_word(6));
    }
    if (!running) return;
    if (PC == 5 && C == 10) {
        if (reading) exit(87);
        reading = 1;
        buf = ((WORD)D << 8) | E;
        ret = buffer_word(SP);
        caller_sp = SP + 2;
        reads = 0;
        fprintf(log, "read %04X %u\n", buf, getmem(buf));
    }
    /* WBOOT and CONIN are entries 1 and 3 in the same BIOS table. */
    if (reading && PC == WARM_VECTOR + 6) ++reads;
    if (reading && PC == ret && SP == caller_sp) {
        unsigned n = getmem(buf + 1);
        fprintf(log, "return %u %u ", reads, n);
        for (unsigned i = 0; i < n; ++i)
            fprintf(log, "%02X", getmem((WORD)(buf + 2 + i)));
        fputc('\n', log);
        reading = 0;
    }
    if (reading && PC == 0) fputs("restart\n", log);
#ifdef CCP_RETURN
    if (PC == CCP_RETURN) {
        if (reading) exit(87);
        fputs("ret\n", log);
        fflush(log);
        running = 0;
    }
#endif
    if (PC == WARM_VECTOR) {
        if (reading) fprintf(log, "abandon %u\n", reads);
        fputs("warm\n", log);
        fflush(log);
        reading = running = 0;
    }
}
