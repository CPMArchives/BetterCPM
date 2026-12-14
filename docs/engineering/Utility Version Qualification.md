# Utility Version Qualification

The adopted contract is [Utility Version and Build Identification](../../specifications/UTILITY-VERSIONING.md). Build 001 is the first recorded identity under the new convention, not a historical build count. Utility versions and build counters are independent of subsystem interface/implementation versions.

## Implementation and size

Standalone `/VER` runs before normal initialization in completed BetterCP/M-owned runtime and native-build utilities. Resident dispatch selects a command-specific identity with the shared RCP build number. One shared source recognizer supplies exact-token, case-insensitive recognition and invalid-combination rejection. Transient binaries remain self-contained.

RCP grows from 5,370 to 6,053 code/data bytes, with rounded allocation increasing from 5,376 to 6,144 bytes (768 bytes). The per-command display strings are part of that increase. No BIOS/BDOS code, protected-data allocation, CPX descriptor, or subsystem version is changed. RCP remains reclaimable with the command environment.

Current transient RCP-derived binaries retain their existing complete-package source model; each grows 898 bytes, including resident dispatch strings and the transient identity table. DIR.COM is 8,483 bytes and COPY.COM is 11,238 bytes. Later dead-code elimination is separate from the reporting contract.

## Evidence

- `tools/test_utility_versions.py`: 118 assembled-entry checks pass: all 17 transient identities, all nine resident identities, mixed-form rejection, and register-preserving, service-free ordinary parser fall-through.
- Live z80pack: all 17 transient and nine resident identities pass, plus invalid `/VER /B` rejection and ordinary DIR after version requests. Transcript: `/private/tmp/utility-versions-z80pack-20261010/session.txt`.
- Live Model 4/trs80gp: eight resident/transient reporting and mixed-form rejection cases pass. Screens retained in `/private/tmp/utility-versions-model4-20261010`.
- Native ZSM4/LINK and cross builds: RCP.CPX and all six RCP-derived transient outputs are byte-identical.
- Ordinary COPY filespec/options, destination mapping/conflicts, and allocation/decimal reporting regressions pass.
- DIR option reset/failure atomicity (27 valid, 38 invalid), rendered columns (176 cases), and allocation metrics (450 cases) pass.

The existing `tools/test_subsystem_versions.py` stops because it still requires README to say BetterCP/M 0.3. README had already been changed to 1.0 development before this increment; this obsolete expectation is not evidence of a utility-version failure and was not broadened into a subsystem-release revision here.


## 2026-10-16 stack regression

The shared recognizer's character comparison no longer pushes HL as temporary
storage. XOR plus a DFh mask gives the same case-insensitive `/ver` comparison,
reducing code by four bytes and peak nested stack use by two bytes. This matters
for utilities which check their identity before establishing a private stack.
`test_version_stack.py` exhausts all 256 byte values in all four token positions
and requires a 24-byte maximum including the transient return frame. Existing
166 identity, dispatch and fall-through checks pass. All utility build counters
advance because their linked copy of this common code changes.

## 2026-12-14 shared query stack on 1.x

The version recognizer and the help recognizer generated from it now skip
a failed word from the first unmatched byte. A matched prefix cannot contain
a space or tab. The scanner can therefore discard that prefix without saving
BC and HL at the start of every word. When the span ends within a prefix,
the scanner returns immediately. An exact query still ignores other words,
and help takes precedence over version.

Compared with `14c364fa`, each scanner shrank by nine bytes. The resident
RCP image went from 8,213 to 8,195 bytes and still occupies 8,448 bytes
when loaded. The change uses no additional RAM. The shared source changes
linked utility artifacts. Compare the rebuilt artifacts during component
revision assignment before release. This development change assigns no
versions or revisions.

| Path | Previous peak | New peak | Free out of 32 bytes |
| --- | ---: | ---: | ---: |
| Continue into the command | 24 | 20 | 12 |
| Print help or version through BDOS 9 | 24 | 22 | 10 |

Run `python3 -B tools/test_version_stack.py` to assemble the generated STAT
entry wrapper. It measures pushes from the transient return frame through
the intercepted BDOS call. The test checks 2,860 tails, including every byte
at each position of `/H`, `/HELP` and `/VER`, truncated prefixes, delimiters,
mixed queries and 127-byte tails. It checks exact output, the page-zero
contents, reads past the tail, caller registers and the return or warm-boot
path. The two limits apply to this wrapper. Other callers have their own
stack frames.

Protected cpmsim reproduced the 20-byte peak on the normal ROM boot test
across all three PDS profiles on 332 and 692 KiB media. On separate cold
boots of the 332 KiB image, `STAT /VER` and `STAT /HELP` each peaked at
22 bytes. A mixed run of resident DIR queries, STAT, CPX and RSX queries,
`CPX UNLOAD RCP` and transient DIR queries also peaked at 22 bytes.
Guest output matched the baseline in all three query sessions.

The utility identity and finalization suites, relocated resident tests,
codec and FDB tests and the BYE, CONFIG, DDT, DLINK and NOAH checks passed.
The complete Model 4 image built. Live Model 4 command tests remain
unverified because macOS denied emulator registration before boot.
Recheck generated help and version handlers, resident dispatch and stack
bounds when integrating this shared source into another branch.
