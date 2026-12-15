/* Read-only observer for RSTART, public gateways and the live CCP. */
#include <stdio.h>
#include <stdlib.h>

static unsigned restart_word(WORD p)
{
    return getmem(p) | ((unsigned)getmem((WORD)(p + 1)) << 8);
}

static void observe_restart(void)
{
    static FILE *log;
    static int resume;
    const char *phase;
    unsigned base = restart_word(CCPBASE);
    unsigned top = restart_word(TPATOP);
    if (resume) {
        phase = "ccp";
        resume = 0;
    } else if (PC == RESUME_JUMP) {
        resume = 1;
        return;
    } else if (PC == BIOS_ENTRY)
        phase = "cold";
    else if (PC == BIOS_ENTRY + 3)
        phase = "warm";
    else if (PC == 0x100 && restart_word(PC) == 0x0031 && getmem(PC + 2) == 0x38)
        phase = "probe";
    else if (PC == 0)
        phase = "zero";
    else if (PC == base + CCP_READLN && getmem(PC) == 0xaf)
        phase = "prompt";
    else
        return;
    if (!log) {
        log = fopen("restart.trace", "w");
        if (!log) { perror("restart.trace"); exit(87); }
    }
    fprintf(log, "%s %04X %04X %02X %02X %02X %04X %04X %04X %02X %04X %02X ",
            phase, PC, SP, C, getmem(DRIVE), getmem(USERNO), restart_word(DMA),
            base, top, getmem(top), restart_word(top + 1), getmem(0x5d));
    for (int i = 0; i < 8; ++i)
        fprintf(log, "%02X", getmem(i));
    fputc(' ', log);
    for (int i = 0; i < 24; ++i)
        fprintf(log, "%02X", getmem((WORD)(base + i)));
    fputc('\n', log);
    fflush(log);
}
