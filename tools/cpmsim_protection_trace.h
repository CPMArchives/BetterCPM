/* Private qualification build. Observe CALL 5 and restart without changing CP/M. */
#include <stdio.h>
#include <stdlib.h>

static WORD protection_word(WORD p)
{
    return getmem(p) | ((WORD)getmem((WORD)(p + 1)) << 8);
}

static void protection_bytes(FILE *log, WORD p, unsigned n)
{
    for (unsigned i = 0; i < n; ++i)
        fprintf(log, "%02X", getmem((WORD)(p + i)));
}

static void observe_protection(void)
{
    static FILE *log;
    static int entering, running, pending, restart;
    static WORD ret, caller_sp, alv;
    static unsigned size;
    static unsigned char allocation[8192];

    if (PC == COM_JUMP) {
        if (running) exit(87);
        entering = 1;
        return;
    }
    if (entering) {
        if (PC != 0x100) exit(87);
        if (!log) {
            log = fopen("protection.trace", "w");
            if (!log) { perror("protection.trace"); exit(87); }
        }
        entering = 0;
        running = 1;
    }
    if (!running) return;
    /* BIOS WRITE is 13 jump slots after WBOOT. */
    if (PC == WARM_VECTOR + 39) exit(87);
    if (pending) {
        if (PC == 5 || (PC == ret && SP == caller_sp)) exit(87);
        if (PC == 0) {
            if (restart) exit(87);
            restart = 1;
            for (unsigned i = 0; i < size; ++i)
                if (allocation[i] != getmem((WORD)(alv + i))) exit(87);
            fprintf(log, "restart %u\n", size);
        }
    }
    if (PC == WARM_VECTOR) {
        if (pending && !restart) exit(87);
        if (pending) fputs("warm\n", log);
        fflush(log);
        running = pending = restart = 0;
    }
    if (PC != 5) return;
    WORD fcb = ((WORD)D << 8) | E;
    if (C == 28) {
        fprintf(log, "protect %u %u\n", getmem(DRIVE), protection_word(UB_RDONLY));
    } else if (C == 15) {
        fputs("open ", log);
        protection_bytes(log, fcb, 12);
        fputc('\n', log);
    } else if (C == 19 || C == 21 || C == 22 || C == 23 || C == 34) {
        pending = 1;
        ret = protection_word(SP);
        caller_sp = SP + 2;
        alv = protection_word(UB_ALVP);
        unsigned blocks = protection_word(UB_DSM) + 1u;
        size = (blocks + 7) / 8;
        if (!alv || alv + size > 65536u) exit(87);
        for (unsigned i = 0; i < size; ++i)
            allocation[i] = getmem((WORD)(alv + i));
        /* D is full. Ignore padding bits in its last allocation byte. */
        if (getmem(DRIVE) == 3)
            for (unsigned i = 0; i < blocks; ++i)
                if (!(allocation[i / 8] & (0x80 >> (i % 8)))) exit(87);
        fprintf(log, "op %u %u %u ", C, getmem(DRIVE), protection_word(UB_RDONLY));
        protection_bytes(log, fcb, 12);
        if (C == 23) {
            fputc(' ', log);
            protection_bytes(log, fcb + 16, 12);
        }
        if (C == 21 || C == 34) {
            fputc(' ', log);
            protection_bytes(log, fcb + (C == 21 ? 32 : 33), C == 21 ? 1 : 3);
            WORD dma = protection_word(DMA);
            unsigned char value = getmem(dma);
            for (unsigned i = 1; i < 128; ++i)
                if (getmem((WORD)(dma + i)) != value) exit(87);
            fprintf(log, " %02X", value);
        }
        fputc('\n', log);
        fflush(log);
    }
}
