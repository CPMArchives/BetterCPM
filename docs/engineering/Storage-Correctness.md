# Shared storage correctness contract

Status: normative requirements for storage changes; qualification cases specified,
not a claim that every current port has executed them. Added 5 December 2026.

Applies across all platforms, including nonbanked systems. Requirements concerning
deblocking, caches, slices, removable media or concurrency apply when those
facilities exist. A 128-byte physical-sector backend still has address, HOME,
completion and error obligations. No ABI, cache implementation, release version
or new resident allocation is introduced by this document.

## Authority and scope

The [format definition](DISK-FORMAT-DEFINITION-SPECIFICATION.md) defines geometry
and bindings. This contract defines behavior while those bindings are used or
changed. Platform specifications may narrow supported operations, but shall not
weaken these correctness rules. Existing release receipts retain their exact
scope; this document does not retrospectively certify or withdraw a release.

The motivating sources are DRI's CP/M 2.2 Alteration Guide, Appendix G, and
[CP/M 2.2 Patch 09, DEBLOCK.ASM, 11 February 1982](https://deramp.com/downloads/digital_research/Software/CPM%202.2/CPM%20Patches/Patches/CPM22PAT.09).
The patch inserts buffer handling into HOME and then continues the ordinary HOME
operation; it also clears UNACNT on READ. The [discussion](https://comp.os.cpm.narkive.com/FRgJ1RsL/dri-deblocked-home-vs-actual-implementations)
is historical context, not an alternative interface specification.

## Required behavior

### SC-01: address translation and identity

Distinguish CP/M logical track/record, physical sector address, and cache state.
Check drive, geometry, record, sector size, base offset, capacity, arithmetic
overflow and transfer span before issuing I/O. Translate HOME to logical track
zero on the selected drive, including devices without a movable head. HOME
does not imply sector zero, a mechanical RESTORE, or an unconditional flush.

A physical cache key shall identify the underlying device, media incarnation,
absolute physical sector and transfer size. Bindings that alias a physical
range must share coherent data or invalidate affected cached data before use.
A key expressed as unit/slice/relative sector is acceptable only if it resolves
aliases and cannot survive a changed mapping or replacement medium incorrectly.

### SC-02: record preservation

A successful 128-byte write shall change only that record, preserving other
records in the physical sector, including their on-media encoding. Perform
read/modify/write unless the implementation can prove that every other byte is
already known or will be supplied before the sector is committed. A failed
prerequisite read shall not issue a write based on incomplete staging data.

An unallocated-block optimization must validate its sequential run and reset
that assumption on intervening reads, discontinuities, mapping changes or other
events invalidating it. DRI's UNACNT patch applies to implementations using that
algorithm; an implementation without the optimization need not add it.

### SC-03: buffer validity, HOME and completion

State shall distinguish invalid, valid-clean and valid-dirty data where caching
exists. Dirty data retains its original physical identity until successfully
written or explicitly abandoned through a documented recovery operation.
HOME shall always establish logical track zero. Under the DRI algorithm it
invalidates clean data and preserves dirty data. An alternative cache may retain
clean data when validity and media identity are established; an adapter with
no persistent sector cache need not manufacture cache flags.

Write-through implementations shall return success only after the lower layer
reports completion. Write-back implementations shall define acknowledged data,
flush boundaries and error reporting, including directory writes and normal
warm boot. All writes acknowledged before an orderly completed warm boot or
storage handoff shall have been committed to the lower storage layer.
Do not claim power-failure durability from controller/emulator completion alone.
Document any device or host cache flush capability and its limits. Forced reset,
power loss and unannounced removal are outside orderly-transition guarantees.

### SC-04: transitions and failure

Before reassignment, unbind, media handoff, raw formatting, shutdown or unloading
a storage service, resolve affected dirty data and invalidate derived context.
A failed flush shall report failure and prevent a destructive transition from
discarding the data or its identity. Do not publish a new mapping before this
precondition succeeds. Invalid requests shall preserve the old binding.

Following media replacement, never write pending data to the new medium or
reuse cached content from the old medium. If media-change detection is absent,
document and enforce the supported operator reset/relog procedure; do not claim
automatic hot swap. Physically removed media may make recovery impossible.

I/O failures shall propagate through the advertised BIOS/BDOS interface.
Uncommitted dirty data in a write-back cache shall remain identifiable after
failure; a failed write-through request is reported as failed and has no implicit
background retry promise. Do not claim failed sector writes are atomic or that
the medium is unchanged after a partially completed hardware write.

### SC-05: other access paths and banked services

Raw-sector tools, formatters, installation tools and filesystem providers shall
coordinate access to overlapping physical ranges: settle pending writes first
and invalidate or update stale copies after external modification. CP/M and FAT
in disjoint physical ranges need not invalidate one another merely because they
share a device. BDOS directory/login/allocation state also needs explicit reset
after out-of-band filesystem changes; sector-cache invalidation alone is insufficient.

Banking shall preserve buffer ownership, address identity and contents across
calls and warm reconstruction. Concurrent clients or future task switching shall
serialize read/modify/write and preserve each client's DMA/address context.
Data must not leak into another client, drive, slice or bank. Service replacement
shall obey SC-04. Identify common-RAM and banked-RAM costs separately and retain
the applicable platform TPA policy; banked buffers do not eliminate metadata costs.

## Qualification cases

Execute on disposable media through the actual assembled interface. Seed every
subrecord distinctly; check complete physical sectors and whole-image differences
with an independent observer after the declared completion/flush boundary. Capture
source/image/emulator/firmware identities, interface, inputs, statuses and expected
changed byte ranges. A source inspection or test of a mock alone is not a runtime
pass. Use fault injection to exercise otherwise rare failures.

| ID | Setup/action | Required observation |
| --- | --- | --- |
| SQ-01 | Set a nonzero track; HOME with no active buffer; select a sector and read without another SETTRK. | Read comes from track zero of the selected drive; sector/DMA semantics remain intact. |
| SQ-02 | Populate a clean buffer; HOME. | Track zero established; DRI-style cache invalidates, or alternative cache proves identity/coherency. No invented dirty write. |
| SQ-03 | Create dirty data, then HOME. | Track zero established; pending bytes and original destination retained or successfully flushed. |
| SQ-04 | Update each subrecord of supported 256/512/1024-byte or other admitted sectors; include first/last sectors and mixed-size surfaces. | Exactly the intended 128 bytes change; all siblings and unrelated media remain intact. |
| SQ-05 | Fail the prerequisite physical read of a partial-sector write. | Error returned; no physical write submitted from invalid staging data. |
| SQ-06 | Fail write/flush, including after one recoverable retry; test write-protected and absent media. | Failure reaches caller; write-back data and original key survive; no false success or assertion of atomic failed writes. |
| SQ-07 | With dirty data, request rebind/unbind or service unload; inject flush failure and then retry. | Failed transition preserves old mapping/data; successful transition commits to old target before publication. |
| SQ-08 | Change drives/slices at equal relative sector numbers; exercise allowed overlapping aliases. | No cross-target contamination; aliases remain coherent or are explicitly rejected. |
| SQ-09 | Write data then directory; perform normal warm boot and independent readback. | Acknowledged data and directory changes survive the completed transition under the documented ordering policy. |
| SQ-10 | Replace media with a distinct image using the supported change procedure; separately simulate surprise removal. | No old clean data reused; dirty data never replayed onto replacement media; unsupported surprise recovery is reported honestly. |
| SQ-11 | Modify a cached sector using raw I/O or a formatter, then access through the filesystem. | Coordinated flush/invalidation and directory/login reset prevent stale reads or stale writeback. |
| SQ-12 | Copy between disjoint FAT/CP/M regions; exercise deliberately overlapping raw access separately. | Disjoint operations preserve the other region; overlap is coordinated or rejected. |
| SQ-13 | Start an unallocated sequential write run, then read/change address/drive and resume writes. | Optimization assumptions reset; untouched sibling records are preserved. |
| SQ-14 | Exercise bank-boundary DMA, bank calls, warm reconstruction and supported concurrent clients. | Correct byte counts and ownership; no stack, address-state or buffer contamination. |
| SQ-15 | Submit invalid geometry, slice bounds, wraparound DMA and unsupported binding changes. | Rejected before unsafe I/O; previous binding and unrelated memory/media preserved. |
| SQ-16 | Repeat partial-sector writes and failure/retry sequences under supported encoding/polarity and sector-ID maps. | Correct encoding, status propagation and readback for every admitted size and mapping class. |

For each port mark cases **PASS**, **FAIL**, **NOT RUN**, or **N/A**, with a reason.
Write-back-only cases are N/A for a demonstrated write-through implementation;
one-record sectors make sibling preservation vacuous but do not exempt error and
address cases. Future caching, banked services or new media support reopens all
newly applicable cases. Existing narrower receipts cannot be promoted to complete
SQ coverage without executing the missing scenarios.

See the [current-port audit](Storage-Correctness-Audit-2026-12-05.md) for source
findings, executed checks and remaining qualification work.
The [overflow correction and qualification follow-up](BIOS-Overflow-and-Storage-Qualification.md)
records the focused assembled-code tests and native emulator receipts added next.
