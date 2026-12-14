#!/usr/bin/env python3
"""Stage 3 host model. No executable RSX conversion or guest installation."""
import argparse
import binascii
from dataclasses import dataclass, replace
from hashlib import sha256
import json
from pathlib import Path
import re
import struct

HEADER = struct.Struct('<4sBBBB8s16s16H')
EXPORT = struct.Struct('<4sBBHH')
IMPORT = struct.Struct('<4sBBH')
PROFILE = b'BCPM-STAGE3-LAB!'  # Deliberately distinct from any real OS build.
START, STOP = 0x3000, 0x6000
NONE = 0xffff
LEAF, CALLBACK = 0, 1
ANALYSIS_ONLY = 1
BANK0_BUDGET = 4096


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def word(data, at):
    return struct.unpack_from('<H', data, at)[0]


def put(data, at, value):
    struct.pack_into('<H', data, at, value)


def seal(data):
    result = bytearray(data)
    put(result, 62, 0)
    put(result, 62, binascii.crc_hqx(result, 0xffff))
    return bytes(result)


@dataclass(frozen=True)
class Module:
    name: str
    payload: bytes
    span: int
    policy: int = 0
    entry: int = 8
    init: int = NONE
    stop: int = NONE
    static: tuple = ()
    live: tuple = ()
    hooks: tuple = ()
    exports: tuple = ()
    imports: tuple = ()
    stack: int = 128

    def pack(self):
        directory = b''.join(struct.pack('<H', n) for n in self.static + self.live)
        directory += b''.join(bytes(pair) for pair in self.hooks)
        directory += b''.join(EXPORT.pack(*e) for e in self.exports)
        directory += b''.join(IMPORT.pack(*i) for i in self.imports)
        length = HEADER.size + len(directory) + len(self.payload)
        header = HEADER.pack(b'BRSX', 4, 64, self.policy, ANALYSIS_ONLY,
                             self.name.encode().ljust(8), PROFILE,
                             len(self.payload), self.span, self.entry, self.init, self.stop,
                             len(self.static), len(self.live), len(self.hooks),
                             len(self.exports), len(self.imports), self.stack,
                             0, 0, 0, length, 0)
        return seal(header + directory + self.payload)

    @property
    def metadata(self):
        return len(self.pack()) - len(self.payload)


def parse(data):
    require(64 <= len(data) <= 65535, 'length')
    (magic, version, size, policy, flags, stem, binding, code, span, entry,
     init, stop, ns, nl, nh, ne, ni, stack, r1, r2, r3, length, _) = HEADER.unpack_from(data)
    require((magic, version, size, flags) == (b'BRSX', 4, 64, ANALYSIS_ONLY), 'format')
    require(binding == PROFILE, 'binding')
    require(data == seal(data), 'crc')
    require(policy in (0, 1, 3) and not (r1 or r2 or r3), 'flags')
    require(re.fullmatch(rb'[A-Z0-9_]{1,8} *', stem), 'name')
    require(len(data) == length == 64 + 2*(ns+nl+nh) + ne*10 + ni*8 + code, 'length')
    require(0 < code <= span <= STOP-START and span % 256 == 0, 'allocation')
    require(entry < code and all(i == NONE or i < code for i in (init, stop)), 'entry')
    require(0 < stack <= 256 and nh <= 8 and ne <= 2 and ni <= 8, 'capacity')
    pos = 64

    def take(fmt, count):
        nonlocal pos
        end = pos + fmt.size * count
        values = tuple(fmt.iter_unpack(data[pos:end]))
        pos = end
        return values

    static = tuple(v for v, in take(struct.Struct('<H'), ns))
    live = tuple(v for v, in take(struct.Struct('<H'), nl))
    hooks = take(struct.Struct('BB'), nh)
    exports, imports = take(EXPORT, ne), take(IMPORT, ni)
    body = data[pos:]
    require(not live or policy == 1, 'live class')
    for slots in (static, live):
        require(tuple(sorted(slots)) == slots, 'order')
    union = sorted(static + live)
    require(all(i+1 < code for i in union) and
            all(a+1 < b for a, b in zip(union, union[1:])), 'fixup overlap or range')
    require(all(word(body, i) < span for i in static), 'static target')
    require(all(word(body, i) == 0 for i in live), 'live initializer')
    require(all(route in (LEAF, CALLBACK) for _, route in hooks), 'route')
    for group in (hooks, exports, imports):
        require(len({item[0] for item in group}) == len(group), 'duplicate')
    for key, *_ in exports + imports:
        require(key.strip() and re.fullmatch(rb'[A-Z ]{4}', key), 'service id')
    require(all(e[3] < code for e in exports), 'export bounds')
    return Module(stem.decode().rstrip(), body, span, policy, entry, init, stop,
                  static, live, hooks, exports, imports, stack)


