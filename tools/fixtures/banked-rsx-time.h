/* Host-only timing of the complete Bank 2 engine operation. The entry
 * is reached by a tail jump. Match the saved PC and SP at its return. */
    static FILE *timing;
    static unsigned op, resume, caller_sp;
    static unsigned long long start;
    if (op && bc_pc == resume && bc_sp == caller_sp) {
        if (bc_bank != 2 || T <= start) exit(91);
        if (fprintf(timing, "%u %llu\n", op, (unsigned long long)T - start) < 0 ||
            fflush(timing)) exit(92);
        op = 0;
    }
    if (bc_bank == 2 && bc_pc == 0x1000 && (A == 4 || A == 16)) {
        if (op) exit(93);
        if (!timing) timing = fopen("service.trace", "w");
        if (!timing) exit(94);
        op = A;
        start = T;
        resume = getmem(SP) | (getmem(SP + 1) << 8);
        caller_sp = SP + 2;
    }
