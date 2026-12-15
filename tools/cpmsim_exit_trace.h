/* Read-only instruction observer for transient exit and CCP reconstruction. */
#include <stdio.h>
#include <stdlib.h>

static WORD exit_word(WORD p)
{
    return getmem(p) | ((WORD)getmem((WORD)(p + 1)) << 8);
}

static void observe_exit(void)
{
    static FILE *log;
    static WORD previous, entry_sp;
    static int resume, running;
    WORD base = exit_word(CCPBASE);
    int prompt = base && PC == base + CCP_READLN && getmem(PC) == 0xaf;
    if (!log) {
        if (!prompt) return;
        log = fopen("exit.trace", "w");
        if (!log) { perror("exit.trace"); exit(87); }
    }
    if (prompt || resume) {
        if (resume && PC != base) { fprintf(stderr, "Bad CCP transfer\n"); exit(87); }
        fprintf(log, "%s %c %d %04X %02X %04X %02X %02X %02X %04X %02X %04X %02X\n",
                resume ? "ccp" : "prompt", 'A' + getmem(DRIVE), getmem(USERNO),
                exit_word(DMA), getmem(0), exit_word(1), getmem(3), getmem(4),
                getmem(5), exit_word(6), getmem(exit_word(6)), exit_word(exit_word(6) + 1),
                getmem(LIVE_PATH));
        resume = 0;
    }
    if (PC == RESUME_JUMP) resume = 1;
    if (PC == COMDONE) {
        fprintf(log, "result %02X\n", A);
        if (A) {
            fputs("partial ", log);
            for (unsigned i = 0; i < BLOCK_BYTES; ++i)
                fprintf(log, "%02X", getmem(0x100 + i));
            fputc('\n', log);
        }
    }
    if (PC == COM_JUMP) {
        fputs("jump\n", log);
        running = 1;
        entry_sp = SP;
    }
    if (PC == 0x100) {
        fputs("image ", log);
        for (unsigned i = 0; i < 64; ++i)
            fprintf(log, "%02X", getmem(PC + i));
        fputc('\n', log);
        if (running)
            fprintf(log, "entry %c %d %04X %04X\n", 'A' + getmem(DRIVE),
                    getmem(USERNO), exit_word(DMA), exit_word(SP));
    }
    if (running && PC == 5 && C == 0) fputs("function0\n", log);
    if (running && getmem(PC) == 0xc9 && SP == entry_sp)
        fprintf(log, "ret %04X\n", exit_word(SP));
    if (PC == 0) fprintf(log, "zero %02X\n", getmem(previous));
    if (PC == WARM_VECTOR) {
        fprintf(log, "warm %02X %c %d %04X %04X %04X\n", getmem(previous),
                'A' + getmem(DRIVE), getmem(USERNO),
                exit_word(1), exit_word(6), exit_word(DMA));
        running = 0;
    }
    previous = PC;
}
