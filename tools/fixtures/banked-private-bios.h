    /* Observe only the private jump table. Match each return by PC and SP.
     * One synchronous private BIOS call at a time, no guest writes. */
    if (bc_bank == 0) {
        static FILE *private_log;
        static unsigned pending, resume, caller_sp, dma;
        if (pending && PC == resume && SP == caller_sp) {
            if (fprintf(private_log, "r %u %u %u %u\n", pending, (unsigned)A,
                        (unsigned)(H*256+L), (unsigned)getmem(dma)) < 0) exit(92);
            pending = 0;
        }
        if (PC >= 0x61b && PC <= 0x630 && PC != 0x62d && (PC-0x600)%3 == 0) {
            if (pending || getmem(PC) != 0xc3) exit(93);
            if (!private_log) private_log = fopen("private.trace", "w");
            pending = (PC-0x600)/3;
            resume = getmem(SP) + 256*getmem((SP+1)&65535);
            caller_sp = (SP+2)&65535;
            if (pending == 12) dma = B*256+C;
            if (!private_log || fprintf(private_log, "c %u %u %u %u\n", pending,
                    (unsigned)(B*256+C), (unsigned)(D*256+E), (unsigned)getmem(dma)) < 0)
                exit(94);
        }
    }
