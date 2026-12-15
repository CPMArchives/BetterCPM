/* Host-only hooks for build_cpmsim_stack_trace.py. Keep the first witness
 * for each (selected bank, resulting SP, kind of SP change) on each boot.
 * A restored SP is a new selection, even if it differs by just two bytes. */
#include <stdio.h>
#include <stdlib.h>

static unsigned bc_pc, bc_sp, bc_op, bc_sub, bc_bank;
static unsigned char bc_seen[3][65536];
static FILE *bc_trace;
static unsigned last_sp;

static void bc_before(void)
{
    /* Interrupt entry outside the opcode hooks must not go unmeasured. */
    static int started;
    if (started && last_sp != SP) exit(88);
    started = 1;
    bc_pc = PC;
    bc_sp = SP;
    bc_bank = selbnk;
    bc_op = getmem(PC);
    bc_sub = getmem((PC + 1) & 65535);
}

static void bc_after(void)
{
    last_sp = SP;
    int load = bc_op == 0x31 || bc_op == 0xf9 ||
        (bc_op == 0xed && bc_sub == 0x7b) ||
        ((bc_op == 0xdd || bc_op == 0xfd) && bc_sub == 0xf9);
    if (!load && bc_sp == SP) return;
    int delta = (int)SP - (int)bc_sp;
    if (bc_bank >= 3 || (!load && (delta < -2 || delta > 2))) exit(85);
    unsigned bit = load ? 32 : 1u << (delta + 2);
    if (bc_seen[bc_bank][SP] & bit) return;
    bc_seen[bc_bank][SP] |= bit;
    if (!bc_trace) {
        bc_trace = fopen("stack.trace", "w");
        if (!bc_trace) exit(86);
    }
    /* LD SP discards the old value, including the random power-on SP.
     * Relative changes retain both endpoints to expose guard crossings. */
    if (fprintf(bc_trace, "%x %04x %04x %04x %c\n",
                bc_bank, bc_pc, load ? 0 : bc_sp, (unsigned)SP, load ? 'L' : 'R') < 0 ||
        fflush(bc_trace)) exit(87);
}
