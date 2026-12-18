/* cpmsim only. Time the client CALL through return, then its warm check.
 * Engine, VERIFY and provider are nested. Each return must match PC and SP.
 * A nonzero fault address selects one disposable second-call experiment. */
    static FILE *out;
    static unsigned callpc, gate, verify, sum, crc, graph, fault;
    static unsigned mode, n, warm, damaged, sp0;
    static unsigned long long t0, start[6], elapsed[6];
    static unsigned resume[6], caller[6], active[6], seen[6];
    if (!out) {
        FILE *cfg = fopen("probe.cfg", "r");
        out = fopen("probe.log", "w");
        if (!out || !cfg || fscanf(cfg, "%x%x%x%x%x%x%x", &callpc, &gate, &verify,
                                  &sum, &crc, &graph, &fault) != 7) exit(91);
        fclose(cfg);
    }
    if (bc_bank == 1 && bc_pc == callpc && getmem(PC) == 0xcd &&
        (getmem(PC+1) | (getmem(PC+2) << 8)) == gate) {
        if (mode) exit(92);
        mode = 1;
        n++;
        t0 = T;
        sp0 = SP;
        for (int i=0; i<6; ++i) elapsed[i] = seen[i] = 0;
    }
    if (bc_bank == 2 && bc_pc == 0x1000 && A == 16 && warm) {
        if (mode) exit(93);
        mode = 2;
        warm = 0;
        for (int i=0; i<6; ++i) elapsed[i] = seen[i] = 0;
    }
    if (mode && bc_bank == 2) {
        if (mode == 1 && n == 2 && fault && !damaged && bc_pc == 0x1000 && A == 4) {
            putmem(fault, getmem(fault) ^ 1);
            damaged = 1;
            fprintf(out, "damage %x\n", fault);
            fflush(out);
        }
        unsigned addr[6] = {0x1000, verify, 0x324c, sum, crc, graph};
        for (int i=5; i>=0; --i) {
            if (active[i] && bc_pc == resume[i] && SP == caller[i]) {
                elapsed[i] += T - start[i];
                active[i] = 0;
                if (i == 0 && mode == 2) {
                    fprintf(out, "warm %llu %u\n", elapsed[0], seen[1]);
                    fflush(out);
                    mode = 0;
                }
            }
            if (mode && bc_pc == addr[i]) {
                if (active[i]) exit(94);
                active[i] = 1;
                seen[i]++;
                start[i] = T;
                resume[i] = getmem(SP) | (getmem(SP+1) << 8);
                caller[i] = SP + 2;
                if (i == 2 && damaged) {
                    fprintf(out, "ran\n");
                    fflush(out);
                }
            }
        }
    }
    if (mode == 1 && bc_bank == 1 && bc_pc == callpc+3 && SP == sp0) {
        fprintf(out, "call %llu", (unsigned long long)T - t0);
        for (int i=0; i<6; ++i) fprintf(out, " %llu %u", elapsed[i], seen[i]);
        fprintf(out, " %u\n", L);
        fflush(out);
        mode = 0;
        warm = 1;
    }
    if (damaged && mode == 1 && bc_bank == 0 && !active[0] && !seen[2] && seen[0]) {
        fprintf(out, "refused\n");
        fflush(out);
        mode = 0;
        warm = 0;
    }
