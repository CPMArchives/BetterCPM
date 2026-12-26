# Remove the fallback underscore and redundant command spacing in both editions

Subject: BetterCP/M Standard and Banked command display
Category: Design and implementation
History: Accepted
Implementation: Unimplemented
Assessment: Unassessed
Record: 2026-12-26, project owner direction for Standard 1.4.2 and Banked 1.2 before release. The prompt-positioning mechanism remains open.
Related: EDR-0505, EDR-0565, EDR-0610, EDR-0769

## Context

On an interactive console the editor completes a command with CR/LF. Several commands add another leading CR/LF and a trailing one. The next prompt also begins with CR/LF. A short DIR result therefore consumes two avoidable rows. The fallback editor writes an underscore where the terminal already shows its own cursor. Test drivers use that byte as a readiness signal.

## Decision

The owner directed both editions to remove the synthetic underscore and redundant spacing before the target releases. Retain the completed input line terminator so programs may print immediately. Correct redundant decoration in system commands and investigate placing the next prompt on the first available line. Preserve application output, literal underscores, prompt configuration and editing behavior. No particular tracking mechanism, change to the terminal interface or new resident allocation has been approved.

## Alternatives

Keeping the current output retains existing transcript matches at the cost of wasted rows and a second visible cursor. Dropping the editor terminator breaks immediate program output. Dropping the prompt separator unconditionally can join a prompt to an unterminated message. Filtering consecutive newlines or underscores at the terminal can damage user data and hide guest behavior. Compare command-local changes and conditional prompt placement using trustworthy console state. Measure blind spots such as direct BIOS output before selecting a mechanism.

## Reason

The command processor and system utilities can avoid adding redundant characters without rewriting the output that applications requested. A terminal cursor already identifies the insertion point on the reported configuration. The owner considers the printed underscore visually distracting and explicitly requires the dependent tests to change in both editions.

## Consequences

Update readiness detection without accepting a submitted command echo as an editable prompt. Retain historical matching for older images. Test plain and terminal-aware cursor paths, including the usability of any display without a native cursor. Guard against stale characters after shortening a line. Document any remaining differences from stock behavior. Revisit the mechanism if cursor visibility, output fidelity, terminal compatibility or memory limits are affected.

## Evidence

Compare the shared src/ccp/ccp.mac routines CCP_EDFIN, CCP_LOOP, CCP_PROMPT, CCP_EDDRAW, CCP_CSHOW and CCP_CSFALL with tools/test_ccp_command_newline.py. Standard src/cpx/rcp.mac uses BC_NL and BC_NOFILE. The Banked DIR transient includes src/utilities/dir-report.inc through tools/build_rcp_transients.py. Exploratory cpmsim-compatible Journal tests used a Standard development image identifying as 1.4.1, Banked 1.1 at 63K and Digital Research CP/M 2.2. DIR with and without a match showed blank rows on both sides only on the two BetterCP/M images. A transient writing one character without a terminator returned cleanly in all three. A transient ending in CR/LF produced an extra row before the prompt in all three. These observations do not qualify either release candidate. Engineering Assurance must repeat the comparison on the integrated builds and reconcile the affected harness records.
