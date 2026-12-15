# BetterCP/M Project Backlog

Status: Living project backlog  
Updated: 2026-09-27

This document records substantial unfinished work. Detailed behavioral
requirements remain authoritative in the architecture, engineering
specifications, compatibility ledger, and programmers' guides. Completed
bring-up history is kept in those documents rather than repeated here.

The authoritative ordering of design and implementation work is the
[BetterCP/M 1.0 roadmap](docs/releases/1.0-ROADMAP.md). This backlog supplies
the detailed tasks but does not replace or reorder that roadmap.

For post-1.0 proposals and backlog triage, use the [BetterCP/M vision and
post-1.0 direction](docs/architecture/32%20BetterCPM%20Vision%20and%20Post-1.0%20Direction.md)
as a guide; backlog inclusion alone does not make a candidate a commitment.


Architecture is frozen through Stage 8. The implementation program is now the
current critical path. Items below that implement a frozen contract are engineering
tasks, not unresolved architecture; historical or deferred designs do not
become 1.0 requirements by appearing in this backlog.

## 1.01 release corrections

The locked 1.0 packages remain unchanged; only showstoppers warrant reopening
that lock. The [release disposition](docs/engineering/UI-Conformance-Matrix.md#release-disposition-and-101-scope)
records the accepted command UI, DIR and XSUB limitations.

- [x] Correct FDB.COM's main-menu presentation to Engineering Specification 209:
  version heading, grouped bracketed letter choices and the bracketed choice
  prompt, preserving the documented commands and exit behavior. The compact
  menu remains an accepted 1.0 limitation. The [revision 003 candidate and
  qualification evidence](docs/engineering/FDB-Main-Menu-Correction.md) are
  merged in PR #635 with cpmsim/Model 4 qualification. See the
  [FDB erratum](docs/releases/1.0-ERRATA.md#fdb-main-menu-presentation).

- [x] Correct transient DIR lowercase filespecs (`:DIR *.com`), preserving
  the original tail and existing selection/output behavior. See the
  [revision 015 candidate and qualification](docs/engineering/DIR-Lowercase-Filespec-Correction.md);
  merged in PR #637 with cpmsim/Model 4 qualification.

- [x] **1.01: ANSI host terminal-size handling.** The approved cpmsim-only
  [launch guard and validation](docs/engineering/CPMSIM-Terminal-Size-Guard.md)
  refuse launch below 80x24 and explain resizing/retry; merged in PR #639. Live resizing and smaller-screen support are not added.
  The locked 1.0 minimum/workaround remains in the
  [terminal-size erratum](docs/releases/1.0-ERRATA.md#ansi-host-terminal-size).

## 1.1 design priorities

- [x] **Move portable terminal capabilities (TCAP) into early system-wide
  design.** Settle how utilities obtain usable geometry and request display
  operations before fixing new capability-dependent behavior in TYPE, TED
  and HELP. Deliver a reviewable contract against the current monitor,
  SCRN and SCX interfaces. Use the [1.1 engineering specification](docs/engineering/1.1-ENGINEERING-SPECIFICATION.md#portable-terminal-capabilities-tcap)
  for sequencing and the [terminal design agenda](docs/engineering/POST-1.0-TERMINAL-ARCHITECTURE-OUTLINE.md#early-11-design-work)
  for the three consumer cases.
  The original [TCAP 1.0 design](docs/engineering/TCAP-Public-ABI.md)
  was abandoned without release. The [TCAP 2.0 direct interface](docs/engineering/TCAP-Direct-ABI.md)
  and its [cross-platform engineering qualification](docs/engineering/TCAP-Direct-Integration-Results.md)
  superseded it in PR #664. The maintainer explicitly included TCAP 2.0
  in the [frozen 1.1 release scope](docs/releases/1.1-SCOPE-AND-ACCEPTANCE.md)
  on 8 November 2026. Final release-media installation, hashes, and
  acceptance remain pending. TYPE/TED migration, HELP delivery and additional
  personalities remain deferred.

## Immediate priorities


- [x] Implement the frozen 176-183 production selector migration, move proof
  services to 198/199, and provide the 200/201 unhandled fallback and
  `P2DOS.RSX` frontend.
- [x] Make true cold boot initialize an empty HISTORY v1 PDS object
  unconditionally while preserving valid history across WBOOT/reconstruction.
- [x] Reject unknown metadata-v1 BRSX record types without changing the live
  profile.
- [ ] Implement the frozen startup-command lifecycle; retain DUP's remaining
  backend-capability and integration work. The production FDB compiler/reader,
  107-definition migration, native CONFIG/DUP transition, dead text-reader
  removal and release-media cleanup are complete in Engineering Specifications
  183 through 192. Engineering Specification 193 fixes the remaining Step 5
  checklist: saved/startup representation, CONFIG controls and save scopes,
  once-only cold dispatch and recovery, DUP capability closure, and clean native
  install plus two-platform qualification.
- [ ] Complete TIME.COM SET, then qualify both read-only providers and
  `P2DOS.RSX` against the migrated production selectors.
- [x] Implement and qualify the BetterCP/M ROM/RAM split and protected XIP image.
  The measured writable-object baseline, including the executable three-byte
  RAM gateway, is now machine checked by `metadata/rom-ram-ownership.tsv` and
  Engineering Specifications 159–160. Engineering Specification 161 assigns
  the initial z80pack RAM map and derives a `DF00h` protection boundary.
  Engineering Specification 162 generates and verifies its RAM initialization
  template, and Engineering Specification 163 executes the bounded cold
  initializer in isolation. Engineering Specification 164 proves the complete
  immutable packing budget without claiming executable relocation. Engineering
  Specifications 165–166 inventory and apply all resident address references,
  producing an address-complete executable artifact. Engineering Specification
  167 connects the ROM cold entry, relocated reloader and ROM-profile system
  disk and boots them through transient execution under cpmsim. Engineering
  Specification 168 relocates the reconstructed CCP's 63 external layout
  references and qualifies the complete path under locked `DF00h` CPU/DMA write
  protection. Engineering Specification 169 measures the three retained stacks
  during protected cold/warm execution and preserves at least 14 bytes of
  reserve in each. Engineering Specification 170 proves the retained workspace
  lifetimes. Engineering Specification 171 relocates all 18 file-backed RSX
  transaction artifacts, accounts for their 704 address words, and qualifies
  dynamic load/list/unload with 53 KiB TPA recovery under protection.

- [ ] Enforce at least 53 KiB usable TPA in the default 1.0 configuration as a
  continuous build and qualification gate. Apply it after each remaining PDS,
  disk-state, CONFIG, clock, RSX, CPX and CCP integration;
  do not defer aggregate memory accounting until release qualification.
- [ ] When resuming CONFIG.COM, implement the agreed active/startup settings
  separation, configurable cold-boot drive capacity, and two H save scopes.
  See [CONFIG startup decisions](docs/engineering/CONFIG-STARTUP-SETTINGS-DECISIONS.md).

The first release milestone is engineering and compatibility qualification of
BIOS, BDOS and their accompanying structures. Freeze that core baseline before
finalizing the CCP and later distribution milestones. See
[1.0 milestone scope](docs/releases/1.0-SCOPE-DRAFT.md#milestone-1-qualify-and-finalize-the-system-core).
The older task inventory below is not a requirement to finish every higher-level
feature before qualifying the core.

- [ ] Resume BIOSTEST where physical testing stopped and reconcile every
  catalog entry against the current system image.
- [ ] Rerun ENTRYTST, BDOSTEST, FILETEST, RANDTEST, DIRTEST, CPUTEST, and
  BIOSTEST after the later memory, CCP, CPX, RSX, and command changes.
- [ ] Record every result as pass, failure, observation, provider-dependent,
  optional, or out of scope; leave no silent omissions.
- [x] Inventory functions 13 through 40 against a single set of universal
  drive, FCB, directory, extent, allocation, transfer, and recovery services.
- [x] Replace the separate dispatcher/filesystem implementation with the
  unified BDOS specified by Engineering Specification 123; require no more
  than 3.5K for functions 0 through 40 before switching the system build.
  Integrated at 3,373 bytes with 211 bytes free; extension and BIOS support
  are separately accounted in Engineering Specification 125. Full physical
  compliance regression remains the separate task above.
- [x] Pack the protected layout and verify that transients can overwrite the
  recovered memory without losing BDOS, RSXs, or WBOOT reconstruction.
- [x] Measure and publish the memory cost of the core, buffers, persistent
  DATA, installed RSXs, CPXs, and CCP.

## Command environment and RCP.CPX

Agreed 1.0 boundary: the stock CCP contains only GET, JUMP, PEEK/P, POKE, GO and
SAVE as built-in commands. RCP.CPX supplies DIR, ERA, TYPE, REN, USER, CLS, VER,
COPY and MOVE. The contracts are fixed in `docs/architecture/16 Resident Command
Set.txt`; the first implementation and focused command tests are complete.
Full SUBMIT/XSUB compatibility is required; further flow-control functionality
is supplied through loadable CPXs rather than added to the core CCP.

- [x] Move SAVE from RCP.CPX into the stock CCP and qualify memory-image
  preservation; it must work without loading RCP.CPX or a transient.
- [x] Specify and qualify the six core commands and remove transitional
  standard-command copies after RCP.CPX qualification.
- [x] Qualify full SUBMIT/XSUB compatibility with original command files and
  submitted-input workflows, including error/abort and warm-boot behavior.

- [x] Add stock `USER` behavior to `RCP.CPX`. Engineering Specification 177
  removes the transitional core fallback after qualifying both RCP and
  transient paths.
- [x] Complete the RCP command inventory `DIR`, `ERA`, `REN`, `TYPE`, `USER`,
  plus the BetterCP/M extensions `CLS`, `VER`, `COPY`, and `MOVE`.
- [x] Supply matching transient `DIR.COM`, `ERA.COM`, `REN.COM`, `TYPE.COM`,
  `USER.COM`, `CLS.COM`, `VER.COM`, `COPY.COM`, and `MOVE.COM` fallbacks. They must reproduce the
  corresponding RCP.CPX behavior and must not acquire a divergent
  transient-only feature set.
- [x] Keep `SAVE` resident-only: a transient `SAVE.COM` would overwrite the
  TPA contents that it is supposed to save.
- [x] Remove the transitional command copies from the core CCP after verifying
  the CPX implementations and applicable transient fallbacks. Engineering
  Specifications 175 through 178 record the bounded removal increments.
- [x] Remove transitional core `VER` now that identical RCP.CPX and `VER.COM`
  implementations are verified.
- [x] Provide transient-only `WARM.COM` for scripts and testing. Interactive
  users retain canonical, disk-independent `Ctrl-C` warm boot; `WARM` does not
  belong in RCP.CPX. Engineering Specification 176 removes the transitional
  core fallback, so unqualified `WARM` now follows ordinary transient lookup.
- [x] Finalize RCP.CPX by removing SAVE after its CCP migration, renaming CLR to
  CLS, and adding COPY and MOVE with both source/destination and `dest:=source`
  syntax.

### Later 1.x named-directory and command extensions

- [ ] Implement the later-1.x canonical named-directory map in NDR.RSX-owned
  protected state. Names resolve to drive/user pairs, and all clients share one
  resolution interface with no independent authoritative maps. Define its
  bounded storage and lifecycle in that later feature; it does not occupy the
  frozen 1.0 PDS or reopen the 1.0 core boundary. Persistence across power-off
  remains a separate save/load decision.
- [ ] Add transient `NDR.COM` to manage the live map and load/save disk-backed
  sets such as `DEVLPMNT.NDR` and `GAMES.NDR`. A future optional `NDR.CPX` may
  expose the same `ND` command forms. Both must call the common protected
  resolver; these files are backing sets, not the live lookup database. Follow
  `docs/architecture/17 Named Directory Register.txt`.
- [ ] Finish common named-DU resolution and use it consistently for command
  lookup, RCP commands, transient utilities, and module loading.
- [x] Implement the bounded numeric 1.1 command PATH and A0:PATH recovery.
  [Design and qualification](docs/engineering/Numeric-PATH-1.1.md).
- [ ] Repeat PATH qualification on the integrated 1.1 release images.
- [ ] Later, accept NDR names when configuring PATH, resolving each name via
  NDR.RSX to a fixed DU at set time.
- [ ] Add a low-priority customizable prompt facility. Supported prompt fields
  should include the current drive/user (`DU:`), named directory, and current
  date/time while preserving a compact CP/M-style default.

### Multiple-command-line (MCL) support

- [ ] **Post-1.0 investigation.** Assess ZCPR3-style sequential command lines
  at the CCP prompt. For example, in `A0>ASM HELLO;LOAD HELLO;HELLO`,
  each command must run in order even if its predecessor overwrites the full
  TPA and returns through WBOOT. MCL must be useful with no scripting language
  installed.
  - Determine where the CCP splits the line and how each command follows
    normal core, CPX and transient dispatch. Preserve existing command tails,
    including the literal semicolon in `SEARCH "A;B" *.TXT`.
  - Evaluate bounded storage for pending commands against the
    [completed-command queue design](specifications/COMMAND-INPUT-SYSTEM.md#line-editing-and-completed-commands).
    A PDS queue would require a later allocation. The [1.0 PDS](docs/architecture/29%20Bounded%201.0%20PDS.txt)
    reserves all 192 bytes for history. Measure protected bytes and the effect
    on the default 53 KiB TPA.
  - Specify what happens to the remainder on an unknown command, load failure
    or operator abort. Check ordering with SUBMIT's `A0:$$$.SUB` queue and
    XSUB so that `BATCHIO.RSX` cannot consume a pending command as program input.

### Enhanced command automation and scripting

- [ ] **Flow-control subsystem: later candidate, likely BetterCP/M 1.4.** Record
  scope and syntax as investigation, not approved design or promised delivery.
  Follow the [roadmap entry](docs/releases/1.0-ROADMAP.md#later-1x-candidates)
  and [investigation agenda](specifications/BATCH-FLOW-CONTROL.md#later-flow-control-investigation-14-candidate).
  Extend the existing scripting investigation below; preserve loadable CPX
  flow logic, shipped SUBMIT/XSUB compatibility and BATCHIO input behavior.
  Keep MCL independently useful for sequential commands without scripting.

- [ ] **Post-1.0 investigation.** Compare Z-System and ZEX automation with the
  [proposed SUBMIT.CPX and FLOW.CPX design](specifications/BATCH-FLOW-CONTROL.md#modules).
  Evaluate conditional execution (including `IF...THEN` alongside the proposed
  `IF`/`ELSE`/`ENDIF`), `GOTO`, variables, loops, nested scripts and
  command-completion status. Specify how a script handles a legacy `.COM`
  that supplies no status. The CPX handled/declined flag answers only whether
  a CPX accepted a command.
  - Evaluate a division in which the CCP sequences commands, loadable CPXs
    supply flow logic, and RSXs provide services that must remain active during
    a transient, such as console-input interception. Review CCP dispatch, the
    [CPX and RSX interfaces](#cpx-and-rsx-production-interfaces) and the
    [qualified SUBMIT/XSUB and BATCHIO paths](docs/engineering/129%20Stock-Compatible%20SUBMIT%20and%20XSUB.md)
    before recommending changes. Preserve CP/M 2.2 batch and program-input behavior.
  - Could a transient interpreter save its script position, parameters,
    variables, loop and nesting state, and last command status, then reload and
    resume after another `.COM` runs? Compare a bounded PDS record with the
    existing disk-backed continuation. Account for WBOOT, nesting and abort
    without retaining pointers into reclaimed memory. The [PDS ownership rules](docs/architecture/18%20Persistent%20Data%20Segment.txt)
    normally place optional feature state in its RSX. Identify which state
    must outlive its module and whether [later 1.x PDS generalization](#later-1x-pds-generalization)
    could support it.

### 1.0 bounded history and PDS

The packed, multi-command history buffer in the PDS is implemented, as are
Up/Down recall and warm-boot persistence. Stage 5 freezes the existing 192-byte
region, including 182 bytes of command records, as the complete 1.0 inventory.
It requires regression coverage during the full compatibility rerun, not a
general allocator.

- [x] Freeze the versioned PDS descriptor and fixed 1.0 inventory, publish
  ownership and reset behavior, and preserve the 53 KiB TPA floor. See
  Architecture Specifications 18 and 29 and Engineering Specification 152.
- [x] Make cold boot unconditionally initialize an empty version-1 history
  object; warm boot and command-environment reconstruction continue to preserve
  a valid object. The focused lifecycle regression distinguishes the two paths.

### Later 1.x PDS generalization

- [ ] Make the cold-boot PDS size configurable while preserving 53 KiB in the
  default profile. Saving this setting must be independent of saving drive
  formats. Runtime contraction always waits for cold boot.
- [ ] Generalize resident-layout reconstruction and module-state contracts for
  RSX load/unload, compaction, and controlled runtime PDS expansion. Keep
  complex preparation in transient code, preserve only
  declared state, enforce the minimum-TPA policy, and never shrink the physical
  high-water boundary before cold boot.

## Candidate CP/M transient utility inventory

This list is input to the final 1.0 utility-selection decision, not the release
contract. A selected requirement may be satisfied by a suitably licensed,
redistributable existing utility; an unchecked item does not by itself block
1.0.

- [ ] Implement `PIP.COM`.
- [x] Reject COPY/MOVE exact filespec truncation (2026-10-08). Shared CPX
  and transient code validates 8.3 field lengths and malformed exact operands
  before file operations. Native cpmsim tests prove invalid commands preserve
  all media; CPX tests have COPY.COM absent and transient tests unload RCP.
  Code grows 80 bytes; rounded RCP allocation grows one 256-byte page.
  See `docs/engineering/COPY Utility.md` for the audit and remaining work.
- [x] Add COPY destination DU shorthand (2026-10-08). Exact sources keep
  their filenames when copied to a drive/user alone. Native CPX/transient
  transfers preserve payload and R/O/SYS/ARC; self-copy, existing destination,
  missing source name and invalid user rejections preserve disks. Shared code
  grows 26 bytes with no additional rounded allocation; BIOS/BDOS unchanged.
- [x] Add common COPY source wildcard/multiple-file support (2026-10-08).
  CPX/transient tests on EXM=0 and EXM=1 formats preserve multi-extent payload,
  attributes, source/unrelated metadata and caller DU. Mid-batch collisions
  stop without replacing existing files. Fix the exposed grouped-extent
  activation defect within the unchanged 3,555-byte BDOS allocation.
  Shared RCP grows 431 bytes; rounded allocation grows one 256-byte page.
- [x] Add explicit COPY overwrite control (2026-10-08). A trailing `/O`
  replaces writable targets in both grammars and wildcard batches, preserving
  source attributes and removing old tails. Read-only/self-copy/missing-source
  and malformed-option cases preserve media; `/O` does not override R/O.
  Replacement is not transactional. CPX/transient native qualification and
  two-format wildcard regressions pass. RCP grows 149 bytes; rounded allocation
  grows one 256-byte page; BIOS/BDOS unchanged.
- [x] Complete final two-platform common COPY qualification (2026-10-08).
  Model 4 CPX/transient wildcard batches, overwrite, eight attribute masks,
  user 31, rejection preservation and full-directory/full-allocation cleanup
  pass. Final cpmsim filespec/DU regressions and matching two-format wildcard
  and overwrite evidence pass. Preserve the indexed evidence bundle; revisit
  the handoff contract separately. No further production code change required.

- [ ] Implement the consolidated COPY target contract incrementally. First
  change COPY assignment syntax to plain `=` and qualify both common forms.
  Add the agreed direct handoff and protected RCP policy lifecycle without
  BDOS growth; then transient positional destination substitution, collision
  handling, `/S`, `/V`, reporting and Ctrl-C cleanup. Resolve the pending
  noninteractive and batch-safety decisions before their implementation. See
  `docs/engineering/COPY Specification.md`; PR #164 qualifies the earlier
  common implementation, not these additions.

- [x] Implement and qualify `STAT.COM` (2026-10-08). Agreed stock command
  families, numeric DU and inverse queries pass the targeted two-platform
  campaign. Final MEM correction passes on both targets; size remains 5,912
  bytes. Preserve the indexed qualification bundle for release assembly.
  See `docs/engineering/128 STAT Utility.md`. BIOS IOBYTE routing and full
  system conformance remain separate release requirements.
- [x] Include final STAT edge-case coverage (2026-10-08): empty disk/no wildcard matches;
  nonzero-user restoration after success and errors; full directory and
  insufficient summary workspace with explicit, non-corrupting failure; MEM
  with resident RSXs and invalid/unavailable metadata; native malformed DU
  and trailing operands. Reuse existing targeted evidence where sufficient.
- [x] Add STAT inverse device-target queries (2026-10-08). Standard targets
  report every matching logical device or `not assigned`, using the existing
  IOBYTE name tables without changing mappings. Unknown targets and extra
  operands are rejected; assignment and numeric DU syntax remain intact.
  Executed-code checks cover all 256 IOBYTE decodes and shared/unused targets;
  native cpmsim query and existing file/drive campaigns pass. STAT.COM grows
  from 5,646 to 5,912 bytes; resident OS size is unchanged. Model 4 parity is
  retained in the final qualification work.
- [x] Qualify STAT wildcard attributes on private cpmsim media (2026-10-08).
  R/O, R/W, SYS and DIR update every matching physical extent. Whole-image
  comparisons permit only the expected directory attribute-bit changes:
  ARC, payload, extent/allocation metadata, a nonmatching multi-extent file
  and the same filename in user 3 remain unchanged. Read-only disk rejection
  reports both selected files and leaves the entire image unchanged. Preserve
  binaries, images, transcripts and hashes through the test's --report output.
  No production code correction was required.
- [x] Qualify native STAT large-directory/800K reporting (2026-10-08).
  A reverse-created 100-file fixture occupies 105 physical entries on an
  MM 800K disk. Complete sorted output and exact one/two/five-entry totals
  pass through native BDOS. All DPB fields and independently counted 512K
  free space match; inspection leaves the whole image unchanged. The test
  retains binaries, private media, transcript and hashes via --report.
- [x] Qualify the STAT device interface on Model 4/trs80gp (2026-10-08).
  Default 95h selectors, multiple assignments, shared/unused inverse targets,
  invalid queries and unchanged mappings/media pass in eight captured commands.
  The harness waits for output and the returned prompt before sending the next
  command; assertions inspect only output following that command's echo.
  Actual BIOS selector routing and the remaining STAT command families still
  require their separate qualification. No production code change was needed.
- [x] Qualify Model 4 STAT file totals and numeric DU (2026-10-08).
  Native 161/513-record files report exact 22K/66K allocation and two/five
  physical entries. Reverse-created wildcard fixtures list once in ascending
  order. Both 3: and A3: locate the user-3 fixture and restore A0:; a subsequent
  unqualified lookup correctly finds no user-0 copy. All six commands return
  to the prompt and leave the entire medium unchanged. Saved report includes
  STAT, media, invocation, decoded captures and hashes. No production fix.
- [ ] Required 1.0 qualification: close the standard CP/M 2.2 IOBYTE routing
  gap on Model 4/trs80gp and z80pack/cpmsim. Audit STAT's advertised assignments
  against actual BIOS behavior; implement and test supported selector routing,
  including BAT: input through RDR: and output through LST:. Document unavailable
  devices and their behavior. Verify cold default 95h, assignment changes, and
  preservation across WBOOT and command-environment reconstruction. Fixed-console
  and unassigned-device leaves do not constitute completed routing qualification.
  This is a compatibility correction before release, not the post-1.0 extensible
  named-endpoint proposal. See roadmap Item 9.

- [x] Correct STAT multi-extent collection and summary addressing (2026-10-07).
  Search now includes all extents; full-width summary offsets prevent wrapping
  after 16 files. Exact checks cover 161-record and 513-record files, 24-file
  listings, EXM=0 two-entry aggregation, and the 64-summary boundary. Collection
  beyond 64 distinct files initially reported an error instead of silently
  truncating; the later dynamic-buffer correction removes that fixed bound.
- [x] Complete assessed STAT VAL: help gap (2026-10-08): all legal device
  selections are printed from the parser tables, with $S logical-size guidance,
  multiple-assignment syntax and BAT: routing semantics. Strict cpmsim help and
  unchanged-assignment checks pass alongside the complete utility campaign.
  Final release qualification remains.
- [x] Remove STAT's fixed 64-file collection limit (2026-10-08). Summary storage
  uses available transient memory above the utility, capped by the selected
  disk's directory capacity. Word-sized counters support directories above 255
  entries. Executed-code checks cover 384 summaries, memory/directory capacity
  bounds, explicit overflow and 257-file sorting with metadata intact; the
  cpmsim utility campaign passes. STAT shrinks from 6,550 to 5,646 bytes.
- [x] Qualify STAT USR: on disposable cpmsim media (2026-10-08). A populated
  disk reports exactly users 0, 3, 15 and 31; an empty disk reports no occupied
  users. The active user is reported correctly and invocation from B3: restores
  B3: after scanning all 32 user areas. No utility code change was required.
- [x] Qualify STAT drive status on disposable cpmsim media (2026-10-08).
  Bare STAT reports the logged drives and their R/W or R/O state; B: reports
  exactly 240K free on a fixture with independently counted allocations.
  B:=R/O sets only B's public R/O-vector bit before WBOOT, and the next
  invocation confirms WBOOT clears it. B:=R/W is rejected. Drive inspection
  from B3: restores B3:. Test-only entry/exit probes expose state within the
  invocation because warm start resets login and temporary R/O vectors.
  No utility or resident OS code change was required.
- [x] Correct STAT filespec/option parsing (2026-10-07): name/extension stars,
  exact $S/$R/O/$R/W/$SYS/$DIR options, full-width names with following options,
  and malformed/trailing operand rejection. Mixed `?*` patterns are accepted;
  consecutive stars collapse to one. Characters following a star run within
  the same field, or stars beyond a full field, produce `Invalid filespec`.
  Instruction-level parser checks and
  cpmsim wildcard/attribute/rejection checks pass; rejected attribute options
  leave the test file R/W. The separate $S reporting correction is recorded below.

- [x] Check STAT attribute-update results (2026-10-07). A returned FFh reports
  failure; valid directory-slot success values remain accepted. Preflight the
  current drive's R/O vector to report rejection before BDOS's abort path.
  Controlled-result execution and disposable cpmsim success/read-only tests pass.

- [x] Correct STAT device assignments (2026-10-07). Matching starts each legal
  value at its table boundary; values require an end/space boundary. Process
  multiple space-separated assignments, reporting malformed later operands.
  PUN: now changes bits 4–5 rather than reader bits 2–3. All 16 legal values and
  unrelated-bit preservation pass instruction-level tests; cpmsim assignment
  lists, invalid values, trailing text and DEV: output pass. Assignments apply
  sequentially: an invalid later operand does not undo earlier valid assignments.
  Actual BIOS selector routing remains the separate open 1.0 requirement.

- [x] Sort STAT file summaries alphabetically by the 7-bit filename/type
  (2026-10-07), moving the complete summary so attributes and totals stay with
  each file. Empty, single, mixed name/type and 64-entry reverse-order checks
  pass; disposable cpmsim media created in reverse order prints ascending names.

- [x] Qualify Model 4 STAT sparse and ordinary $S (2026-10-08). A native
  random-write fixture reports 513 logical records, one recorded record, 2K
  allocated and two physical entries; raw directory checks independently
  confirm recorded data and allocation. The ordinary 161-record case also
  passes. Inspection leaves the whole disk unchanged. Reports preserve the
  fixture creator, STAT, media, captures and hashes. The harness waits for
  output and the returned prompt, then allows keyboard settling before the
  next command. No production code change was required.
- [x] Qualify Model 4 STAT wildcard attributes (2026-10-08). All four options
  update exactly the requested bits in seven selected physical extents.
  Complete logical-media comparisons preserve ARC, other attributes, payload,
  allocation/extent metadata, a nonmatching five-entry file and a matching
  filename in user 3. Read-only rejection reports both files and preserves
  the complete physical DMK image. Tests retain images, captures and hashes;
  no production code correction was required.
- [x] Qualify Model 4 STAT standard drive/DPB/user reports (2026-10-08).
  Five native commands report independently counted 706K free, exact 780K
  SYSTEM DPB fields and populated users 0/3/15. Captures confirm return to A0
  and whole-media preservation. R/O lifecycle, multiple-drive reporting,
  empty-disk enumeration and nonzero-user context remain separate cases.
- [x] Qualify Model 4 STAT R/O lifecycle and multiple-drive reports
  (2026-10-08). A:/B: status and full DPBs match the 780K SYSTEM/800K DATA
  fixtures. B:=R/O yields exactly the B-only public read-only vector; the
  next command after WBOOT reports both drives R/W. B:=R/W is rejected.
  Complete physical media remain unchanged. Test-only wrappers and retained
  captures preserve evidence; no production code change was required.
- [x] Qualify Model 4 STAT empty media and B3 restoration (2026-10-08).
  Nine native cases cover empty user enumeration, no wildcard matches,
  successful/missing cross-DU file lookup, selected-drive DPB reporting,
  out-of-range DU users, extra operands and invalid wildcard syntax. Every
  case returns to B3 and preserves both complete disk images. No production
  code correction was required; retained captures pass final assertions.
- [x] Qualify Model 4 STAT VAL/MEM and resource edge cases (2026-10-08).
  Complete maps with and without a loaded RSX cover all 64K without overlap
  or gaps; missing/invalid/version-mismatched metadata is rejected. Correct
  STAT's loaded-RSX range to include the inactive original gateway's three
  reserved bytes, without changing utility size or resident OS code.
  Summary overflow guards pass at 0/1/100/128/384 slots. A full 128-entry
  native directory completes; forced workspace failure rejects an attribute
  request before mutation. Native cpmsim MEM load/unload and metadata parity
  now pass, with unchanged media; evidence is consolidated in a hashed bundle.
- [x] Report distinct STAT $S logical size (2026-10-08) through BDOS Function
  35's full three-byte result. Native random write to record 512 reports logical
  size 513, recorded total 1, allocation 2K, and two physical entries (the empty
  Make entry plus the random-write entry). Ordinary 161-record reporting and
  24-bit formatting boundaries pass. Size lookup failure displays unavailable.
  STAT runtime assertions now fail explicitly on every missing required output;
  the complete file/parser/attribute/device/sorting campaign passes that guard.

- [x] Complete STAT DSK: reporting (2026-10-08): record/KiB capacity,
  directory and checked-directory entries, records per extent/allocation block,
  normalized records per track, reserved tracks, allocation blocks and free space.
  Unqualified DSK: snapshots logged-in drives; drive-qualified DSK: reports only
  that drive. Native 332K DPB fields, one/two logged-drive cases and return to B3:
  after inspecting A: pass. Capacity arithmetic also passes 800K and word-carry
  boundary probes. Warm start resets the login vector, so merely accessing B:
  in a previous invocation does not include it in a later all-drive report.

- [ ] Implement Noah’s ARK (`NOAH.COM` with `NOAH.OVL`) for the
  Utilities Disk. The [consolidated specification](docs/engineering/NOAH%20Specification.md)
  records settled commands, LBR deleted-data preservation, safe staged updates,
  standalone SQ/CR/EXPAND and reusable format/codec libraries. From-scratch LBR
  rebuilds copy active members only; ordinary updates preserve deleted material.
  LBR LIST/TEST and staged extraction now include shared archive selectors,
  member filters, frozen batches and shared overwrite/protection prompts; see
  [scope and checks](docs/engineering/NOAH%20Selectors%20and%20Overwrite.md).
  Retry/Skip/Abort recovery UI, /Q, codecs, ARK, archive updates and overlays remain.
  It is not on the Utilities Disk yet. Behavioral decisions are settled.
  Satisfy the documented API, provenance, memory and
  qualification gates; do not equate a finished behavioral spec with implemented
  code. ZIP and `/LZ` are future additions. Separate SQ/USQ-style commands or
  SUBMIT wrappers remain optional future conveniences, not initial requirements.
- [x] Implement `DUMP.COM` against the [initial DRI-compatible specification](docs/engineering/DUMP%20Specification.md): native Z80/ZSM4, ordinary drive-qualified input and `/VER`; enhancements deferred until the clone baseline is established.
- [ ] Complete review of the enhanced DUMP viewer proposal before implementation.
  Keep the finalized implied-corner `/VER` display. Defer command-line `/FIND=`;
  retain interactive `F` in the viewer design and revisit command-line search
  only for a concrete invocation/SUBMIT use case with defined result behavior.
  See the [settled review decisions](docs/engineering/DUMP%20Specification.md#15-remaining-review-details).
- [x] Implement `SUBMIT.COM`.
- [x] Implement `XSUB.COM`.
- [ ] Implement `ED.COM`.
- [ ] Implement `ASM.COM`.
- [ ] Implement `LOAD.COM`.
- [x] Implement `DDT.COM`, the selected Utilities Disk debugger. Preserve the
  exact historical reproduction and DRI debugger command language; use shared
  line input in the separate BetterCP/M adaptation. Native/cross assembly,
  cpmsim debugger and Model 4 display/physical-keyboard qualification pass.
  See [DDT specification](docs/engineering/DDT%20Specification.md) and
  [Model 4 qualification](docs/engineering/DDT%20Model%204%20Qualification.md).
- [ ] Implement a BetterCP/M `MOVCPM.COM` equivalent for supported memory and
  resident-system configurations.
- [x] Implement `SYSGEN.COM` installation of the running A: system on a
  compatible prepared target, with record-by-record readback, file-area
  preservation and a cold-boot acceptance test. Image retrieval remains a
  possible later extension rather than an alpha installation requirement.
- [ ] Specify and compare each replacement against reference CP/M behavior;
  matching names alone do not establish compatibility.

Existing freely redistributable community utilities may be included in the
distribution when useful. BetterCP/M need not create another enhanced
directory utility unless it provides genuine additional value.

## CPX and RSX production interfaces

- [x] Replace the proof `BCX1` CPX carrier with the versioned, documented
  `BCPX` v1 format while retaining native CP/M ZSM4 assembly of module code.
- [x] Replace the proof `BRX1` RSX carrier with a versioned, documented module
  format practical to build under native CP/M with ZSM4.
- [x] Inventory the private BDOS namespace: assign production Functions
  176-183, leave 184-196 available, reserve 197, use 198/199 for non-public
  tests, and preserve historical P2DOS 200/201 for `P2DOS.RSX` under
  `docs/architecture/25 Extended BDOS Namespace.txt`.
- [x] Migrate the registered production services from provisional Functions
  200 and 202-209 to 176-183, remove HELLO/ECHO proof selectors 201/203 from
  the released namespace, and rebuild every in-tree client. The replacement
  CPX call uses a versioned, name-based request block and enumerates active
  names without compiling module identities into `CPX.COM` or BDOS.
- [ ] Implement and qualify the frozen CPX initialization, shutdown, metadata,
  command enumeration, configured ordering, recursion, abort, and capability-
  discovery rules.
- [x] Remove BASIC/HELLO-specific knowledge from the CPX manager and support
  arbitrary valid CPX files.
- [ ] Implement and qualify the frozen RSX dispatch, chaining, bypass, initialization, shutdown,
  error, and reentrancy ABI.
- [x] Support arbitrary valid RSX files rather than only the HELLO proof,
  including ordered enumeration and removal from a multi-module chain.
- [ ] Make extension reconfiguration transactional, with validation,
  rollback, and a recovery configuration that boots without optional modules.
- [ ] Define optional state export/import without preserving stale pointers.
- [ ] Preserve explicit CPX and RSX profile order and reject duplicate callable-
  service providers before publication. Retain the former configuration after
  any failed prospective validation.
- [ ] Keep the RSX/CPX Programmer's Guide synchronized with every stabilized
  interface before promising third-party binary compatibility.
- [x] Keep the qualified CP/M-compatible SUBMIT/XSUB and `BATCHIO.RSX` path as
  the 1.0 batch facility. Treat `SUBMIT.CPX`, `FLOW.CPX`, and the extended
  language in `specifications/BATCH-FLOW-CONTROL.md` as later 1.x work. See the
  [command automation investigation](#enhanced-command-automation-and-scripting).
- [ ] After 1.0, implement the persistent command-input system specified in
  `specifications/COMMAND-INPUT-SYSTEM.md`: expand the one-byte output-time
  pending key into a BDOS type-ahead ring, add a completed-command queue, and
  integrate multiple commands, history, batch sources, and scripted input
  without conflating their distinct state. See the
  [MCL investigation](#multiple-command-line-mcl-support) for single-line parsing and continuation.
- [ ] Maybe: on platforms with bank-switched memory, provide a `BANKMEM.RSX`
  exposing portable extended-BDOS query, allocation, and inter-bank transfer
  services over a small hardware-specific BIOS/HAL interface. This is an
  optional-module possibility, not a requirement for ordinary 64K targets.

## Post-1.0 Developer Platform

- [ ] **Pluggable scripting languages — exploratory post-1.0 investigation.**
  Could a third party provide a language such as REXX using documented
  BetterCP/M interfaces? Compare a complete resident interpreter, a transient
  interpreter using shared services, and a hybrid with a language-specific
  helper such as `REXX.RSX`. For each, identify who preserves execution state
  across external commands, which interfaces a third-party author needs, and
  the resident bytes and TPA cost with and without the language loaded.
  Assess CP/M 2.2 compatibility and whether existing CPX, RSX and PDS
  mechanisms suffice. Justify any resident growth against a measured need.
  [Command automation](#enhanced-command-automation-and-scripting) supplies
  the use cases. Language, residency and execution model remain open.

- [ ] Apply `docs/architecture/26 Developer Platform Direction.txt` as a
  future-compatibility review when freezing the remaining 1.0 interfaces;
  preserve inexpensive ABI headroom without adding speculative 1.0 machinery.
- [ ] Define a collision-resistant allocation policy for stable,
  experimental, project-local and third-party CPX, RSX and service identities.
- [ ] Investigate supported introspection, demonstrated optional hooks,
  removable tracing/diagnostics, an extension SDK, minimal ABI examples,
  native development tools, and native build/test integration as independent
  later-1.x increments.
- [ ] When a concrete component requires them, design a later carrier/metadata
  revision for declarative extension relationships: dependency identifiers and
  target/version semantics, installation capability requirements, conflicts,
  relative-order declarations, graph/cycle validation, and cross-CPX/RSX
  behavior. No minor release is assigned, and none of this is a 1.0 requirement.
- [ ] Investigate the
  [unified user-facing module model](docs/engineering/POST-1.0-UNIFIED-MODULE-MODEL.md):
  a common management interface may identify a validated BCPX or BRSX carrier
  and delegate to its existing class-specific manager, while RSX/CPX remains
  the authoritative lifetime distinction. Keep functional roles, service ABIs,
  and optional filename conventions separate. Resolve the historical
  `LOAD.COM` command-name conflict and the current stem-plus-class-extension
  profile format before approving any interface or arbitrary role-oriented
  extension. This is post-1.0 investigation, not a 1.0 implementation task.
- [x] Record Digital Research LINK 1.3 binary identity, pinned z80pack archive
  extraction, compatibility-suite equality and retained CP/M redistribution
  permission in `third_party/dri-link/provenance.json`. ZSM4 4.7 is pinned
  with complete corresponding source and GPL terms in `third_party/zsm4/`.
  Utilities packaging includes both tools, on-disk notices and source companions;
  see [qualification](docs/engineering/Utilities%20Toolchain%20Qualification.md).

## Configuration, installation, and disk formats

### DUP development order

Complete these stages in order:

1. [x] Finish reliable disk formatting (option A), including validation,
   failure reporting, and verification of the resulting disk images.
2. [x] Implement disk copying (option B) and checking disks for errors (option C),
   sharing the formatter's verification path and restoring temporary destination
   configuration. Continue broader media/platform qualification with formatting.
3. [x] Stabilize CONFIG/DUP, implement CONFIG H to save current A: defaults,
   and provide standalone SYSGEN to install a verified bootable system.
4. [ ] After DUP and CONFIG H are complete, discuss which remaining settings
   belong in a modern CP/M implementation before implementing more CONFIG
   menus. Review MM's settings as a reference: retain useful portable settings,
   identify hardware/driver-specific settings, and consider retiring obsolete
   ones. MM parity means the agreed useful capabilities, not blindly cloning
   every historical setting. Verify implemented behavior against that scope.
5. [ ] Reconsider a disk editor only after that parity work. Physical-sector
   and logical-record views, hex/ASCII display, and explicit edit/write actions
   remain possible later enhancements.

Command-line configuration is a design consideration for scripted setups.
Use the same parameter validation and application routines as the menus, with
unambiguous errors and completion status. Define command syntax, runtime versus
saved settings, and explicit authorization of system-disk writes before treating
the scripting interface as stable; no syntax is committed yet.

Format selection within DUP and the division of format-editing functions
between CONFIG and DUP remain design considerations for the formatting work.

- [ ] Implement BetterCP/M `CONFIG` with saved RSX and CPX profiles, default
  drive/user state, logical-device assignments, disk-format presets, and
  field-level drive-parameter editing.
- [ ] Persist cold-boot defaults separately from the active runtime RSX chain
  and active CPX reconstruction table.
- [ ] Generalize the table-driven BIOS from the current Montezuma Micro 790K
  development carrier to multiple formats and mixed configured drives.
- [ ] Provide system-disk, data-disk, DSDD, DSHD, 80-track, and other useful
  native presets where supported by the platform.
- [ ] Evaluate a semi-automatic cpmtools `diskdefs` import against the first
  [post-1.0 disk-format qualification candidates](#post-10-cpmtools-disk-format-qualification).
  Record which fields the importer can derive and which require independent evidence.
- [ ] Convert useful Montezuma Micro definitions missing from cpmtools back
  into cpmtools-compatible definitions where possible.
- [ ] Implement platform-aware formatting, verification, and error reporting.
- [ ] Revisit automatic disk-change detection without requiring `Ctrl-C`,
  using safe checks appropriate to each controller.
- [ ] Complete bounded retry, timeout, recovery, and crash-consistency policy
  for physical and filesystem writes.
- [x] Select the existing California Computer Systems 40T DS DD 332K format as
  the initial default floppy distribution format. The decision and migration
  gates are specified in `docs/architecture/23 Default Floppy Format.txt`.
  Implementation remains part of the generalized host-image builder and DUP
  formatter work; no private BetterCP/M floppy format was introduced.
- [ ] Decide whether later BetterCP/M-native disk formats need compatible
  timestamp or attribute extensions; the MM 790K format remains a development
  carrier rather than an architectural filesystem commitment.

### Post-1.0 cpmtools disk-format qualification

The 2026-11-04 inventory compared the 146 named definitions in cpmtools 2.24
(139 in 2.23) with the 108 production `DISK.FDB` descriptors at `f433b918`.
It found 22 mappings, 13 entries with conflicting details in an existing
family, 7 possible aliases and 104 entries without an established mapping.
The 104 count includes alternate image views and partitions of the same medium.
See the [pinned diskdefs](https://github.com/johnsonjh/cpmtools/blob/58e11085eb713d54fcf876f7dd7c8243b09af6ca/diskdefs)
and [BetterCP/M catalogue baseline](https://github.com/CPMArchives/BetterCPM/blob/f433b9188dd567be6c918cc7cf80f7f2c73c669a/docs/platform/FORMAT-SUPPORT-1.0.md).

| Priority among the 104 unmapped names | Count | Work |
|---|---:|---|
| P1, qualify | 5 | Amstrad `cpcsys` and `cpcdata` passed cpmsim file interchange and last-block writes on four archived disks. Both are in the [supplemental catalogue](metadata/supplemental/README.md). On Model 4, `cpcsys` passed on both the CPC464 and CPC664 disks through block 170. `cpcdata` passed on CPC6128 disk 3 and the Booster disk through block 179. All four Model 4 images passed. Amstrad `pcw` passed cpmsim original-file and last-block write/read-back checks and is in the supplement. Its [Model 4 guest trial](docs/engineering/evidence/2026-11-06-pcw/README.md) also passed, with the same written image hash as cpmsim. The shared Ampro `amp3`/`amp5` layout has a [vendor-backed candidate and synthetic cpmsim pass](docs/engineering/evidence/2026-11-06-ampro/README.md), including the last allocation block. An independent 80T SS image and Model 4 guest I/O remain required before promotion. |
| P1, investigate | 5 | ATON `trse`/`trsf` and Lifeboat `trs5` [original-media investigation](docs/engineering/evidence/2026-11-06-model2/README.md) established the 11,520-byte mixed-track prefix and OEM DSM 299/607; five host write/read-back trials passed, and one malformed image was retained but rejected. Both ATON diskdefs overstate capacity by 16 KiB. BetterCP/M guest qualification awaits an explicit mixed-track backend; double-sided ATON also exceeds CKS 32. Recover the sector IDs and order for the 8-inch MAX-80 `lobo2`/`lobo3` disks. Existing MAX-80 entries cover 5¼-inch disks. |
| P2, follow up | 15 | Prioritize documented floppy families such as Bondwell 14, Microbee/Dreamdisk, Zenith 8-inch DD and Ampro double-sided. PCW 720K (`cf2dd`) specifies CKS 64, above the current BIOS limit of 32. |
| P3, obtain evidence | 30 | Obtain an original disk or a concrete interchange use for Robotron/SCP/Korvet, Timex, P112 and other OEM variants. |
| Defer | 49 | Revisit hard-sector and GCR media, virtual disks, partitions and exceptional track layouts when their adapter or BIOS support is in scope. |

- [ ] Resolve two P1 conflicts outside the 104. Kaypro IV `kpiv` gives DSM
  196 while `MMF046` gives 195. Check the OEM DPB and final block before
  qualifying writes. Omikron `trsomsssd` has 35 tracks while `MMF063` has 40.
- [ ] For each new supplemental entry, seek a nonempty original disk image online, pin its source and digest, and test preserved files and final-block writes on copies. Record the result per backend and identify any synthetic-only case. Keep the source and compiled supplemental FDB together.
- [ ] Derive candidate allocation and directory parameters from `diskdefs`.
  Cross-check absolute sector IDs and logical order, cylinder/head traversal,
  FM/MFM encoding, inversion, sector sizes, reserved tracks, allocation bounds,
  directory bitmap and CKS against the OEM DPB, controller profile or original
  media. Montezuma Super Data already has FDB entries. Five 1,024-byte sectors
  plus one 512-byte sector give 44 records per track. The uniform cpmtools rows
  would give 48. See the [FDB specification](docs/engineering/DISK-FORMAT-DEFINITION-SPECIFICATION.md).
- [x] For Model II interchange, compare ATON/Lifeboat's 8 × 1,024-byte data
  tracks with the 16 × 512-byte tracks in the fork's `BCM2SS` and `PT2SS`.
  Both yield SPT 64. The fork handles its FM boot track in platform code.
  See the [Model II definitions](https://github.com/a-griff/BetterCPM/blob/e24f4b5859e9d9c5abcb044e1eaafe12d3e72c64/src/platform/trs80m2/M2DISK.FDF).
- [ ] Use independently produced images for qualification. For the first CPC
  pair, verify IDs 41h–49h and OFF 2 on System, C1h–C9h and OFF 0 on Data.
  Compare guest reads of a known file across track and allocation boundaries
  with an independent extraction. Check write-back on a copy, including the
  final allocation block, before claiming write support. Record the platform
  and qualify formatting or boot separately. See the [Amstrad XDPBs](https://seasip.info/Cpm/amsform.html).

## File metadata, attributes, and native clock

- [x] Implement complete CP/M file-attribute handling throughout BDOS,
  directory services, resident commands, transient utilities, and image
  tooling, including read-only, system (`$SYS`), archive, and the filename
  high-bit conventions used to encode them. Preserve and permit inspection or
  change of all three ordinary bits, enforce read-only, and treat archive as
  metadata only. Focused implementation tests pass.
- [ ] Complete final release-candidate qualification of R/O/SYS/ARC inspection,
  change, enforcement, preservation and explicitly claimed host-tool behavior.
- [ ] Complete qualification of the frozen callable `TIME` ABI as the native clock service,
  including `TIME.COM` and the read-only FreHD and z80pack providers. Registry
  lookup now uses Function 182; qualify
  provider replacement, unload, WBOOT, coherent sampling, and SET_UNSUPPORTED.
- [x] Implement and focused-qualify a separate `P2DOS.RSX` frontend which intercepts Functions
  200/201 and calls the native `TIME` service without containing hardware code.
  Verify exact P2DOS success behavior and freeze only the minimal public results
  for success, unavailable, unsupported SET, and operation failure.
- [x] Implement the frozen private BDOS namespace: migrate the registered
  services to 176-183, remove HELLO/ECHO
  proof selectors 201/203 from the released namespace, rebuild every in-tree
  client, provide the 0FFh BDOS fallback for 200/201, and route those selectors
  through the separate `P2DOS.RSX` frontend to the native `TIME` service. Pin exact
  historical success behavior and the remaining public result values before
  implementation.

### Later 1.x date/time and timestamp work

- [ ] Qualify unmodified date/time utilities for the five-family candidate set:
  DateStamper, ZSDOS/ZDDOS, P2DOS, CP/M Plus, and DOS+/Z80DOS. Start with
  DateStamper and ZSDOS/ZDDOS. Cover detection, call/entry conventions, return
  behavior and applicable file timestamp layouts, not only clock reads.
- [ ] Add and qualify a writable clock provider only with defined error,
  validity, rollover, and persistence behavior. Function 201 and TIME.COM's SET
  request already belong to the 1.0 interface; this later task supplies working
  writable hardware/provider support rather than adding the public operation.
- [ ] Scope filesystem timestamps separately from the clock service, including
  persistent/on-disk representation and behavior without a real-time clock.
- [ ] Extend the native directory/filesystem design to store file timestamps
  while retaining the chosen level of cpmtools compatibility and defining
  behavior for legacy disks without timestamp metadata.
- [ ] Propagate date/time and timestamp support through BDOS calls, directory
  operations, file creation/update semantics, CONFIG, disk-image tools,
  cpmtools definitions or extensions, and relevant utilities.
- [ ] Extend `TIME.COM` to inspect or modify file timestamps only when those
  later capabilities have defined on-disk contracts.

## ROMability

- [ ] Inventory every writable resident object by owner, lifetime, cold/warm
  behavior and RAM class (bounded PDS, fixed subsystem state, stack or shared
  workspace). Prove static overlay lifetimes before sharing storage and derive
  the final protected boundary from the completed inventory; do not freeze
  `E300h` as ABI. The source-derived owner inventory, initial z80pack placement,
  `DF00h` boundary, initialization artifacts, immutable packing budget and
  complete 778-word relocation accounting, retained-stack capacity and static
  workspace lifetimes are machine checked; final focused closeout remains.
- [ ] Qualify actual execution in place of BetterCP/M immutable code under
  enforced ROM write protection. Locate every stack, variable, live
  configuration, disk-state object and reconstruction record in RAM, exercise
  cold/warm boot and representative runtime paths, and fail on any attempted ROM
  write. A ROM-to-RAM bootstrap does not satisfy this 1.0 acceptance test.
- [ ] Extend and pin the z80pack/cpmsim qualification runtime so the configured
  BetterCP/M ROM region is genuinely read-only and any attempted write is a
  deterministic test failure. Retain that emulator change with the ROM-profile
  evidence rather than relying on an unprotected memory-map convention.
- [ ] For 1.0 ROMability, consolidate mutable drive definitions and disk
  workspaces into the fixed persistent RAM layout, separate from ROM-resident
  defaults and routines. Preserve DPH pointer interfaces, define cold/warm/reset
  rules, and budget history/named-directory space explicitly. Moving tables
  alone does not reduce their RAM cost.

## Devices and portability

- [ ] Qualify trs80gp/Model 4 and z80pack/cpmsim as the two 1.0 platform
  targets. RomWBW support is staged after 1.0 as described below; it is not a
  1.0 release gate.

- [ ] Complete configurable `CON:`, `RDR:`, `PUN:`, and `LST:` routing and
  `IOBYTE` behavior, including absent-device and timeout rules.
- [ ] Add and test the z80pack/cpmsim platform port.
- [ ] Build per-platform boot loaders, BIOS modules, disk-image builders, and
  installation tests while sharing portable system components where possible.
- [ ] Run compatibility tests on physical hardware when practical.

## Build, distribution, and release readiness

- [ ] Extend the User's Guide troubleshooting material into a source-verified
  BDOS/BIOS error-message reference, inspired by the P&T CP/M manual. For each
  emitted diagnostic, record its exact text, reporting component, meaning,
  likely causes, available responses (only where actually supported), and
  practical recovery steps. Include media/drive/format problems, write
  protection, allocation/directory exhaustion and platform differences. Separate
  displayed messages from error/status codes returned to programs. Supplement
  Appendix F.10's symptom overview rather than duplicate it; verify against the
  release candidate and do not invent or change runtime diagnostics. This is
  documentation work within release stabilization, not a core change.

- [ ] Preserve native CP/M assembly/link builds for all system code and
  require byte-identical cross builds where practical.
- [ ] Produce reproducible source, binary, system, data, test, and recovery
  disk images.
- [ ] Record the license, authorship, version, and redistribution basis of
  every bundled third-party utility.
- [ ] Finish user documentation for installation, commands, configuration,
  disk handling, extensions, recovery, and upgrades.
- [ ] Finish programmer documentation for the BIOS, BDOS, system gateway,
  PDS, CPX ABI, and RSX ABI.
- [ ] Produce a source-verified BetterCP/M 1.0 BIOS/BDOS diagnostics
  reference from the frozen release source. Inventory exact message text and
  error return codes, citing the release commit, source paths and emitting or
  returning routines. Distinguish BIOS hardware status, BDOS printed fatal
  diagnostics, BDOS error codes returned to applications, and utility errors;
  trace translations between layers rather than treating them as equivalent.
  Document each diagnostic's meaning, likely causes, data-integrity risk,
  recovery steps, and platform-specific behavior on Model 4/trs80gp and
  z80pack/cpmsim. Compare with source/manual-verified DRI CP/M 2.2 and
  Pickles & Trout ERROR diagnostics, recording provenance and differences
  without implying BetterCP/M implements historical messages or behavior.
  This 1.0 task documents the frozen behavior only; record expanded runtime
  diagnostics solely as post-1.0 proposals, with no new 1.0 runtime requirement.
- [ ] Define release versioning, compatibility promises, upgrade rules, and
  automated release acceptance tests.

## Recommended execution order

The former task-oriented list in this section predated the accepted staged
architecture process and is superseded by the
[canonical 1.0 roadmap](docs/releases/1.0-ROADMAP.md). In particular, Stage 3,
the final scope freeze, Stages 4 through 7, and the Stage 8 architecture
reconciliation gate precede the corresponding implementation program.

## Post-1.0 considerations

- [ ] RSX.COM **1.01 usability fixes**: replace the undifferentiated
  `RSX module or profile error` with an actionable diagnostic when the manager
  can establish the cause. For `RSX LOAD ANSI` with no screen backend loaded,
  identify the missing backend dependency and direct the user to load
  `ANSISCRN` on cpmsim or `M4SCRN` on Model 4 first. Distinguish missing
  dependencies, conflicting personalities, unavailable carrier/runtime files,
  invalid module/profile data and insufficient memory where reliably reported;
  retain a generic fallback for unknown causes rather than guessing. Review
  available manager status detail before choosing the implementation. Verify
  the reported no-RSX/53K case and successful backend-then-ANSI loading on both
  platforms; failed loads must preserve the active profile. Deferred 1.01 work
  only: leave 1.0 executable code, interfaces, identities and artifacts unchanged.

- [ ] FDB.COM **1.01 usability fixes**: standardize sector-map paging alongside
  the deferred FDB UI corrections. Accept both `,` and `<` for previous, and
  both `.` and `>` for next; display the standard prompt
  `,< Previous   .> Next` instead of advertising only shifted angle brackets.
  Apply consistently wherever sector maps are paged, including details and
  comparison views. Verify that each alias pair produces identical navigation
  at page boundaries on cpmsim and Model 4, preserving page-selection controls,
  cancellation and working data. This is deferred 1.01 work only: leave 1.0
  executable code, component identities and release artifacts unchanged.
  Track the additional reviewed findings in the
  [FDB 1.01 usability backlog](docs/engineering/209-usability-101.md): map
  boundaries, local input recovery, field widths, filename/default consistency,
  actionable diagnostics/validation, pending-state clarity and drive-apply
  confirmation. Source references and nine compiled review transcripts are
  retained there; these findings are deferred requirements, not implemented fixes.

- [ ] Prioritize Kaypro among the first post-1.0 platform ports. The maintainer
  has VirtualKaypro installed; first assess its suitability for bring-up and
  qualification rather than assuming it is sufficient. Identify the exact Kaypro
  model/configuration and emulator version, supported hardware and disk-image
  formats, ROM requirements, debugging/automation facilities and evidence capture.
  Determine which behavior can be validated in that emulator and what needs
  another emulator or physical hardware. Use the port as additional evidence for
  the portability assessment and porting guide, preserving the shared codebase.
  Early post-1.0 target only; no immediate implementation or 1.0 scope expansion.

- [ ] Validate the portability assessment with prospective BetterCP/M ports to
  the IMSAI and Altair emulators under z80pack. Before each port, document the
  expected platform adaptations, effort and qualification steps; compare actual
  results with those predictions. Track changes to shared versus platform code,
  hardware/emulator assumptions, documentation gaps, build/release integration,
  and bring-up/acceptance effort. Assess how much shared z80pack infrastructure
  helps without assuming these machines have cpmsim's hardware interfaces or
  BetterCP/M runtime patches. Feed concrete findings back into the porting guide
  and prioritized portability recommendations. Post-1.0 follow-up only; these
  ports are not 1.0 requirements or authorized for immediate implementation.

- [ ] Conduct an evidence-based engineering assessment: "How easy is BetterCP/M
  to port?" Evaluate what a competent developer must understand, implement,
  change and verify to bring up a new platform. Audit shared/platform code
  boundaries and hidden assumptions about memory, ROM/RAM, interrupts, console,
  disk geometry and emulator services; assess hardware-contract completeness,
  build/release integration, documentation sufficiency and staged qualification
  tooling. Use a-griff's Model II port as a case study of actual changes and
  friction, distinguishing necessary platform adaptations from gaps in the common
  architecture. Produce prioritized recommendations supported by concrete evidence;
  do not presume a redesign is required. Preserve the goal that platform releases
  derive from one shared codebase. Assessment only; implementation changes require
  separate scope and authorization, and this is not a 1.0 acceptance prerequisite.

- [ ] Explore memory-mapped video access on the TRS-80 Model 4 and Model II.
  Establish each platform's actual video-memory mapping, banking/access rules,
  and interaction with OS/application memory before selecting an approach.
  Assess direct screen reads/writes, scrolling, redraw and screen capture against
  the existing BIOS console hooks, terminal personalities and screen-provider
  interfaces. Determine what belongs in platform-specific backends and what can
  remain shared, preserving application compatibility and memory ownership.
  Record limitations and possible performance benefits with measured evidence.
  Post-1.0 investigation only; no implementation, ABI or 1.0 scope change is
  authorized by this entry.

- [ ] Explore P&T-inspired video services after 1.0 for Model 4/Model II and
  appropriate portable screen providers (P&T manual chapters 10 and 16): cursor
  position and screen-character readback; cursor visibility, shape and blink;
  controlled screen-memory access; a fixed header with a scrolling lower region;
  terminal-personality query/control; and temporary notifications with screen
  save/restore. Assess character-graphics support and actual platform glyph sets.
  Audit existing SCRN/provider capabilities first; identify what already exists,
  portability/fallback behavior, screen-state ownership, cleanup after errors and
  extension unload, banking/interrupt restrictions, and memory cost. Assess other
  P&T special-function ideas (serial status/configuration, printer status/options,
  time services, cancellation policy and disk status) against existing BetterCP/M
  contracts and hardware support. Inspiration only: do not adopt P&T addresses,
  function numbers, ABI, or unsupported feature promises. No 1.0 implementation
  or new public service is authorized by this exploration entry.

- [ ] Explore hard-drive support after 1.0: platform/controller backends,
  physical geometry and logical-drive allocation, CP/M filesystem limits,
  directory/allocation sizing, boot/install support, configuration persistence,
  access modes and media-error handling. Audit existing interfaces and supported
  behavior before deciding what needs extending. Use P&T's Radio Shack Hard
  Disk Addendum as a reference for workflows, not an adopted design. Revisit
  ACCESS, HDCONFIG, HFORMAT, HLOADER, CLEARDIR and HDCHECK in that context.
  Defer consideration of BFBACKUP/BFRESTOR (large-file spanning/restoration)
  and FILEBACK/BKMOUNT (multi-disk backup workflows) until hard-drive use
  establishes a need; these are not priorities for the present floppy-based
  release. Exploration only; no implementation or 1.0 scope change.

- [ ] Explore keyboard-support modules inspired by Pickles & Trout AUTOKEY
  and KEYXLATE: programmable key-to-string macros and individual key/character
  remapping, potentially with selectable keyboard or application profiles.
  Study the [P&T CP/M 2 User's Manual, chapter 7](https://raw.githubusercontent.com/pski/model2archive/master/Software/CPM/Pickles%20and%20Trout%20CPM%202.2mH/PT_CPM_2_TRS-80_II_12_and_16_Users_Manual_1983.pdf)
  as behavioral reference. Assess candidate CCX/console-extension integration
  against the existing module architecture; distinguish command-prompt-only
  behavior from input services available to transient applications, potentially
  through an RSX provider with a command/configuration front end. Examine input
  hooks, console status/read consistency, macro buffering, remapping order,
  terminal-personality interactions, bypass/recovery, module lifecycle and TPA
  cost. This is exploration only: no module type, ABI, limits, command syntax,
  implementation or 1.0 change is approved.
  P&T reference details supplied from the manual: AUTOKEY works within programs,
  expands strings including control characters, and permits interactive or
  programmatic configuration through console escape sequences. KEYXLATE maps
  individual keys to characters (e.g. editor cursor-control codes), starts with
  no translations, and can be configured through KXEDIT or console sequences.
  Distinguish loading modules at the next boot via MODSEL from changing their
  settings at runtime. Consider both user and application configuration paths
  without adopting P&T's limits or escape sequences as a BetterCP/M contract.

- [ ] Explore read-only LBR mounting through an unloadable RSX, using NOAH's
  reusable LBR format library. Study historical LBRDSK as a reference:
  [demonstration and source archive links](https://techtinkering.com/articles/advanced-use-of-lbr-files-on-cpm/).
  Assess BDOS interception, directory enumeration, sequential/random reads,
  program loading, mount/unmount lifecycle, backing-file changes, error handling
  and TPA cost. Reject writes explicitly. Writable mounting and automatic member
  decompression are outside this initial exploration. This is post-1.0 research,
  not a NOAH 1.0 requirement or an implementation task now.

- [ ] Revisit interactive utilities' dependence on explicitly loaded monitor
  support. DUMP `/P` and VIEW expose the same usability gap: provider/backend
  capabilities may be missing when a user invokes an interactive tool. Evaluate
  a consistent system-wide policy rather than treating per-utility capability
  checks as the final solution. DUMP initially diagnoses unavailable required
  capabilities and returns; automatic loading and silent fallback are not
  adopted by this follow-up item.
- [ ] Consider an unloadable system-information RSX for SYSINFO. Load the
  provider temporarily, query additional system/platform capabilities through
  extended BDOS services, optionally save a snapshot such as `SYSTEM.INF`, then
  unload the provider and recover its TPA. Revisit the idea when finalizing the
  SYSINFO specification as well as during post-1.0 planning. Distinguish OS-known
  and configured information from safely detected capabilities and unknown
  results; consider a common query interface with platform-specific providers.
  Avoid speculative hardware probes, and treat a saved report as a potentially
  stale snapshot rather than authoritative configuration. This is a future
  consideration only: no provider ABI, file format, implementation or release
  commitment is established here.
- [ ] Conduct a measured architectural retrospective immediately after 1.0.
  Record actual byte usage, memory and overlay pressure, awkward interfaces,
  recurring implementation problems, and technical debt without changing the
  released architecture during the review. Include the fixed 1 KiB CONFIG
  control-overlay limit and any local compaction or caller-validation choices
  made to preserve it as concrete evidence.
- [ ] Evaluate [reclaimable core/RSX code, broader disk overlays and the purpose
  of runtime CPX modularity](docs/engineering/POST-1.0-RECLAIMABLE-CODE-AND-OVERLAYS.md)
  during the architectural retrospective. Compare resident-service/CPX splits,
  runtime overlay windows and monolithic or build-assembled CCPs; measure net
  TPA savings, reload costs, state/recovery obligations and floppy versus fast
  storage tradeoffs before selecting a design.
- [ ] **BetterCP/M Banked 1.0** — Review the
  [cpmsim reference profile](docs/engineering/2.0-CPMSIM-REFERENCE.md)
  and [first memory audit](docs/engineering/2.0-MEMORY-AUDIT.md).
  Review [monitor, Function 182 and interrupt decisions](docs/engineering/2.0-BANK-SERVICES.md).
  Review the [banked RSX lifecycle and measurements](docs/engineering/2.0-RSX-LIFECYCLE.md).
  Review the [bank 2 integrity verifier](docs/engineering/2.0-RSX-INTEGRITY.md)
  for NDR, STATEFUL and ANSI and the [private catalog and transfer
  trials](docs/engineering/2.0-RSX-RECIPES.md). Review the
  [cold bootstrap policy and disk trials](docs/engineering/2.0-RSX-BOOTSTRAP.md).
  Review the [bounded prototype and 62 KiB raw-record results](docs/engineering/2.0-BOUNDED-PROTOTYPE.md).
  Review the [banked unified BDOS and 62 KiB filesystem results](docs/engineering/2.0-BANKED-FILES.md).
  Review the [shared CCP launch and warm return trial](docs/engineering/2.0-CCP-LAUNCH.md).
  Review the [combined two-command disk trial](docs/engineering/2.0-CCP-FILES.md).
  Review the [interactive console and history trial](docs/engineering/2.0-CONSOLE.md).
  Review the [application input and DRI DUMP tests](docs/engineering/2.0-CONSOLE.md#application-input-and-compatibility).
  Review the [directory search and DIR tests](docs/engineering/2.0-CONSOLE.md#directory-search-and-dir).
  Review the [COPY and Function 30 tests](docs/engineering/2.0-CONSOLE.md#copy-and-file-attributes).
  Review the [MOVE and source preservation checks](docs/engineering/2.0-CONSOLE.md#move-and-source-preservation).
  Review the [STAT disk and file reports](docs/engineering/2.0-CONSOLE.md#stat-disk-and-file-reports).
  Review the [Banked STAT MEM checks](docs/engineering/2.0-CONSOLE.md#banked-stat-mem).
  Review the [integrated stack measurements and memory ledger](docs/engineering/2.0-CONSOLE-STACKS.md).
  Review the [entry stack boundary and deliberate guard failure](docs/engineering/2.0-CONSOLE-STACKS.md#entry-stack-boundary).
  Review [warm entry guard checks](docs/engineering/2.0-CONSOLE-STACKS.md#warm-entry-guard-checks).
  Review [live named directories on both splits](docs/engineering/2.0-CONSOLE-NDR.md).
  Review [PATH.COM and named search order](docs/engineering/2.0-CONSOLE-PATH.md).
  Review [saved NDR sets and disk error recovery](docs/engineering/2.0-CONSOLE-SETS.md).
  Review [cold startup and Ctrl-C suppression](docs/engineering/2.0-CONSOLE-STARTUP.md).
  Review [SUBMIT cancellation and error recovery](docs/engineering/2.0-CONSOLE-STARTUP.md#cancellation).
  Review [XSUB and banked Function 10 input](docs/engineering/2.0-CONSOLE-XSUB.md).
  Review [ED input, saves and recovery](docs/engineering/2.0-CONSOLE-ED.md).
  Review [ED save failure and cold recovery](docs/engineering/2.0-CONSOLE-ED-RECOVERY.md).
  Review [random I/O and the grouped-extent fix](docs/engineering/2.0-CONSOLE-RANDOM.md).
  Review [random record retries and cold recovery](docs/engineering/2.0-RANDOM-RECOVERY.md).
  Review [dirty random seeks and S2 rollover](docs/engineering/2.0-RANDOM-S2.md).
  Review [sequential rollover and last-block recovery](docs/engineering/2.0-ROLLOVER.md).
  Exercise Standard PATCH.COM on Banked with multi-extent input,
  validation failures and recovery after output space runs out.
  Coordinate the EXM overwrite and failed activation fixes with Standard
  maintenance.
  Preserve the directory, 62 KiB, console and history checks. Keep the
  production TPA gate open. Track base and live NDR profiles separately
  against the [split common-memory map](docs/engineering/2.0-COMMON-REVIEW.md).
  Follow the [BetterCP/M Banked 1.0 roadmap](docs/engineering/2.0-ARCHITECTURE-ROADMAP.md)
  for component placement, cross-bank calls, banked RSXs and a bounded
  prototype. Continue 1.x development independently.
- [ ] Before finalizing the banked design, use the 1.0 retrospective and experience from
  bounded later-1.x ports to reassess memory placement, workspace lifetime and
  overlay organization, ROM execution, PDS allocation, banking, firmware and
  device services, CONFIG/FDF/installation boundaries, and platform interfaces
  as one architectural problem. Preserve the 53 KiB TPA evidence and avoid
  turning the bounded RomWBW 1.1/1.2 port into an implicit redesign.
- [ ] After the [early TCAP design](#11-design-priorities), apply the reviewed
  interface to provisional Model 4-only terminal operations, preserving
  `CLR` behavior. Track broader personality emulation, terminal replies and
  provider lifecycle in the [terminal architecture outline](docs/engineering/POST-1.0-TERMINAL-ARCHITECTURE-OUTLINE.md).
- [ ] **Explore a shared developer paging library, with TCAP-aware display.**
  Assess reuse across utilities such as TYPE, DUMP, COMPARE and DIR; these are
  examples, not a closed consumer list. Distinguish ordinary forward pause
  prompts from bidirectional page replay/redraw. Let callers supply content
  retrieval/replay while sharing geometry, page boundaries, navigation and
  optional TCAP display operations, with usable non-TCAP behavior. Never replay
  file-changing actions to reconstruct a page. Measure code, buffer and stack
  costs and preserve each utility's existing semantics. Future exploration
  only; this entry adds no implementation or 1.1 release requirement. See the
  [paging research agenda](docs/engineering/POST-1.0-TERMINAL-ARCHITECTURE-OUTLINE.md#shared-paging-library-exploration)
  and [utility impact audit](docs/engineering/TCAP-Utility-Impact-Audit.md).
- [ ] Assemble a library of terminal-personality RSXs after the 1.0 monitor
  support is available. Begin by researching the Z-System TCAP library as a
  source of terminal definitions and provenance; distinguish capability
  descriptions from the emulation behavior each provider must implement.
  Supply a matching qualification utility for each monitor, using a shared test
  framework with personality-specific expected results. Cover display controls,
  margins, scrolling, keyboard encoding, terminal replies and parser recovery;
  record the historical target, source provenance, supported features and
  qualification status for each provider. See the
  [terminal architecture research agenda](docs/engineering/POST-1.0-TERMINAL-ARCHITECTURE-OUTLINE.md).
- [ ] Implement the accepted [VIEW.COM specification](docs/engineering/POST-1.0-VIEW-SPECIFICATION.md)
  after 1.0, against the terminal/screen architecture available then. VIEW is a
  read-only interactive text/hex viewer with Find and decompression, assigned
  to the Utilities Disk and excluded from the BetterCP/M 1.0 distribution.
- [ ] Give `$SYS` files enhanced system-wide visibility across user areas only
  after defining isolation, lookup and duplicate-result behavior.
- [ ] Target a bounded, single-bank RomWBW/HBIOS port for the first suitable
  post-1.0 minor release (1.1 or 1.2). Pin one RomWBW/HBIOS version and one
  repeatable hardware or emulator configuration; implement console, block-device,
  boot, and clock-provider integration; and qualify the applicable BetterCP/M
  core tests. Keep BetterCP/M within its existing 64 KiB execution model and do
  not expose RomWBW banks to the core, PDS, RSXs, or transient programs. Broader
  RomWBW configurations and devices may follow in a later minor release.
- [ ] Reserve full RomWBW integration for BetterCP/M Banked. Design and
  qualify   explicit bank ownership and allocation, bank-qualified references,
  inter-bank call and copy   services, bank-aware PDS/RSX/transient
  lifecycles, reconstruction across bank   changes, and a generalized
  firmware/device architecture. Keep the basic   HBIOS adapter in BetterCP/M
  Standard independent of this work.
- [ ] After 1.0, evaluate a conventional third 64 KiB platform without making
  it a retroactive 1.0 release gate. Prefer z80pack Cromemco for disk/controller
  and removable-media evidence; retain Altair/Tarbell as the lower-cost
  demonstration option and IMSAI/FIF as the controller-diversity option. Assign
  a release only after deciding whether this is a demonstration or a continuing
  qualification target. See the
  [post-1.0 third-platform assessment](docs/engineering/POST-1.0-THIRD-PLATFORM-ASSESSMENT.md).
- [ ] Preserve the demonstrated Cromemco hybrid-density requirement for a
  future required FDF/FDB extension that can describe track ranges with
  different encoding, sector counts and sector sizes. Do not design or add that
  extension during 1.0 unless a required 1.0 format proves FDF/FDB v1
  insufficient; uniform and already-supported formats remain the 1.0 path.
- [ ] Evaluate a common BIOS core with separately loadable device/controller
  drivers, selected by machine configuration, rather than one monolithic
  machine-specific extension. Investigate a BIOS driver interface, bootstrap
  requirements, dependencies, safe unloading, and RAM costs. This is deferred
  research, not a 1.0 requirement or an instruction to implement now. See
  [loadable BIOS device-driver proposal](docs/engineering/BIOS-DRIVERS-FUTURE.md).

## Deferred disk-change enhancement

- [ ] Automatic relogging after media-change detection. Consult available
  ZSDOS/ZDDOS and ZRDOS source and documentation before implementation.
  Define safe treatment of open FCBs, dirty buffers, and interrupted writes;
  start by considering relogging at the idle command prompt. Current work
  implements the CP/M 2.2 read-only response, not automatic relogging.

## Shared utility input library

- [x] Consolidate the accepted [shared input and UI specification](docs/engineering/Shared%20Input%20and%20UI%20Specification.md).
- [x] Extract DUMP's legacy basic editor into shared source with caller-owned storage and keyboard/display hooks, preserving Build 002 bytes.
- [x] Implement the standard event interface, optional Ctrl-A/F/Y module, text-field Ctrl-C/DEL behavior, defaults, choices and empty policies; retain explicit compatibility adapters. See the [developer guide](docs/programmers/Shared%20Input%20Library.md).
- [x] Adapt CONFIG startup-command replacement and freeform numeric fields to the shared basic editor with an inline renderer; qualify native parity, both platforms and save/rollback. See [qualification](docs/engineering/CONFIG%20Shared%20Input%20Qualification.md).
- [x] Qualify compiled standard-library behavior, native/cross parity, actual module omission and per-profile code/state costs.
- [x] Extract a shared screen field renderer and integrate DUMP, including runtime label widths and 255-byte scroll safety.
- [x] Implement bounded standard separate-default and choice-error formatting, with compiled behavior and native assembly parity.
- [x] Integrate standard default/choice layouts into a runnable developer consumer and qualify both platforms. Preserve ED/BDOS/CCP compatibility boundaries.
- [x] Migrate SYSGEN installation and package-replacement approval to the choice-only controller, preserving any-non-Y-declines policy and qualifying both platforms.
- [x] Migrate DUP format/copy confirmation to the same one-key adapter as SYSGEN, preserving original safety policy.
- [x] Adapt ERA confirmation/recovery to the choice-only controller with its existing input policy, and correct exact-file approval target naming.
- [x] Adapt REN confirmation/collision/recovery choices while preserving legacy echo, retry and application policy.
- [x] Extract REN replacement-name input into the shared append-only compatibility engine; preserve echo, keys, bounds, sticky overflow and filename validation.
- [x] Adapt transient COPY overwrite/verification/name prompts to shared choice/append modules, preserving raw input/echo and application policy. MOVE has no interactive prompts; retain its contract.
- [x] Adapt PIP protected-file replacement confirmation without changing command/HEX/device input; qualify all answer bytes and both platforms.
- [x] Record remaining input consumers and CONFIG's measured size gate; preserve command-language and navigation boundaries.
- [x] Adapt DUP main-menu/drive choices, preserving presentation, caller dispatch and strict confirmation isolation.
- [x] Adapt SYSGEN destination selection, reusing its existing controller; qualify key compatibility and confirmation isolation.
- [ ] Preserve PIP/ED/debugger command-language boundaries in any further input migration.
- [ ] Migrate further production prompts only where utility specifications permit; audit CONFIG's remaining stack margin before enabling additional profiles.

- [x] Migrate CONFIG remaining menus, physical attachment and save approvals to shared choices; retain dual validation profiles and existing stack/workspace after bounded code-size savings.

- [x] Reconstruct pinned cpmsim runtime/ROM qualification profiles and helpers;
  prove working-tree isolation and rerun compression, disk interchange and XIP
  checks (2026-10-24). See [evidence](docs/engineering/CPMSIM%20Reconstruction%20Qualification.md).
  Final release-media and other component acceptance remain separate.

- [x] Reaccept shared /VER changes for current shipped utilities and qualify the
  current ten-file Utilities candidates (2026-10-24), with paired platform
  component evidence, exact file/image hashes and independent disk audits.
  [Record](docs/engineering/Utility%20Release%20Reacceptance.md).
  Full inventory selections/packaging and whole-release closure remain open.
