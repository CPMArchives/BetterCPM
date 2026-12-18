    /* Host witness for the fixed cpmsim profile. Observe the MMU actually
     * allocated, including banks the guest never selects. */
    static int last_count = -1, last_size = -1;
    static FILE *inventory;
    if (maxbnk != last_count || segsize != last_size) {
        if (!inventory) inventory = fopen("inventory.trace", "w");
        if (!inventory || fprintf(inventory, "%d %d\n", maxbnk, segsize) < 0 ||
            fflush(inventory)) exit(96);
        last_count = maxbnk;
        last_size = segsize;
    }
