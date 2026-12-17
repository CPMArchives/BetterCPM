/* Host-side instruction hooks. The builder supplies the addresses from
 * the matched listings. No guest I/O port or code patch is needed. */
#include <stdio.h>
#include <stdlib.h>

static FILE *bc_trace;
static unsigned bc_active, bc_function, bc_arg, bc_bank, bc_changes;
static unsigned bc_unit, bc_reads, bc_selects, bc_rebuilds, bc_return;
static Tstates_t bc_start, bc_enter, bc_rebuild;

static void bc_before(void)
{
    if (!bc_active) {
        if (selbnk != 1 || PC != BC_TICK || getmem(PC) != 0xcd ||
            getmem(PC+1) != 5 || getmem(PC+2) != 0) return;
        bc_start = T;
        bc_function = C;
        bc_arg = 256*D + E;
        bc_rebuild = bc_return = bc_rebuilds = bc_selects = 0;
        bc_unit = bc_reads = bc_changes = 0;
        bc_active = 1;
    }
    bc_bank = selbnk;
    if (bc_bank == 1 && PC == BC_TICK+3) {
        if (bc_return) exit(81);
        if (!bc_trace) bc_trace = fopen("drive.trace", "w");
        if (!bc_trace || fprintf(bc_trace, "%u %u %u %u %u %u %u %llu %llu\n",
                bc_function, bc_arg, bc_unit, bc_reads, bc_selects, bc_changes,
                bc_rebuilds, (unsigned long long)bc_rebuild,
                (unsigned long long)(T-bc_start)) < 0 || fflush(bc_trace)) exit(82);
        bc_active = 0;
        return;
    }
    if (bc_bank != 0) return;
    if (PC == BC_SELECT) ++bc_selects;
    if (PC == BC_LOGIN) {
        if (bc_return) exit(83);
        bc_enter = T;
        bc_return = getmem(SP) + 256*getmem(SP+1);
        ++bc_rebuilds;
    } else if (bc_return && PC == bc_return) {
        bc_rebuild += T - bc_enter;
        bc_return = 0;
    }
    if (getmem(PC) == 0xd3) {
        /* The mapper selects the physical unit before each command. */
        if (getmem(PC+1) == 10) {
            if (bc_reads && bc_unit != A) exit(84);
            bc_unit = A;
        }
        if (getmem(PC+1) == 13) {
            if (A != 0) exit(85);
            ++bc_reads;
        }
    }
}

static void bc_after(void)
{
    if (bc_active && selbnk != bc_bank) ++bc_changes;
}
