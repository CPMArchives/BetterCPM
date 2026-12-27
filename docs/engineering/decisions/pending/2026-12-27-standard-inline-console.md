# Boot Standard in the homepage console and page each Explore card

Subject: Standard website and browser session
Category: User interface and demonstration
History: Accepted
Implementation: Implemented
Assessment: Unassessed
Record: 2026-12-27, Standard 1.4.1 website, owner direction and implementation choices

## Context

The Standard homepage showed an illustrative prompt above six single-page cards. Its released system ran in a separate dialog. Banked already offered an interactive console and paged examples.

## Decision

The owner requested a live system in place of the illustration and multiple pages per Explore card. The implementation follows Banked by starting one local session without taking focus, moving its console into the dialog on Expand and returning it intact. Each card has an overview and two examples. Try it live focuses the prompt and leaves command entry to the visitor. This extends the browser demonstration in EDR-0150.

## Alternatives

Keeping boot behind the dialog would leave the initial prompt inert. Starting a second machine on expansion would separate the visitor from their work. Automatically typing examples could interrupt an active program.

## Reason

Visitors can try Standard immediately and follow examples at their own pace. Reusing the existing emulator preserves Standard’s release media and disk verification.

## Consequences

The emulator and compressed disks now download on page load. Returning from the expanded view leaves the session active. Hidden documents suspend execution. Reset or reload discards browser disk changes. The small console requires scrolling for wide output.

## Evidence

Compare website/index.html and website/live/console.js in Standard with the Banked homepage. The Standard test fixture is the four-drive cpmsim image website/live/standard-1.4.1.bin. Verify boot, command entry, retained state after expansion and independent card navigation. Public deployment and independent assessment remain outstanding.

The owner reported that Ctrl-J submitted the recalled command. The adapter converted every LF to CR. Following the Banked adapter, the correction limits newline conversion to text input and paste. In a Standard 1.4.1 emulator test, entering VER and PATH then pressing Ctrl-K twice and Ctrl-J recalled PATH without submission. Down Arrow also recalled PATH and Return submitted it.
