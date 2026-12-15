/* Private qualification build only. Observe C controller commands, including
 * the preread before a deblocked write. Inject before any host or DMA I/O. */
static void fdco_out(BYTE data)
{
    static FILE *log;
    static unsigned attempts[256][2];
    static int inject;
    if (drive != 2 || data > 1 || dma_read(0x3ffe) != 0xa9) {
        retry_original_out(data);
        return;
    }
    if (!log) {
        log = fopen("controller.trace", "w");
        if (!log) { perror("controller.trace"); exit(87); }
        inject = access("inject-retries", F_OK) == 0;
    }
    unsigned phase = dma_read(0x3fff);
    unsigned n = ++attempts[phase][data];
    if (inject && phase == 8 && !data && n == 1)
        status = 4;
    else if (inject && ((phase == 11 && !data) || (phase == 12 && data)) && n <= 10)
        status = data ? 6 : 5;
    else
        retry_original_out(data);
    fprintf(log, "%u %u %u %u %u %u %u %u %u\n", phase, data, n, track,
            fdc_track_bytes[drive], fdc_sector_offset[drive], fdc_transfer_size[drive],
            ((unsigned)dmadh << 8) | dmadl, status);
    fflush(log);
}
