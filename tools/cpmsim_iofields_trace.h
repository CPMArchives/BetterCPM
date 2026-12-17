/* Supplement the existing logical-device trace. Arm only while the
 * transient marks its character tests, outside the DMA sentinel checks. */
static int io_watch;

void check_io_memory(WORD addr)
{
    if (io_watch && ((addr >= 0x80 && addr < 0x100) ||
                     (addr >= 0x4000 && addr < 0x4080))) {
        fprintf(stderr, "Character DMA access %04X\n", addr);
        exit(86);
    }
}

static void observe_iofields(void)
{
    static unsigned ret, sp, fn, route, arg;
    static FILE *log;
    static unsigned selected;
    if (!io_watch) selected = disk_word(DMA_ADDR);
    io_watch = disk_word(0x3ffc) == 0xb39d;
    if (!io_watch) {
        if (fn) exit(87);
        return;
    }
    unsigned dma = disk_word(DMA_ADDR);
    if (dma != selected || (dma != 0x80 && dma != 0x4000)) exit(87);
    if (PC == BIOS_ENTRY + 36) exit(87);
    if (fn && PC == ret && SP == sp) {
        if (getmem(3) != (fn == 8 ? arg : route)) exit(87);
        fprintf(log, "%02X\n", (fn == 3 || fn == 7) ? A : 0);
        fn = 0;
    }
    if (PC == 5) {
        if (fn) exit(87);
        if (!log) {
            log = fopen("fields.trace", "w");
            if (!log) { perror("fields.trace"); exit(87); }
        }
        ret = disk_word(SP);
        sp = (WORD)(SP + 2);
        fn = C;
        route = getmem(3);
        arg = E;
        unsigned pending = getmem(PENDING_ADDR) ? getmem(PENDCH_ADDR) : 0;
        fprintf(log, "%04X %02X %02X %u %02X ", dma, pending, route, fn,
                (fn == 3 || fn == 7) ? 0 : arg);
    }
    observe_devices();
}
