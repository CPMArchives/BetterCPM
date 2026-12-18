# Writing a BetterCP/M Banked service

BetterCP/M Banked 1.0 supports the cpmsim BRSX 4 leaf profile. A leaf is a
routine called by a client through a common entry point. It runs in
private bank 2 and returns directly to the OS. This profile supports
up to seven optional leaves alongside NDR. The contract below is frozen for Banked 1.0.

## Build outside the OS tree

Copy this directory to a fresh working directory. Use Udo Munk's
z80asm, Python 3 and cpmtools. The example uses only these files to
build the client and provider. Set `image` to an absolute path to a
fresh Stage 6 default CCP image directory with its matching map.
Run the following in the copied directory, with the simulator stopped.

```sh
z80asm -fb -ocounter.bin counter.mac
z80asm -fb -oCOUNT.COM client.mac
python3 -B leaf.py pack COUNTER TICK counter.bin COUNTER.RSX --fixup 1
mkdir disks
cp "$image"/drive?.dsk disks/
cpmcp -T raw -f banked disks/driveb.dsk COUNT.COM 31:COUNT.COM
cpmcp -T raw -f banked disks/driveb.dsk COUNTER.RSX 31:COUNTER.RSX
"$sim" -z -m 00 -d disks
```

Use the supplied diskdefs only with the reference B disk (MMF017).
Set `sim` to the absolute cpmsim executable path. Press Return to boot
and try the following at B31.

| Command | Expected result |
| --- | --- |
| `COUNT` | Service unavailable |
| `RSX COUNTER.RSX` | RSX updated |
| `RSX /L` | NDR and TICK 1.0 |
| `COUNT` twice | 01 then 02 |
| `RSX COUNTER.RSX R` | Reload the identical image on another page |
| `COUNT` | 03 |
| `RSX /U` | Remove the optional leaf and discard its state |
| `COUNT` | Service unavailable |
| `B0:EXIT` | Stop the simulator |

The client increments the byte at the start of private workspace. It
prints two hexadecimal digits. Change the four-letter ID in client.mac
and the pack command together to try your own service. Each installation
or preserving reload consumes one of seven public slots until a cold
restart. Removal leaves the old slot retired.

## Run two services together

Starting with a fresh disk set containing COUNT.COM and COUNTER.RSX,
build [double.mac](double.mac) and a second client in the copied SDK.
Stop the simulator before copying files.

```sh
z80asm -fb -odouble.bin double.mac
sed 's/TICK/STEP/g' client.mac > step.mac
z80asm -fb -oDOUBLE.COM step.mac
python3 -B leaf.py pack DOUBLE STEP double.bin DOUBLE.RSX --fixup 1
cpmcp -T raw -f banked disks/driveb.dsk DOUBLE.COM 31:DOUBLE.COM
cpmcp -T raw -f banked disks/driveb.dsk DOUBLE.RSX 31:DOUBLE.RSX
"$sim" -z -m 00 -d disks
```

| Command | Expected result |
| --- | --- |
| `RSX COUNTER.RSX` then `RSX DOUBLE.RSX` | Both installations succeed |
| `RSX /L` | NDR, TICK and STEP |
| `COUNT` then `DOUBLE` | 01 then 02 |
| `RSX /U` | RSX rejected. Choose a service ID when several are loaded. |
| `RSX DOUBLE.RSX R` then `DOUBLE` | STEP relocates and returns 04 |
| `RSX /U TICK` | Only TICK retires |
| `COUNT` then `DOUBLE` | Service unavailable, then 06 |

Use the ID displayed by `RSX /L` for removal. Both the module name and
service ID must be unique among active providers. The seven slots count
successful admissions, including preserving reloads. Only cold boot
reclaims retired slots. The limit also includes any pinned cold provider.

## Install at cold boot

Use a separate copy. The installer creates a new disk, checks the input
against the original map and refuses to overwrite an existing output.
Keep the original image directory intact.

```sh
python3 -B leaf.py pack COUNTER TICK counter.bin COLD.RSX --fixup 1 --cold
mkdir cold
cp "$image"/drive[b-p].dsk cold/
python3 -B leaf.py install "$image/drivea.dsk" "$image/map.json" COLD.RSX cold/drivea.dsk
cpmcp -T raw -f banked cold/driveb.dsk COUNT.COM 31:COUNT.COM
"$sim" -z -m 00 -d cold
```

The installer writes the 128-byte carrier into reserved raw record 349
of physical unit zero. Normal boot admits it before starting the CCP.
COUNT works immediately. Removal and replacement are refused. Recovery
M skips it for one boot. A cold restart resets the counter. An invalid
optional carrier prints `RSX rejected` and leaves NDR available.

## Declare a dependency

This variation gives STEP a requirement for TICK 1.2 or later within
major version 1. It requires bits 0 and 15. TICK 1.3 provides those bits
and bit 1. Use a fresh disk copy and the COUNT and DOUBLE clients above.
Build the carriers in an empty output directory with a copy of the SDK.

```sh
z80asm -fb -ocounter.bin counter.mac
z80asm -fb -ostep.bin dependent.mac
python3 -B leaf.py pack COUNTER TICK counter.bin COUNTER.RSX --fixup 1 --minor 3 --caps 0x8003
python3 -B leaf.py pack DOUBLE STEP step.bin DOUBLE.RSX --fixup 1 --require TICK=1.2/0x8001
```

