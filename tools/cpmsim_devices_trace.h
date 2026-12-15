/* Private cpmsim. Include the disk observer, then follow the active
 * character vector to its return, inspecting port instructions only. */
static void observe_devices(void)
{
    static FILE *log;
    static unsigned vector, ret, caller_sp, arg, route;
    static int port, value, pending;
    observe_disk();
    if (!vector && disk_word(0x3ffc) != 0xb39d)
        return;
    if (!log) {
        log = fopen("devices.trace", "w");
        if (!log) { perror("devices.trace"); exit(87); }
    }
    if (vector) {
        if (pending) {
            value = A;
            pending = 0;
        }
        if (PC == ret && SP == caller_sp) {
            fprintf(log, "bios %u %u %u %u %d %d\n", vector, route, arg, A, port, value);
            fflush(log);
            vector = 0;
            return;
        }
        unsigned op = getmem(PC);
        if (op == 0xdb || op == 0xd3) {
            unsigned addr = getmem((WORD)(PC + 1));
            if (op == 0xdb && addr == 0)
                return;                 /* console readiness poll */
            if (port != -1 || (op == 0xdb) != (vector == 9 || vector == 21)) {
                fprintf(stderr, "Unexpected device I/O at %04X\n", PC);
                exit(87);
            }
            port = addr;
            pending = op == 0xdb;
            if (!pending)
                value = A;
        }
        return;
    }
    if (PC == 5)
        fprintf(log, "bdos %u %u\n", C, E);
    if (PC < BIOS_ENTRY + 6 || PC > BIOS_ENTRY + 21 || (PC - BIOS_ENTRY) % 3)
        return;
    vector = PC - BIOS_ENTRY;
    ret = disk_word(SP);
    caller_sp = (WORD)(SP + 2);
    arg = C;
    route = getmem(3);
    port = value = -1;
}