@dataclass
class Allocation:
    module: Module
    base: int
    ram: bytearray

    def check_live(self):
        require(len(self.ram) == self.module.span, 'damaged extent')
        for i in self.module.static:
            require(word(self.ram, i) == self.base + word(self.module.payload, i),
                    'damaged static')
        for i in self.module.live:
            address = word(self.ram, i)
            require(address == 0 or
                    self.base <= address < self.base + self.module.span, 'foreign pointer')


def stage(module, base, retained=None):
    if retained is None:
        ram = bytearray(module.payload.ljust(module.span, b'\0'))
        for i in module.static:
            put(ram, i, base + word(ram, i))
    else:
        require(module.policy == 1 and retained.module == module, 'state mismatch')
        retained.check_live()
        ram = retained.ram.copy()
        for i in module.static + module.live:
            if word(ram, i):
                put(ram, i, word(ram, i) - retained.base + base)
    return Allocation(module, base, ram)


def registry(active):
    require(len(active) <= 4, 'provider limit')
    services, hooks = {}, set()
    for name, instance in active.items():
        module = instance.module
        for number, route in module.hooks:
            require(number not in hooks, 'numeric conflict')
            hooks.add(number)
        for key, major, minor, offset, caps in module.exports:
            require(key not in services, 'service conflict')
            services[key] = (name, major, minor, caps, instance.base + offset)
    if b'MCON' in services:
        require(services[b'MCON'][1:4] == (1, 0, 2), 'monitor platform')
    if b'TCAP' in services:
        require(b'MCON' in services and services[b'TCAP'][0] == services[b'MCON'][0]
                and services[b'TCAP'][1:3] == (2, 0), 'terminal pairing')
    pending = {}
    for name, instance in active.items():
        pending[name] = set()
        for key, major, minor, caps in instance.module.imports:
            require(key in services, 'missing dependency')
            owner, actual, level, bits, _ = services[key]
            require(actual == major and level >= minor and bits & caps == caps, 'incompatible')
            pending[name].add(owner)
    order = []
    while pending:
        ready = sorted(n for n, deps in pending.items() if deps <= set(order))
        require(ready, 'cycle')
        for name in ready:
            order.append(name)
            del pending[name]
    return services, order


def directory(active, generation, required):
    """Serialize the bank 0 view. Recipe offsets describe a logical byte stream."""
    services, _ = registry(active)
    slots = sorted(services)
    records = bytearray()
    offset = 0
    for index, (name, instance) in enumerate(active.items()):
        m = instance.module
        recipe = m.pack()[:m.metadata]
        records.extend(struct.pack('<8s8B8H', name.encode().ljust(8), 2, name in required,
                                   m.policy, 0, 0, len(m.hooks), len(m.exports), len(m.imports),
                                   instance.base, m.span, m.entry, m.init, m.stop, offset,
                                   len(recipe), binascii.crc_hqx(recipe, 0xffff)))
        offset += len(recipe)
        for number, route in m.hooks:
            records.extend(bytes((number, route, index, 0)))
        for key, major, minor, entry, caps in m.exports:
            records.extend(struct.pack('<4sBBHHBB', key, major, minor, instance.base+entry,
                                       caps, slots.index(key), index))
        for dep in m.imports:
            records.extend(IMPORT.pack(*dep))
    header = struct.pack('<4sI4BHH', b'BDIR', generation, len(active), len(services),
                         0, 0, 16+len(records), 0)
    result = bytearray(header + records)
    put(result, 14, binascii.crc_hqx(result, 0xffff))
    return bytes(result)


def space(active, packed):
    return dict(bank0_directory=len(packed),
                bank0_recipes=sum(a.module.metadata for a in active.values()),
                bank2_bytes=sum(a.module.span for a in active.values()))


