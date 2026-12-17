; ********************************************************************************
; *                         BetterCP/M Common RAM Layout                         *
; *                                                                              *
; * Defines the shared resident, transient, extension, workspace, and protected  *
; * memory assignments. BetterCP/M requires no hidden RAM or bank switching;     *
; * build-time size checks enforce every boundary.                               *
; ********************************************************************************

  ; TPA is 0100H through LY_TPA-1.  The three-byte jump and command
  ; history follow it.  The command processor itself is reconstructible.
  ; LY_RSX is optional: one K is charged only with an active RSX profile.
  ; LY_CFG reuses LY_BUF; LY_LOAD and its stack borrow the finished TPA.
  ; Keep build-time size checks: even a twelve-byte overrun is fatal.

; -------------------------------------------------------------------------------
; Resident and Reconstructible Regions
; -------------------------------------------------------------------------------

LY_SYS          EQU     0D5D0H          ; 12 recovered bytes below the resident core
LY_BDOS         EQU     0D6C8H          ; unified BDOS base
; Qualified memory savings reserve BIOS routing/monitor space at unchanged TPA.
; Rebuild all layout-dependent components together after these bases change.
LY_EXT          EQU     0E43FH          ; consume the former five-byte slot tail
LY_DISK         EQU     0E5E3H          ; resident disk-service base
LY_BIOS         EQU     0E991H          ; compatibility BIOS base
LY_FILE         EQU     0EC86H          ; shared file-loader base
LY_TAB          EQU     0ED17H          ; resident disk-table base
LY_RSTA         EQU     0EF57H          ; resident-state workspace base
LY_DIR          EQU     0EF80H          ; directory buffer address
LY_BUF          EQU     0F000H          ; shared sector/overlay buffer
LY_RSX          EQU     0D104H          ; optional protected RSX region

; -------------------------------------------------------------------------------
; Transient and Shared Workspace
; -------------------------------------------------------------------------------

LY_LOAD         EQU     00100H          ; transient loader address
LY_CFG          EQU     0F000H          ; configuration-overlay address
LY_CPX          EQU     0F009H          ; reconstructible CPX region
LY_RLCAP        EQU     003A4H          ; command-reloader carrier bytes
LY_RSSEL        EQU     0F3A4H          ; RSX selector overlay entry
LY_STKL         EQU     004C0H          ; transient loader stack low
LY_STKT         EQU     00500H          ; transient loader stack top
LY_LIMIT        EQU     0F400H          ; resident-memory upper limit
LY_TOPRSV       EQU     00C00H          ; bytes above resident RAM (STAT count)
LY_RAMEND       EQU     0F400H          ; available RAM end
LY_HIST         EQU     0D504H          ; default HISTORY owner, 192 bytes
LY_TPA          EQU     0D501H          ; default exclusive TPA upper bound
LY_SECTS        EQU     0000DH          ; resident system sector count

; -------------------------------------------------------------------------------
; PDS ABI 1 Static-Layout Bridge
; -------------------------------------------------------------------------------

  ; PDS ABI 1 static-layout bridge. The versioned system descriptor at LY_PDSD
  ; publishes LY_PDSF as its live lower boundary. Until configurable sizing is
  ; implemented, the upper boundary is LY_PDST and boot size equals current size.
LY_PDSD         EQU     LY_SYS+080H     ; legacy name: BM1 environment descriptor
LY_PDST         EQU     LY_SYS          ; PDS upper boundary
LY_PDSF         EQU     LY_SYS+088H     ; legacy name: BM1 live RSX lower bound
LY_PDSS         EQU     LY_SYS-LY_HIST  ; default size: 192 owner + 12 metadata
LY_PD2          EQU     LY_SYS-12       ; immutable-location PD ABI 2 header
PW_BASE         EQU     01700H          ; transient reconstruction worker, never resident
PW_RECORD       EQU     PW_BASE+3      ; private BCST validator, IX=256-byte record
; -------------------------------------------------------------------------------
; Protected COM Handoff and Shared Filename State
; -------------------------------------------------------------------------------

  ; Protected COM handoff and shared filename state (checked by builders).
LY_COMSTART     EQU     LY_SYS+074H     ; protected COM handoff state
LY_COMDONE      EQU     LY_SYS+003H     ; protected COM return entry
LY_FCB          EQU     LY_FILE+109     ; shared filename FCB address
  ; During RSX transactions, its unused random-record bytes +33..35 hold a
  ; JP to a scratch-only worker. Shared streams use sequential I/O exclusively.

; Selected at profile preparation; default/native builds use the existing platform.
PL_M2           EQU     0
PL_ALTAIR       EQU     0
PL_CROM         EQU     0
PL_IMSAI        EQU     0
PL_XSUB         EQU     0               ; paired cpmsim DRI-compatible profile
PL_XRAM         EQU     0               ; checked cpmsim, native RSX boundary
PL_DRIX         EQU     PL_XSUB+PL_XRAM ; DRI gateway and warm hook handling
PL_LOCAL        EQU     0               ; paired cpmsim current drive/user only
PATHDEF         EQU     2-PL_LOCAL      ; active entries in the default search table
PL_WBW          EQU     0
PL_KP           EQU     0

; Fixed command-environment state above the BDOS stack. The image builder
; reserves this range independently of the stack, PDS and extension code.
PATHMAX         EQU     6
LY_LERR         EQU     LY_EXT-14       ; result + count + six DU pairs; no tail padding
LY_PATH         EQU     LY_LERR+1       ; count and six DU pairs; drive 0/user FF = current

; Existing resident instruction operands, fixed up once by cold composition.
; They double as private placement words; extens.mac asserts their locations.
RX_BASE         EQU     LY_EXT+0A3H    ; Function-182 CALL operand = manager base
RX_STACK        EQU     LY_EXT+065H    ; manager stack LD SP operand
RX_CALL         EQU     LY_EXT+06BH    ; manager CALL operand (RAM legacy path)
