# Track the last console byte when positioning the next prompt

Subject: BetterCP/M Standard 1.4.2 and Banked 1.2
Category: Console behavior and release qualification
History: Experimental
Implementation: Partial
Assessment: Unassessed
Record: 26 December 2026. Engineering Assurance implementation trial under the owner's command display requirement. The mechanism has no independent acceptance.
Related: EDR-1102, EDR-0505, EDR-0565, EDR-0610, EDR-0769

## Context

The terminal already displays an insertion cursor. Both candidate editions printed another character at the insertion point. An unconditional prompt separator also added an empty row after a completed command or a program that ended in CR/LF. Both problems appeared on the Standard cpmsim image and the three Banked cpmsim profiles before this change.

## Decision

Test a zero consumption return when Function 178 reports no cursor service. Keep the tail repaint, guard space, final positioning and terminal-aware path. Use the complete plain editor redraw as a readiness signal. Keep the input terminator. Track the last byte presented to the BIOS CONOUT handler in a private byte immediately preceding that handler. Skip the extra prompt separator after LF. Adjust leading decoration in the commands themselves. Keep the two Banked startup positions checked by the existing MMS packaging assertions.

## Alternatives

A second blank cell shifts text. A column counter cannot distinguish CR alone from a line advance. Tracking only BDOS output misses BIOS calls. Filtering the stream can silently remove application text and intentional breaks. Unconditional omission can put a prompt after an unterminated message. A new public service for querying terminal state requires an interface decision and additional space.

## Reason

The existing BIOS entry can observe direct and cooked calls without changing the public jump table or reserving application memory. The existing editor can continue to consume a marked byte only on the supported terminal path. The approach keeps deliberate application output intact.

## Consequences

The new link between the CCP and the BIOS requires paired builds. An alternate CONOUT vector, redirected or suppressed output, raw hardware writes, escape sequences, a bare LF and wrapping may not describe the visible position accurately. Test those cases before accepting this approach. Verify Model 4 state locations, fixed memory limits, cpmsim carrier size and Banked MMS links against the final assembled files. No hardware or release approval is implied.

## Evidence

The original isolated cursor check failed on both assembled editors. A trial passed the redraw, immediate input, reverse cursor request and command termination checks. On disposable builds of Banked cpmsim at 62K, 63K and 63K with MMS, Return, DIR FRED.DAT, VER and DIR X_Y.DAT produced compact output and preserved literal underscores. Early attempts exposed a full Standard carrier, Model 4 state offsets and the pinned Banked startup addresses. Those failures led to revised layouts. The build environment disconnected during the repeat. The draft source and migrated harnesses require a fresh build, emulator coverage, upgrade and recovery tests and exact archive acceptance. Earlier receipts apply only to their own revisions.

The 26 December retry rebuilt the three Standard systems and Banked 62K, 63K and MMS. Standard cpmsim used 6,655 of 6,656 CCP carrier bytes. On Standard the missing-file probe passed while DIR VER.COM still emitted a leading blank row. The build substitutes dir-select.inc for the original DIR setup. Set the first-row sentinel there as well. The new positive trace check failed before that edit and passed afterward. A seven-file listing retained the four-column break. The relocated selector test checks the exact new NO FILE string through its dollar terminator, excluding adjacent bytes.

All four cpmsim profiles preserved literal underscores and intentional double CR/LF from a direct BIOS writer. A transient returning without a terminator received a separator. CR alone received CR/LF. Bare LF, escape and long-line probes checked emitted bytes only. These results do not establish cursor visibility, wrapping or position on a particular terminal. Replacement handlers and redirected output remain outside this evidence. Both TRS-80 systems passed simulated installation and cold boot. No physical hardware was used.
