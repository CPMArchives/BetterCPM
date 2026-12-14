/* Included in the private qualification copy of simz80.c only.
 * Read registers and memory at instruction boundaries. Never write guest state.
 * The probe enables tracing at 3FFEh and identifies the operation at 3FFFh. */
#include <stdio.h>
#include <stdlib.h>

static unsigned disk_word(WORD p)
{
    return getmem(p) | ((unsigned)getmem((WORD)(p + 1)) << 8);
}

static void observe_disk(void)
{
    static FILE *log;
    static unsigned ret, caller_sp;
    if (log && PC == ret && SP == caller_sp) {
        fprintf(log, "%02X\n", A);
        fflush(log);
        ret = 0x10000;
    }
    if ((PC != BIOS_ENTRY + 36 && PC != BIOS_ENTRY + 39 && PC != BIOS_ENTRY + 42)
        || getmem(0x3ffe) != 0xa9)
        return;
    if (!log) {
        log = fopen("bios.trace", "w");
        if (!log) { perror("bios.trace"); exit(87); }
    } else if (ret != 0x10000) {
        fprintf(stderr, "unfinished BIOS call\n");
        exit(87);
    }
    ret = disk_word(SP);
    caller_sp = (WORD)(SP + 2);
    fprintf(log, "%02X %02X %04X %02X %04X %04X %04X ",
            getmem(0x3fff), PC - BIOS_ENTRY, (B << 8) | C,
            getmem(DISK_STATE), disk_word(DISK_STATE + 1),
            disk_word(DISK_STATE + 3), disk_word(DISK_STATE + 5));
}