Copy both carriers and clients to user 31 on B as above. At B31, try
`RSX DOUBLE.RSX` first. It should fail. Load `RSX COUNTER.RSX` and repeat
`RSX DOUBLE.RSX`. Both now succeed. Try `RSX /U TICK`. The manager refuses
because STEP still needs TICK. Reloading the same TICK with
`RSX COUNTER.RSX R` is safe. To remove both, use `RSX /U STEP` first
and then `RSX /U TICK`.

Each `--require ID=major.minor[/mask]` declares a condition for loading and
keeping the provider. The mask defaults to zero. Imports give the loader
no permission to auto-load a file or to allow a nested service call.
[dependent.mac](dependent.mac) still computes its own result. Its one
import leaves 44 bytes of payload, so it uses `LD HL,44` for its private
byte. A cold-only carrier can require the fixed NDR service with the
image's matching major ABI, minor zero and no capability bits.

## Build a four-record service and install a group

The [CRC example](crc.mac) contains a 256-byte lookup table. Its
[client](crc-client.mac) passes one byte per call and keeps the running
CRC-8/SMBUS value in the transient. The service returns a table lookup.
This demonstrates a provider that would never fit the original record.

In a fresh copy of this directory, with a clean disk set as above, run

```sh
z80asm -fb -otick.bin counter.mac
z80asm -fb -ocheck.bin crc.mac
z80asm -fb -oCOUNT.COM client.mac
z80asm -fb -oCRC.COM crc-client.mac
python3 -B leaf.py pack COUNTER TICK tick.bin COUNTER.RSX --fixup 1
python3 -B leaf.py pack LINKED HASH check.bin LINKED.RSX --fixup 1 --large --require TICK=1.0
python3 -B leaf.py group PAIR.RSG COUNTER.RSX LINKED.RSX
for file in PAIR.RSG COUNT.COM CRC.COM; do
    cpmcp -T raw -f banked disks/driveb.dsk "$file" "31:$file"
done
```

TICK is a demonstration dependency. HASH uses no nested calls. To
install HASH alone, omit `--require TICK=1.0` and copy the resulting
RSX file to the disk. For the grouped example, boot and try these steps.

| Command | Expected result |
| --- | --- |
| `RSX PAIR.RSG` | TICK and HASH appear together |
| `CRC 123456789` | F4 CRC-8 |
| `COUNT` | 01 counter |
| `RSX PAIR.RSG R` | Relocate both services |
| `COUNT` | 02 counter |
| `RSX /U TICK` | Refused while HASH is present |
| `RSX /U HASH` followed by `RSX /U TICK` | Both removals succeed |

Supply two to seven distinct on-demand modules in dependency order.
Every member must fit the remaining admission budget. A single request
either installs all new members or reloads all identical members with
their state. An error leaves the preceding set and slot budget intact.
Remove consumers individually before their providers. The loader never
chooses an installation order or loads additional files for you.

## Banked 1.0 interface

[client.mac](client.mac) uses Function 182 with DE pointing to a 20-byte
request. Bytes 0–3 are 1,20,0,0. Supply the four-byte uppercase service
ID at 4, required major at 8, minimum minor at 9 and a little-endian
capability mask at 10–11. Zero the remaining bytes. A zero status in A grants the entry in HL for this transient.
Resolve again after a change or a program return. Pass one byte in E.
The call returns A=0 and the provider's HL result. FFh means refused.

You can reuse a grant for several calls in one transient while the
registry is unchanged. Save the gate address before calling because HL
holds the result on return. See the [two-call client](../../tools/fixtures/banked-rsx-twice.mac).

Each ordinary call checks the grant, live slot, page and entry offset.
It trusts resident code between full checks. Warm boot still checks the
directory, code and dependency graph. Damage to a provider can affect a
result before that check runs. Recovery cannot reverse side effects.
See the [dispatch measurements and fault cases](../../docs/engineering/2.0-STAGE-6.md#verification-cost).

[counter.mac](counter.mac) begins at relative offset zero. The one
16-bit self-reference starts at byte 1 of `LD HL,52`. [leaf.py](leaf.py)
pads this example to 52 bytes, so offset 52 identifies the first byte of
128 bytes of zero-initialized mutable state. Use relative branches.
Keep stack use within 64 bytes below the SP received on entry. Include
all pushes, local storage and return addresses from calls you make.
Restore that SP before RET. The manager's own return address is already
on the stack when you enter. Do not call BDOS, BIOS
or another provider, change interrupt state or mapping, or retain pointers
into a caller's memory. This is trusted native Z80 code. The loader checks
format and integrity and cannot enforce arbitrary instruction behaviour.

Both formats use the BRSX 4 header with one static relocation, one
export, up to five
distinct imports, no hooks and no live pointers. The 76-byte prefix
contains the fixup offset and export descriptor. Each eight-byte import
adds a four-byte padded ID, major, minimum minor and 16-bit required
mask. For N imports, code begins at byte 76 + 8N. Each import
costs eight bytes of the payload budget. The workspace has 128 bytes.

| Binding | Records | Payload before imports | Workspace offset | Allocation |
| --- | ---: | ---: | ---: | ---: |
| `BCPM-CPMSIM-LF01` | 1 | 52 | 128 | 256 |
| `BCPM-CPMSIM-LF02` (`--large`, on demand only) | 4 | 436 | 512 | 768 |

The fixup
word and its target use offsets relative to the start of the payload.
Existing zero-import carriers retain their encoding.
Policy 1 allows an identical-image preserving reload. Policy 3 pins a
cold installation. Use uppercase A–Z names of 1–8 letters and service IDs
of 1–4 letters. NDR is reserved. Version defaults to 1.0. Use
`--major` and `--minor` to set it. This trial cannot load Standard 1.x
RSX files directly. Port the source to the applicable Banked interface.
