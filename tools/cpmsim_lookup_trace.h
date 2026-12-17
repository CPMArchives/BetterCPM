/* Observe the reloadable CCP only while it is live. The protected reader
 * can overwrite it before the common gateway accepts or rejects the COM. */
#include <stdio.h>
#include <stdlib.h>

static void lookup_bytes(FILE *log, unsigned start, unsigned count)
{
    for (unsigned i = 0; i < count; i++)
        fprintf(log, "%02X", (unsigned)getmem(start + i));
}

static void observe_lookup(void)
{
    static FILE *log;
    static enum { WAIT_LINE, DISPATCHING, READING, FINISHED, RESTART } state;
#ifdef RECOVERY_CALLS
    /* Only observe calls while the resident handler owns the command.
     * Pair a BDOS result with the caller's return address and stack. */
    static unsigned caller, stack;
    if (caller && PC == caller && SP == stack) {
        fprintf(log, " %02X\n", A);
        caller = 0;
    }
    if (state == DISPATCHING && PC == 5 && (C == 10 || C == 19 || C == 20 || C == 22)) {
        if (caller) { fprintf(stderr, "Unfinished resident call\n"); exit(87); }
        caller = getmem(SP) | ((unsigned)getmem((WORD)(SP + 1)) << 8);
        stack = (WORD)(SP + 2);
        fprintf(log, "bdos %u %c%u ", C, 'A' + getmem(DRIVE), getmem(USERNO));
        if (C == 10)
            fputs("answer", log);
        else
            lookup_bytes(log, (D << 8) | E, 12);
    }
#endif
    if (state == READING && PC == COMDONE) {
        fprintf(log, "result %02X\n", (unsigned)A);
#ifdef REJECTION_LIMIT
        /* The command processor may already be overwritten. Sample the
         * loaded prefix before WBOOT reuses 0100h for the reloader. */
        if (A == 0xfe || A == 0xff) {
            fputs("partial ", log);
            lookup_bytes(log, 0x100, A == 0xfe ? BLOCK_BYTES : REJECTION_LIMIT);
            fputc('\n', log);
        }
#endif
        state = FINISHED;
        return;
    }
    if (state == FINISHED) {
        if (PC == COM_JUMP)
            fputs("jump\n", log);
        if (PC == 0)
            fputs("abort\n", log);
        if (PC == WARM_VECTOR) {
            fputs("wboot\n", log);
            state = RESTART;
        }
    }
    if (state != WAIT_LINE && PC == 0x100) {
        /* WBOOT reuses 0100h for the reloader. Record its identity too. */
        fputs("image ", log);
        lookup_bytes(log, PC, 16);
        fputc('\n', log);
        if (state == RESTART) {
            state = WAIT_LINE;
            fputs("recovery\n", log);
            return;
        }
        state = WAIT_LINE;
        const unsigned length = getmem(0x80);
        if (length > 127) { fprintf(stderr, "Invalid tail length\n"); exit(87); }
        fprintf(log, "entry %c %u %04X ", 'A' + getmem(DRIVE), getmem(USERNO),
                (unsigned)getmem(DMA) | ((unsigned)getmem(DMA + 1) << 8));
#ifdef FULL_FCB
        const unsigned prefix = 16;
#else
        const unsigned prefix = 12;
#endif
        lookup_bytes(log, 0x5c, prefix);
        fputc(' ', log);
        lookup_bytes(log, 0x6c, prefix);
        fputc(' ', log);
        lookup_bytes(log, 0x80, length + 2);
        fputc('\n', log);
        return;
    }
    if (state == READING)
        return;
    const unsigned base = getmem(CCPBASE) | ((unsigned)getmem(CCPBASE + 1) << 8);
    if (!base || base + CCP_DATA + 127 > 0x10000 || PC < base)
        return;
    const unsigned offset = PC - base;
    if (offset == CCP_READLN && getmem(PC) == 0xaf) {
        if (!log) {
            log = fopen("lookup.trace", "w");
            if (!log) { perror("lookup.trace"); exit(87); }
        }
        state = DISPATCHING;
#ifdef LIVE_PATH
        const unsigned count = getmem(LIVE_PATH);
        if (count > 6) { fprintf(stderr, "Invalid PATH length\n"); exit(87); }
        fputs("path ", log);
        lookup_bytes(log, LIVE_PATH, 1 + 2 * count);
        fputc('\n', log);
#endif
        fprintf(log, "read %c %u\n", 'A' + getmem(DRIVE), getmem(USERNO));
        return;
    }
    if (state != DISPATCHING)
        return;
    switch (offset) {
    case V_COMMAND: {
        const unsigned length = getmem(base + CCP_COUNT);
        if (length > 127) { fprintf(stderr, "Invalid verb length\n"); exit(87); }
        fputs("verb ", log);
        lookup_bytes(log, base + CCP_DATA, length);
        fputc('\n', log);
        break;
    }
    case CPX_RETURN:
        if (F & C_FLAG)
            fputs("handled\n", log);
        break;
    case CCP_LOAD: fputs("load\n", log); break;
    case CCP_LOP:
#ifdef LIVE_PATH
        fprintf(log, "context %c %u\n", 'A' + getmem(DRIVE), getmem(USERNO));
#endif
        fputs("open ", log);
        lookup_bytes(log, base + CCP_FCB, 12);
        fputc('\n', log);
        break;
    case CCP_MKTAIL:
        fputs("prepare\n", log);
        state = READING;
        break;
    case CCP_LOOP:
        fputs("loop\n", log);
        state = WAIT_LINE;
        break;
    }
}
