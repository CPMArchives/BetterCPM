/* Observe a single FLOW.COM on the guarded simulator. Record the
 * current BDOS selector and bytes crossing the public BIOS vectors. */
#include <stdio.h>
#include <stdlib.h>

static void observe_flow(void)
{
    static FILE *log;
    static int entering, done, fn, reading;
    static WORD ret, after;
    if (done) return;
    if (PC == COM_JUMP) {
        entering = 1;
        return;
    }
    if (entering) {
        if (PC != 0x100 || log) exit(87);
        log = fopen("flow.trace", "w");
        if (!log) { perror("flow.trace"); exit(87); }
        entering = 0;
    }
    if (!log) return;
    if (PC == 5) {
        fn = C;
        if (fn == 6) fprintf(log, "6 call %02X\n", E);
    }
    if (fn == 6 && PC == WARM_VECTOR + 3) fputs("6 status\n", log);
    if (PC == WARM_VECTOR + 6) {
        if (reading) exit(87);
        ret = getmem(SP) | ((WORD)getmem((WORD)(SP + 1)) << 8);
        after = SP + 2;
        reading = 1;
    }
    if (reading && PC == ret && SP == after) {
        fprintf(log, "%d in %02X\n", fn, A);
        reading = 0;
    }
    if (PC == WARM_VECTOR + 9) fprintf(log, "%d out %02X\n", fn, C);
    if (PC == WARM_VECTOR + 12) fprintf(log, "%d list %02X\n", fn, C);
    if (PC == WARM_VECTOR
#ifdef CCP_RETURN
        || PC == CCP_RETURN
#endif
    ) {
        if (reading || fclose(log)) exit(87);
        done = 1;
    }
}
