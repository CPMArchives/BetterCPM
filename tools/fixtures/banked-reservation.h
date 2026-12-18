    static int previous = -1;
    static FILE *events;
    if (previous != (int)bc_bank) {
        if (!events) events = fopen("banks.log", "w");
        if (!events || fprintf(events, "%d %d %04x %04x %d\n",
                previous, bc_bank, bc_pc, bc_sp, maxbnk) < 0) exit(92);
        previous = bc_bank;
        fflush(events);
    }
