/* Private cpmsim observer. Inspect state before the first CCP instruction. */
#include <stdio.h>
#include <stdlib.h>

static unsigned boot_word(WORD p)
{
    return getmem(p) | ((unsigned)getmem((WORD)(p + 1)) << 8);
}

static void observe_boot(void)
{
    static FILE *log;
    static int resume;
    const char *phase;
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
    else if (PC == 0x100 && boot_word(PC) == TEST_SP && boot_word(PC + 2) == TEST_OP)
        phase = "test";
    else
        return;
    if (!log) {
        log = fopen("boot.trace", "w");
        if (!log) { perror("boot.trace"); exit(87); }
    }
    fprintf(log, "%s %04X %02X %02X %04X %02X %04X %02X %02X %02X %04X %04X %04X %02X %04X\n",
            phase, PC, C, getmem(DRIVE), boot_word(DMA), getmem(0), boot_word(1),
            getmem(3), getmem(4), getmem(5), boot_word(6), boot_word(CCPBASE),
            boot_word(TPATOP), getmem(boot_word(TPATOP)), boot_word(boot_word(TPATOP) + 1));
    fflush(log);
}
