/* Test simulator only. An explicit per-run file arms one fault at warm
 * validation or during candidate staging. Track actual leaf entry addresses independently of output. */
    static unsigned mode, directory, opened, grant, xgrant, kind;
    static int configured, invoked, injected, closed;
    static FILE *audit;
    if (!configured) {
        configured = 1;
        FILE *cfg = fopen("rsx-watch.cfg", "r");
        if (cfg) {
            if (fscanf(cfg, "%u %x %x %x %x %x", &mode, &directory, &opened,
                       &grant, &xgrant, &kind) != 6) exit(91);
            fclose(cfg);
            audit = fopen("rsx-watch.log", "w");
            if (!audit) exit(92);
        }
    }
    if (audit && bc_bank == 2) {
        if (bc_pc >= 0x324c && bc_pc <= 0x384c && (bc_pc & 255) == 0x4c) {
            if (injected && mode < 5) exit(93);
            fprintf(audit, "call %04x\n", bc_pc);
            invoked = 1;
        }
        if ((mode == 5 || mode == 6) && invoked && !injected && bc_pc == directory && getmem(kind) == 9) {
            unsigned address = mode == 5 ? 0x334c : 0x3380;
            putmem(address, getmem(address) ^ 1);
            fprintf(audit, "candidate %04x\n", address);
            injected = 1;
        }
        if (mode == 7 && invoked && !injected && bc_pc == 0x1000 && getmem(kind) == 16)
            injected = 1; /* Change the descriptor only after returning to bank 0. */
        if (mode && mode < 5 && invoked && !injected && bc_pc == 0x1000 && getmem(kind) == 16) {
            unsigned address = (mode & 1) ? directory : (mode == 2 ? 0x324c : 0x334c);
            putmem(address, getmem(address) ^ 1);
            fprintf(audit, "fault %04x\n", address);
            injected = 1;
        }
        if (mode < 5 && injected && !closed && bc_pc >= 0x3000 && bc_pc < 0x6000) exit(94);
    }
    /* A fresh verified boot may use a new copy at the same address. */
    if (mode == 7 && closed == 1 && bc_bank == 0) {
        if (bc_pc >= 0x7800 && bc_pc < 0x7e00) exit(96);
        if (bc_pc < 0x80) {
            fprintf(audit, "raw recovery\n");
            closed = 2;
        }
    }
    if ((mode < 5 || mode == 7) && injected && !closed && bc_bank == 0) {
        if (mode == 7) {
            putmem(directory, getmem(directory) ^ 1);
            fprintf(audit, "fault %04x\n", directory);
        }
        if (getmem(opened) || getmem(grant) || getmem(xgrant-1) ||
            getmem(0x1884) || getmem(0x1885)) exit(95);
        for (unsigned slot = 0; slot < 7; slot++)
            if (getmem(xgrant+slot)) exit(95);
        fprintf(audit, "dispatch closed\n");
        closed = 1;
    }
