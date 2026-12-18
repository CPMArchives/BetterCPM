/* Insert in the private cpmsim build immediately before physical seek.
 * Record each E track-zero access. Reject selected commands before I/O. */
if (drive == 4 && pos == 0) {
    static unsigned int step;
    static const unsigned char faults[] = {
        5, 0,
        5, 0, 6, 0, 0, 0,
        5, 0, 6, 0, 0, 0,
        5, 0, 6, 0, 0, 0
    };
    unsigned int error;
    unsigned char previous[256];
    FILE *log;
    if (step >= sizeof faults || sector_size != sizeof previous ||
        pread(*disks[drive].fd, previous, sizeof previous, 0) != sizeof previous)
        exit(81);
    error = faults[step++];
    log = fopen("physical.log", "a");
    if (!log || fprintf(log, "%u %u ", (unsigned)data, error) < 0)
        exit(82);
    for (unsigned int j = 0; j < sizeof previous; j++)
        fprintf(log, "%02x", previous[j]);
    if (fputc(10, log) == EOF || fclose(log)) exit(83);
    if (error) {
        status = error;
        return;
    }
}