class Manager:
    """One active root. Prepare a new root without writing the old one."""
    def __init__(self, required=(), budget=BANK0_BUDGET):
        self.budget = budget
        self.required = set(required)
        self.active = {}
        self.generation = 0
        self.packed = b''
        self.grants = {}
        self.busy = False

    def boot(self, required, defaults=()):
        # Each group is an ordered list of (manifest name, image) pairs.
        require(set(n for n, _ in required) == self.required, 'required missing')

        def attempt(group):
            for name, data in group:
                require(parse(data).name == name, 'manifest mismatch')
            return self.apply([data for _, data in group], cold=True)

        if defaults:
            # The required subset must boot independently of all defaults.
            Manager(self.required, self.budget).boot(required)
            try:
                return attempt(list(required) + list(defaults))
            except ValueError as error:
                return dict(attempt(required), defaults_rejected=str(error))
        return attempt(required)

    def apply(self, images, remove=(), *, reload=False, cold=False, warm=False, fault=''):
        require(not self.busy, 'busy')
        require(cold == (self.generation == 0), 'boot phase')
        require(not warm or not (images or remove or cold), 'warm mutation')
        pending = self.active.copy()
        occupied = []
        for name, a in self.active.items():
            high = a.base + a.module.span
            require(a.module.name == name and START <= a.base < high <= STOP
                    and a.base % 256 == 0 and all(high <= x or a.base >= y for x, y in occupied),
                    'damaged map')
            occupied.append((a.base, high))
            a.check_live()
        if self.generation:
            require(self.packed == directory(self.active, self.generation, self.required),
                    'damaged directory')
        changed = cold or warm
        for name in remove:
            require(name in pending and name not in self.required, 'required or absent')
            require(pending[name].module.policy != 3, 'cold only')
            del pending[name]
            changed = True
        seen = set()
        for data in images:
            module = parse(data)
            name = module.name
            require(name not in seen and name not in remove, 'duplicate action')
            seen.add(name)
            previous = self.active.get(name)
            if previous and not reload:
                require(previous.module == module, 'explicit replacement required')
                continue
            require(cold or (module.policy != 3 and
                             (not previous or previous.module.policy != 3)), 'cold only')
            if previous and name in self.required:
                require(previous.module.hooks == module.hooks and
                        [(k, ma, mi, cap) for k, ma, mi, _, cap in previous.module.exports] ==
                        [(k, ma, mi, cap) for k, ma, mi, _, cap in module.exports],
                        'required contract')
            base = next((b for b in range(START, STOP-module.span+1, 256)
                         if all(b+module.span <= lo or b >= hi for lo, hi in occupied)), None)
            require(base is not None, 'no contiguous extent')
            occupied.append((base, base+module.span))
            preserve = previous if previous and previous.module.policy == 1 else None
            pending[name] = stage(module, base, preserve)
            changed = True
        require(self.required <= pending.keys(), 'required missing')
        registry({n: a for n, a in pending.items() if n in self.required})
        if not changed:
            return None
        for a in pending.values():
            a.check_live()
        services, order = registry(pending)
        require(fault != 'prepare', 'prepare failed')
        require(self.generation < 0xffffffff, 'generation exhausted')
        packed = directory(pending, self.generation+1, self.required)
        old, new = space(self.active, self.packed), space(pending, packed)
        # Retained recipes are immutable and shared across directories.
        peak = old['bank0_directory'] + old['bank0_recipes'] if self.generation else 0
        peak += new['bank0_directory'] + sum(a.module.metadata for n, a in pending.items()
                                              if self.active.get(n) is not a)
        require(peak <= self.budget, 'bank 0 full')
        stats = dict(new, bank0_peak=peak, bank2_peak=sum(b-a for a, b in occupied),
                     bases={n: f'{a.base:04X}' for n, a in pending.items()},
                     prepare_order=order, services=len(services))
        require(fault != 'publish', 'prepublication failure')
        # No I/O or provider callbacks beyond this point.
        self.active, self.grants, self.packed = pending, {}, packed
        self.generation += 1
        return stats

    def lookup(self, key):
        services, _ = registry(self.active)
        require(key in services, 'absent')
        slot = sorted(services).index(key)
        self.grants[slot] = (self.generation, key)
        return slot

    def call(self, slot):
        require(slot in self.grants and self.grants[slot][0] == self.generation, 'revoked')
        return registry(self.active)[0][self.grants[slot][1]]

    def snapshot(self):
        return (self.generation, self.grants.copy(),
                [(n, a.base, a.module, bytes(a.ram)) for n, a in self.active.items()],
                self.packed)


