/* Read-only extension of the private restoration export's submit observer.
 * The worker moves with the caller's transaction area. Its DISKCALL return
 * address identifies the loaded base independently on each cache read. */
static void observe_cache(void)
{
    static FILE *trace;
    static WORD caller, caller_sp, worker;
    static int checking, payload;
    static WORD read_sp, drop;
    observe_submit();
    if (PC == 5 && C == 177) {
        WORD request = ((WORD)D << 8) | E;
        if (getmem(request + 1) != 2 || submit_word(request + 4) != 0x4554 ||
            submit_word(request + 6) != 0x5453)
            return;
        if (!trace) {
            trace = fopen("cache.trace", "w");
            if (!trace) { perror("cache.trace"); exit(87); }
        }
        caller = submit_word(SP);
        caller_sp = SP + 2;
        worker = drop = 0;
        fputs("unload TEST\n", trace);
    }
    if (!caller)
        return;
    if (PC == caller && SP == caller_sp) {
        fprintf(trace, "return %02X\n", A);
        fflush(trace);
        caller = 0;
        return;
    }
    if (PC == BDOS && C == 20 && D == 0xd7 && E == 0x75) {
        /* Identify both cache files, including the departing provider. */
        int slot = getmem(0xd775 + 7) - '0';
        if (slot != 0 && slot != 1)
            return;
        const char *name = slot ? "$$RSX01 RSC" : "$$RSX00 RSC";
        for (int i = 0; i < 11; i++)
            if (getmem(0xd776 + i) != name[i])
                return;
        worker = submit_word(SP) - 0x469;
        unsigned record = getmem(0xd775 + 32);
        fprintf(trace, "%s read %u\n", slot ? "HELLO" : "TEST", record);
        if (record == 5) {
            payload = 1;
            read_sp = SP + 2;
        }
    }
    if (!worker)
        return;
    /* Observe the BDOS result before DISKCALL saves A. On EOF the
     * worker must take the cached-file error path, never source padding. */
    if (payload && PC == worker + 0x469 && SP == read_sp) {
        fprintf(trace, "payload status %02X\n", A);
        payload = 0;
    }
    /* The NEXT return address locates R3DROP after relocation.
     * Check the adjacent RD_BAD and RD_HEADER targets before using
     * offsets from the pinned removal helper's listing. */
    if (PC == worker + 0x18b) {
        WORD ret = submit_word(SP);
        WORD base = ret - 0x151;
        if (getmem(ret) == 0xc2 && submit_word(ret + 1) == base + 0x38e &&
            getmem(ret + 3) == 0xcd && submit_word(ret + 4) == base + 0x28c)
            drop = base;
    }
    if (checking == 1)
        fprintf(trace, "next %04X\n", (WORD)(PC - worker));
    else if (checking == 2) {
        fprintf(trace, "drop %04X\n", (WORD)(PC - drop));
        if (PC == drop + 0x38e)
            drop = 0;
    }
    checking = 0;
    if (drop && PC == drop + 0x151) {
        fprintf(trace, "scan %u\n", getmem(drop + 0x3c7));
        checking = 2;
    }
    if (drop && PC == drop + 0x161 && getmem(PC) == 0xcd && submit_word(PC + 1) == drop + 0x37e) {
        fprintf(trace, "allocation %u %04X\n", getmem(drop + 0x3c7), ((WORD)D << 8) | E);
        /* A later helper can reuse this address. Wait for the next NEXT call. */
        drop = 0;
    }
    if (PC == worker + 0x200)
        fprintf(trace, "readerr %02X\n", A);
    if (PC == worker + 0x20a) {
        fprintf(trace, "cached %02X\n", A);
        checking = 1;
    }
    if (PC == worker + 0x1bb || PC == worker + 0x1d8) {
        WORD expected = worker + (PC == worker + 0x1bb ? 0x56b : 0x56f);
        fprintf(trace, "crc %04X %04X %04X\n", (WORD)(PC - worker),
                submit_word(worker + 0x565), submit_word(expected));
        checking = 1;
    }
}
