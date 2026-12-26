# Standard console follow-up, 26 December 2026

Tested release sources at 5e9d8b346f7b36ad88cb45a8ad90418162995181 with the CONFIG and console changes in this PR. All fetched files matched their Git blob IDs.

## Evidence for EDR-1102

- The release trial printed LF before the unknown-command question mark. A strict assertion caught what whitespace trimming had hidden. The corrected result is exactly `?\r\n`. Keep the message offsets by placing padding after the dollar terminators. The same convention applies to empty program and unavailable drive diagnostics. No general whitespace filter is involved.
- The unmodified Kaypro build failed in CONFIG on two relative bounds branches. Returning carry through the nearer FDBLIMIT label resolved the range without growing CONFIG. Both 1.4.2 Kaypro builds passed the core suite with the matching banner and blank prompt checks. An initial use of the old 1.4.1 harness rejected the new banner.
- The 332K cpmsim disk SHA-256 was `d8360d740cd4a1d40d371d4fe371e4261d5d32af1812d8cec4fdd4a6c6ad2260`. See cpmsim.txt for the direct console suite, batch.txt for 64 SUBMIT and XSUB combinations and journal.txt for the JavaScript interpreter and renderer component run. All 17 distribution tests passed. The silent LF and silent X probes passed with the repository PTY driver substituted for unavailable pexpect.
- kaypro.json separates the earlier 1.4.1 development trial from 1.4.2. The first 30 results cover 15 groups per model. The eight ckay results cover startup, core, admin and refusal tests. The 22 knext results cover utility media, display, ANSI, guards and six disk groups per model. Both models used VirtualKaypro with the test harness DRQ correction. The two c142verified results cover the separate 1.4.2 core runs. The full 30 results do not describe a fresh run on 1.4.2.

The JavaScript test used the Standard live adapter, a new A image and the packaged auxiliary disks in memory. Browser policy blocked local file navigation and loopback serving was unavailable. DOM layout, focus and physical keyboard interaction remain unverified. No website or packaged media changed. Physical machines are unavailable and outside the requested scope. No independent assessment or release authorization is implied.
