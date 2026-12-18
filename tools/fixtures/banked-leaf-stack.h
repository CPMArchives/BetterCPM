    /* Log each invocation separately. Ordinary stack.trace merges repeated depths. */
    static unsigned entry, initial, bottom, resume_pc;
    static FILE *calls;
    if (entry) {
        if (bc_bank != 2) exit(91);
        if (SP < bottom) bottom = SP;
        if (PC == resume_pc) {
            if (SP != initial + 2) exit(92);
            if (!calls) calls = fopen("calls.trace", "w");
            if (!calls || fprintf(calls, "%04x %04x %04x %04x\n",
                    entry, initial, bottom, resume_pc) < 0 || fflush(calls)) exit(93);
            entry = 0;
        }
    }
    if (bc_bank == 2 && (PC == 0x324c || PC == 0x384c ||
                         PC == 0x394c || PC == 0x4b4c)) {
        if (entry) exit(94);
        entry = PC;
        initial = bottom = SP;
        resume_pc = getmem(SP) | (getmem(SP+1) << 8);
    }
