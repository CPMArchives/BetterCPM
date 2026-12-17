    /* Record actual bank changes and interrupt flags, including the first
     * instruction of each COM. This hook only observes the host CPU. */
    static unsigned previous = 255, flags = 255;
    static FILE *events;
    if (previous != bc_bank || flags != IFF || (bc_bank == 1 && PC == 0x100)) {
        if (!events) events = fopen("mapping.trace", "w");
        if (!events || fprintf(events, "%u %04x %u\n", bc_bank, bc_pc, IFF) < 0)
            exit(89);
        previous = bc_bank;
        flags = IFF;
    }