def layouts(root):
    """Take sizes and relocation topology only from checked development carriers."""
    receipt = json.loads((root / 'build/carriers-results.json').read_text())
    require(receipt['profile'] == 'cpmsim-fullram', 'profile')
    modules, measurements = {}, {}
    for path, digest in sorted(receipt['artifacts'].items()):
        if not (path.startswith('build/rsx/') and path.endswith('.RSX')):
            continue
        data = (root / path).read_bytes()
        name = Path(path).stem
        require(sha256(data).hexdigest() == digest, 'input hash')
        flags, base, size, span, entry, init, stop, count, header, pay, rel, meta = (
            struct.unpack_from('<12H', data, 8))
        require(data[:5] == b'BRSX\x03' and data[32:40].rstrip() == name.encode()
                and header == pay == 512 and rel == 48 and rel+2*count <= pay
                and meta == pay+size and data[meta:meta+5] == b'BMET\x02'
                and meta+word(data, meta+8) == len(data), 'baseline layout')
        hooks, exports, live = [], [], ()
        pos = meta + 12
        bound = False
        for _ in range(data[meta+7]):
            kind, length = data[pos:pos+2]
            pos += 2
            value = data[pos:pos+length]
            pos += length
            if kind == 1:
                hooks.extend((z, CALLBACK if z in (198, 199) else LEAF) for z in value)
            elif kind == 2:
                exports.append(EXPORT.unpack(value))
            elif kind == 3:
                live = struct.unpack(f'<{length//2}H', value)
            else:
                require(kind == 4 and not bound and value in (
                    b'\x01\x00' + bytes(16),
                    b'\x01\x01' + bytes.fromhex(receipt['compatibility_id'])), 'baseline binding')
                bound = True
        require(bound and pos == len(data), 'baseline metadata')
        slots = struct.unpack_from(f'<{count}H', data, rel)
        body = bytearray(size)
        for i in slots:
            target = word(data, pay+i) - base
            require(0 <= target < span, 'baseline target')
            put(body, i, target)
        m = Module(name, bytes(body), span, flags & 3, entry, init, stop, slots,
                   live, tuple(hooks), tuple(exports))
        require(parse(m.pack()) == m, 'round trip')
        for address in (START, STOP-span):
            instance = stage(m, address)
            instance.check_live()
            require(all(word(instance.ram, i)-address == word(data, pay+i)-base
                        for i in slots), 'relocation')
        modules[name] = m
        measurements[name] = dict(input_sha256=digest, input_bytes=len(data),
                                  payload=size, bank2_bytes=span, static=count,
                                  workspace_targets=sum(word(body, i) >= size for i in slots),
                                  live=len(live), hooks=[n for n, _ in hooks],
                                  exports=[e[0].decode() for e in exports],
                                  recipe=m.metadata, logical_bytes=len(m.pack()),
                                  records=(len(m.pack())+127)//128)
    require(len(modules) == 13, 'baseline inventory')
    return modules, measurements


def exercise(modules, legacy):
    """Exercise transitions and insist that rejected changes preserve the old root."""
    checks, scenarios = {}, {}

    def reject(case, reason, action, manager=None):
        before = manager.snapshot() if manager else None
        try:
            action()
        except ValueError as error:
            require(str(error) == reason, (case, str(error)))
        else:
            raise AssertionError(f'unexpected success: {case}')
        if manager:
            require(before == manager.snapshot(), f'changed on rejection: {case}')
        checks[case] = reason

    def corrupt(data, where, reseal=True):
        changed = bytearray(data)
        changed[where] ^= 1
        return seal(changed) if reseal else bytes(changed)

    images = {k: m.pack() for k, m in modules.items()}
    echo, test, ansi = (modules[k] for k in ('ECHO', 'TEST', 'ANSI'))
    bad = corrupt(images['ANSI'], -1, False)
    for case, reason, raw in (
        ('legacy checked', 'format', legacy),
        ('binding', 'binding', corrupt(images['TEST'], 16)),
        ('crc', 'crc', bad),
        ('count', 'length', corrupt(images['TEST'], 42)),
        ('reserved', 'flags', corrupt(images['TEST'], 54)),
        ('truncated', 'length', seal(images['TEST'][:-1])),
        ('policy', 'flags', replace(test, policy=2).pack()),
        ('allocation', 'allocation', replace(test, span=257).pack()),
        ('entry', 'entry', replace(test, entry=17).pack()),
        ('stack', 'capacity', replace(test, stack=257).pack()),
        ('static outside', 'static target', replace(test, payload=b'\0\1'+bytes(15),
                                                     static=(0,)).pack()),
        ('order', 'order', replace(test, static=(4, 2)).pack()),
        ('end word', 'fixup overlap or range', replace(test, static=(16,)).pack()),
        ('live overlap', 'fixup overlap or range',
         replace(test, policy=1, static=(4,), live=(5,)).pack()),
        ('route', 'route', replace(echo, hooks=((199, 2),)).pack()),
        ('duplicate export', 'duplicate', replace(test, exports=test.exports*2).pack()),
        ('export range', 'export bounds',
         replace(test, exports=((b'TEST', 1, 0, 17, 1),)).pack()),
    ):
        reject(case, reason, lambda: parse(raw))

    required = [('FDF', images['FDF'])]
    system = Manager(['FDF'])
    reject('no required', 'required missing', lambda: system.boot([]), system)
    reject('wrong required', 'manifest mismatch',
           lambda: system.boot([('FDF', images['TEST'])]), system)
    fallback = Manager(['FDF'])
    scenarios['fallback'] = fallback.boot(required, [('TEST', images['TEST']), ('ANSI', bad)])
    require(list(fallback.active) == ['FDF'] and fallback.generation == 1, 'partial default')
    scenarios['cold'] = system.boot(required, [('ANSI', images['ANSI'])])
    prior = system.snapshot()
    require(system.apply([images['FDF']]) is None and prior == system.snapshot(), 'idempotence')
    reject('unload required', 'required or absent',
           lambda: system.apply([], ['FDF']), system)
    wrong = replace(modules['FDF'], hooks=()).pack()
    reject('lost required hook', 'required contract',
           lambda: system.apply([wrong], reload=True), system)
    reject('duplicate monitor', 'service conflict', lambda: system.apply([images['VT52']]), system)
    reject('wrong backend', 'monitor platform', lambda: system.apply([
        replace(ansi, name='ALT', exports=((b'MCON', 1, 0, 12, 1),)).pack()], ['ANSI']), system)
    reject('split personality', 'terminal pairing', lambda: system.apply([
        replace(ansi, name='MON', exports=ansi.exports[:1]).pack(),
        replace(ansi, name='CAP', exports=ansi.exports[1:]).pack()], ['ANSI']), system)
    reject('numeric conflict', 'numeric conflict',
           lambda: system.apply([replace(echo, hooks=((183, LEAF),)).pack()]), system)
    scenarios['optional'] = system.apply([images['ECHO'], images['TEST']])
    slot = system.lookup(b'TEST')
    require(system.call(slot)[0] == 'TEST', 'lookup')
    reject('fifth provider', 'provider limit', lambda: system.apply([images['NDR']]), system)
    system.busy = True
    reject('inside call', 'busy', lambda: system.apply([], ['ECHO']), system)
    system.busy = False
    for fault, reason in [('prepare', 'prepare failed'), ('publish', 'prepublication failure')]:
        reject(fault, reason, lambda: system.apply([images['VT52']], ['ANSI'], fault=fault), system)
        require(system.call(slot)[0] == 'TEST', 'lost grant')
    scenarios['replace'] = system.apply([images['VT52']], ['ANSI'])
    reject('old grant', 'revoked', lambda: system.call(slot), system)
    require(system.call(system.lookup(b'MCON'))[0] == 'VT52', 'monitor owner')
    grant = system.lookup(b'TEST')
    before = system.snapshot()
    scenarios['warm'] = system.apply([], warm=True)
    require(system.snapshot()[2] == before[2] and system.generation == before[0]+1, 'warm state')
    reject('warm grant', 'revoked', lambda: system.call(grant), system)
    require(system.call(system.lookup(b'TEST'))[0] == 'TEST', 'rediscovery')
    scenarios['detach'] = system.apply([], ['VT52'])
    reject('detached monitor', 'absent', lambda: system.lookup(b'MCON'), system)

    # The reference STATEFUL body declares one live word and an adjacent static word.
    state = Manager()
    state.boot([])
    scenarios['state_initial'] = state.apply([images['STATEFUL']])
    old = state.active['STATEFUL']
    require(old.module.live == (122,) and 124 in old.module.static, 'fixture layout')
    for at, value in ((122, old.base+134), (126, 5), (128, 0), (130, NONE), (132, 42)):
        put(old.ram, at, value)
    old.ram[134:138] = b'ABCD'
    alt = replace(old.module, stack=120).pack()
    reject('implicit update', 'explicit replacement required', lambda: state.apply([alt]), state)
    reject('different state image', 'state mismatch',
           lambda: state.apply([alt], reload=True), state)
    reject('move aborted', 'prepublication failure',
           lambda: state.apply([images['STATEFUL']], reload=True, fault='publish'), state)
    scenarios['state_move'] = state.apply([images['STATEFUL']], reload=True)
    moved = state.active['STATEFUL']
    require(moved.base != old.base and word(moved.ram, 122) == moved.base+134
            and word(moved.ram, 124) == moved.base+134 and moved.ram[126:] == old.ram[126:],
            'state movement')
    before = state.snapshot()
    state.apply([], warm=True)
    require(state.snapshot()[2] == before[2], 'warm mutable data')
    put(moved.ram, 122, 0)
    state.apply([images['STATEFUL']], reload=True)
    moved = state.active['STATEFUL']
    require(word(moved.ram, 122) == 0, 'null live')
    put(moved.ram, 122, moved.base + moved.module.span)
    reject('foreign live', 'foreign pointer', lambda: state.apply([], warm=True), state)
    put(moved.ram, 122, 0)
    put(moved.ram, 124, moved.base+1)
    reject('changed static', 'damaged static', lambda: state.apply([], warm=True), state)
    moved.base = STOP
    reject('extent overflow', 'damaged map', lambda: state.apply([], warm=True), state)

    fallback.packed = corrupt(fallback.packed, 18, False)
    reject('corrupt directory', 'damaged directory', lambda: fallback.apply([], warm=True), fallback)

    consumer = replace(echo, imports=((b'TEST', 1, 0, 1),))
    invalid_boot = Manager(['ECHO'])
    reject('required uses default', 'missing dependency',
           lambda: invalid_boot.boot([('ECHO', consumer.pack())], [('TEST', images['TEST'])]),
           invalid_boot)
    deps = Manager()
    deps.boot([])
    reject('missing', 'missing dependency', lambda: deps.apply([consumer.pack()]), deps)
    for case, imp in [('major', (2, 0, 1)), ('minor', (1, 1, 1)), ('caps', (1, 0, 2))]:
        invalid = replace(echo, imports=((b'TEST', *imp),))
        reject(case, 'incompatible', lambda: deps.apply([images['TEST'], invalid.pack()]), deps)
    left = replace(consumer, exports=((b'LEFT', 1, 0, 8, 0),))
    right = replace(test, imports=((b'LEFT', 1, 0, 0),))
    reject('cycle', 'cycle', lambda: deps.apply([left.pack(), right.pack()]), deps)
    scenarios['dependency'] = deps.apply([consumer.pack(), images['TEST']])
    require(scenarios['dependency']['prepare_order'] == ['TEST', 'ECHO'], 'provider order')
    reject('needed provider', 'missing dependency', lambda: deps.apply([], ['TEST']), deps)
    deps.apply([], ['ECHO', 'TEST'])
    locked = replace(test, policy=3).pack()
    reject('hot cold-only', 'cold only', lambda: deps.apply([locked]), deps)
    locked_set = Manager()
    locked_set.boot([], [('TEST', locked)])
    require('TEST' in locked_set.active, 'cold admission')
    reject('remove cold-only', 'cold only', lambda: locked_set.apply([], ['TEST']), locked_set)
    scarce = Manager(budget=256)
    scarce.boot([])
    reject('bank 0 pressure', 'bank 0 full', lambda: scarce.apply([images['ANSI']]), scarce)
    holes = Manager()
    holes.boot([])
    holes.apply([Module(n, bytes(9), 0x1000).pack() for n in ('A', 'B', 'C')])
    holes.apply([], ['A', 'C'])
    reject('fragmentation', 'no contiguous extent',
           lambda: holes.apply([Module('D', bytes(9), 0x1100).pack()]), holes)
    return scenarios, checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path, help='prepared cpmsim-fullram/z80pack root')
    root = parser.parse_args().workspace
    revision = json.loads((root / 'profile-state.json').read_text())['source']['revision']
    modules, measurements = layouts(root)
    scenarios, checks = exercise(modules, (root / 'build/rsx/ECHO.RSX').read_bytes())
    print(json.dumps(dict(source_revision=revision, profile='cpmsim-fullram',
                          model_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                          bank0_metadata_budget=BANK0_BUDGET, bank2_region=[START, STOP],
                          modules=measurements, scenarios=scenarios, rejected=checks),
                     indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
