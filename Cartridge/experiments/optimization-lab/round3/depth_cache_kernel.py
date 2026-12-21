"""Native bounded exact quotient recurrence versus independent full division.

These are standalone SM83 kernel timings without LCD/IRQs, not game FPS.
The adapter caches one segment only; every segment resets its cache.
"""
from pathlib import Path
import hashlib
import json
import random
import re
import statistics
import struct
import subprocess
import sys
from collections import Counter
from pyboy import PyBoy

ROOT = Path(__file__).resolve().parents[3]
FAST_U8 = '--fast-u8' in sys.argv
OUT = ROOT / ('build/optimization-lab/round3/depth-cache-u8-kernel' if FAST_U8 else
              'build/optimization-lab/round3/depth-cache-kernel')
OUT.mkdir(parents=True, exist_ok=True)
helper = (ROOT/'experiments/optimization-lab/round2/ray_native.inc').read_text()
helper = helper.replace('static uint16_t source_ray_depth', 'uint16_t source_ray_depth')
source = '''#include <gb/gb.h>
#include <gb/cgb.h>
#include <stdint.h>
#include <stddef.h>
#define NAKED __naked
#include "shore_divide.inc"
#include "source_math.inc"
typedef struct {uint8_t a[0x75];uint8_t side;uint8_t b[0xc8-0x76];int32_t along,across,numerator,denominator;} SourceState;
#define S ((SourceState*)0xa400u)
typedef struct {uint32_t denominator,remainder;uint16_t quotient;uint8_t valid;} Cache;
typedef char CacheABI[(sizeof(Cache)==11u && offsetof(Cache,denominator)==0u &&
 offsetof(Cache,remainder)==4u && offsetof(Cache,quotient)==8u &&
 offsetof(Cache,valid)==10u)?1:-1];
#define C ((volatile Cache*)0xa700u)
'''+helper+'''
int32_t cache_product(int16_t q,int16_t delta) NAKED {
 q;delta;
 __asm
  ld a,d
  or a
  jp nz,_source_multiply16
  ld a,e
  ld (#0xaf3c),a
  ld a,c
  ld (#0xaf38),a
  ld a,b
  ld (#0xaf39),a
  xor a
  ld (#0xaf3a),a
  ld (#0xaf3b),a
  ld a,(#0xaf3c)
  ld c,a
  ld b,#8
  ld de,#0
  ld hl,#0
53601$:
  add hl,hl
  rl e
  rl d
  sla c
  jr nc,53602$
  ld a,(#0xaf38)
  add a,l
  ld l,a
  ld a,(#0xaf39)
  adc a,h
  ld h,a
  ld a,e
  adc a,#0
  ld e,a
  ld a,d
  adc a,#0
  ld d,a
53602$:
  dec b
  jr nz,53601$
  ld b,h
  ld c,l
  ret
 __endasm;
}
uint16_t cached_depth(void) {
    int32_t raw=S->denominator;
    uint32_t d,delta,r,p;
    int32_t product;
    uint16_t q;
    uint8_t down,corrections;
    if(raw<=0) {C->valid=0; return 0;}
    d=(uint32_t)raw;
    for(uint8_t shift=0;shift<S->side;++shift)d>>=1;
    if(!d) {C->valid=0; return 0;}
    if(C->valid) {
        q=C->quotient;
        r=C->remainder;
        if(d==C->denominator) return q ? q : 1;
        down=d<C->denominator;
        delta=down ? C->denominator-d : d-C->denominator;
        if(delta<=32767u) {
            product=MULTIPLY((int16_t)q,(int16_t)delta);
            p=(uint32_t)product;
            corrections=0;
            if(!down && r<p) {
                /* Signed residual is negative, with magnitude <=2^30. */
                p-=r;
                while(p && q && corrections<2) {
                    --q; ++corrections;
                    if(p<=d) {r=d-p;p=0;} else p-=d;
                }
                if(p) goto fallback;
            } else {
                r=down ? r+p : r-p;
                while(r>=d && q<32767u && corrections<2) {
                    ++q; ++corrections; r-=d;
                }
                if(r>=d) goto fallback;
            }
            C->denominator=d;C->quotient=q;C->remainder=r;
            return q ? q : 1;
        }
    }
fallback:
    q=source_ray_depth();
    C->valid=q!=0;
    if(q) {
        C->denominator=d;
        C->quotient=(uint32_t)S->numerator<d ? 0 : q;
        C->remainder=*(uint32_t*)0xaf28u;
    }
    return q;
}
void main(void) {__asm di
 ld sp,#0xcff0
 __endasm;
 DISPLAY_OFF;cpu_fast();ENABLE_RAM;SWITCH_RAM(3);*(uint8_t*)0xc110=113;
 while(1)if(*(volatile uint8_t*)0xc110==1){
 if(*(uint8_t*)0xc127) *(uint16_t*)0xc128=cached_depth();
 else *(uint16_t*)0xc128=source_ray_depth();
 *(volatile uint8_t*)0xc110=165;}}
'''
source = source.replace('MULTIPLY', 'cache_product' if FAST_U8 else 'source_multiply16')
(OUT/'probe.c').write_text(source)
rom = OUT/'probe.gbc'
lcc = str(Path.home() / 'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin/lcc')
command = [lcc, '-Wl-j', '-Wf--std-sdcc11', '-Wf--max-allocs-per-node', '-Wf50000',
           '-I'+str(ROOT/'plugins/phobos/engine/include'), '-Wm-yt0x1e', '-Wm-yo4', '-Wm-ya4',
           '-Wm-yC', '-o', str(rom), str(OUT/'probe.c')]
result = subprocess.run(command, capture_output=True, text=True)
(OUT/'compile.log').write_text(result.stdout+result.stderr)
assert result.returncode == 0, result.stdout+result.stderr
symbols = {k:int(v,16) for k,v in re.findall(r'^DEF (\S+) (0x\w+)$', rom.with_suffix('.noi').read_text(), re.M)}
g = PyBoy(str(rom), window='null')
g.set_emulation_speed(0)
for _ in range(400):
    g.tick(1, False)
    if g.memory[0xc110] == 113:
        break
else:
    raise AssertionError('boot')
timings = {0:[], 1:[]}
active, returns = {}, []
coverage = Counter()
native_state_checks = 0
last_audit = None


def entered(mode):
    def callback(_):
        if active:
            # cached_depth may call the original divider; only outer entry counts.
            assert mode == 0 and active['mode'] == 1
            active['nested_legacy_calls'] += 1
            return
        sp = g.register_file.SP
        pc = int.from_bytes(g.memory[sp:sp+2], 'little')
        active.update(mode=mode, sp=sp, cycles=g._cycles(), nested_legacy_calls=0)
        def done(_):
            global last_audit
            assert g.register_file.SP == active['sp']+2
            timings[mode].append(g._cycles()-active['cycles'])
            last_audit = dict(nested_legacy_calls=active['nested_legacy_calls'])
            active.clear()
        site = (0, pc)
        g.hook_register(*site, done, None)
        returns.append(site)
    return callback


for mode, name in [(0, 'source_ray_depth'), (1, 'cached_depth')]:
    address = symbols['_'+name]
    g.hook_register(address>>16, address&65535, entered(mode), None)


def call(mode, n, d, shift, reset):
    global native_state_checks
    assert 0 <= n <= 2147483647 and -2147483648 <= d <= 2147483647
    before = bytearray([0xa5]*256)
    before[0x75] = shift
    struct.pack_into('<ii', before, 0xd0, n, d)
    g.memory[3,0xa400:0xa500] = list(before)
    g.memory[3,0xa6ff] = 0xd3
    g.memory[3,0xa70b] = 0x79
    if reset:
        g.memory[3,0xa70a] = 0
    cache_before = struct.unpack('<IIHB', bytes(g.memory[3,0xa700:0xa70b]))
    g.memory[0xc127] = mode
    g.memory[0xc110] = 1
    old = len(timings[mode])
    for _ in range(40):
        g.tick(1, False)
        if g.memory[0xc110] == 165:
            break
    else:
        raise AssertionError(('timeout', mode))
    assert not active and len(timings[mode]) == old+1
    assert bytes(g.memory[3,0xa400:0xa500]) == before
    assert (g.memory[3,0xa6ff],g.memory[3,0xa70b]) == (0xd3,0x79)
    g.hook_deregister(*returns.pop())
    out = int.from_bytes(g.memory[0xc128:0xc12a], 'little')
    normalized = d>>shift if d>0 else 0
    expected = n//normalized if normalized else 0
    expected = max(1, expected) if normalized and expected<32768 else 0
    assert out == expected, (mode,n,d,shift,out,expected)
    if mode == 1:
        valid = bool(normalized and n//normalized < 32768)
        state = struct.unpack('<IIHB', bytes(g.memory[3,0xa700:0xa70b]))
        assert state[3] == valid, (n,d,shift,state,valid)
        if valid:
            assert state == (normalized,n%normalized,n//normalized,1), (n,d,shift,state)
            native_state_checks += 1
        old_d,old_r,old_q,old_valid = cache_before
        corrections = None
        if not normalized:
            path = 'invalid-denominator'
            fallback = 0
        elif not old_valid:
            path = 'invalid-prior-full-division'
            fallback = 1
        elif normalized == old_d:
            path = 'same-denominator'
            fallback = 0
        elif abs(normalized-old_d) > 32767:
            path = 'delta-guard-full-division'
            fallback = 1
        else:
            corrections = abs(n//normalized-old_q)
            if corrections > 2 or n//normalized >= 32768:
                path = 'correction-limit-full-division'
                fallback = 1
            else:
                path = 'recurrence-'+str(corrections)+'-corrections'
                fallback = 0
        assert last_audit['nested_legacy_calls'] == fallback, (path,n,d,shift,last_audit)
        coverage[path] += 1
        coverage['valid-depth' if valid else 'invalid-depth'] += 1
        if normalized and n//normalized >= 32768:
            coverage['quotient-overflow'] += 1
        call.last = dict(numerator=n,denominator=d,shift=shift,path=path,
                         normalized_denominator=normalized,valid=valid,
                         exact_quotient=n//normalized if normalized else None,
                         quotient_corrections=corrections,
                         nested_legacy_calls=last_audit['nested_legacy_calls'],
                         cache_before=list(cache_before),cache_after=list(state))
    return timings[mode][-1]


observed = json.loads((ROOT/'build/optimization-lab/round3/depth-reuse/report.json').read_text())
observed_payload = ROOT/'build/optimization-lab/round3/depth-reuse/report.json'
records = []
for scene in observed['records']:
    totals = [0,0]
    previous = None
    for row in scene['calls_detail']:
        segment = row['segment']
        for mode in (0,1):
            totals[mode] += call(mode,row['numerator'],row['denominator'],row['shift'],segment!=previous)
        previous = segment
    records.append(dict(scene=scene['name'],calls=scene['calls'],baseline_cycles=totals[0],
                        cached_cycles=totals[1],reduction_percent=100*(totals[0]-totals[1])/totals[0]))
observed_coverage = dict(coverage)
coverage.clear()

# Full signed32-positive numerator domain; normalized-zero and invalid rays,
# quotient overflow, tiny/huge/nonmonotonic steps, repeated denominators.
rng = random.Random(0xcac4e)
random_calls = 0
for span in range(600):
    n = rng.randrange(2147483648)
    shift = rng.choice([0,1,5,10,20,31,32,63])
    d = rng.randrange(-2147483648,2147483648)
    for column in range(20):
        if column:
            d = max(-2147483648,min(2147483647,d+rng.choice([0,-32767,-1,1,32767,100000,-100000])))
        call(1,n,d,shift,column==0)
        random_calls += 1
random_coverage = dict(coverage)
coverage.clear()
# Directed valid spans prove branches that the random distribution can miss.
# Every value is still a native call; no host replacement supplies its answer.
targeted = [
 ('same-denominator',1000,0,[100,100]),
 ('zero-correction',1000,0,[101,102]),
 ('one-correction',1000,0,[100,111,100]),
 ('two-corrections',1000,0,[100,125,100]),
 ('more-than-two-corrections',1000,0,[100,200,100]),
 ('large-delta-guard',1000000000,0,[1000000,1040000,1000000]),
 ('zero-quotient',1,0,[100,101,1]),
 ('zero-numerator',0,0,[100,1]),
 ('quotient-maximum',32767,0,[1,2,1]),
 ('quotient-overflow',32768,0,[2,1,2]),
 ('numerator-maximum',2147483647,0,[65537,65536,65535,2147483647]),
 ('shifted-truncation',1048576,2,[4096,4100,4095,4092]),
 ('invalid-reset',1000,0,[0,100,-1,100]),
 ('normalized-zero',1000,32,[2147483647,1]),
]
targeted_records=[]
for name,n,shift,denominators in targeted:
    calls=[]
    for index,d in enumerate(denominators):
        cycles=call(1,n,d,shift,index==0)
        calls.append(dict(cycles=cycles,**call.last))
    targeted_records.append(dict(name=name,calls=calls))
for required in ['recurrence-0-corrections','recurrence-1-corrections',
                 'recurrence-2-corrections','correction-limit-full-division',
                 'delta-guard-full-division','quotient-overflow','same-denominator']:
    assert coverage[required] > 0, (required,coverage)
targeted_coverage=dict(coverage)
g.stop(save=False)
report = dict(status='PASS',method=__doc__,rom_sha256=hashlib.sha256(rom.read_bytes()).hexdigest(),
              source_sha256=hashlib.sha256(source.encode()).hexdigest(),
              observed_input_payload_sha256=hashlib.sha256(observed_payload.read_bytes()).hexdigest(),
              observed_game_rom_sha256=observed['sha256'],
              records=records,random_native_calls=random_calls,native_returns=sum(map(len,timings.values())),
              observed_coverage=observed_coverage,random_coverage=random_coverage,
              targeted_native_calls=sum(len(r['calls'])for r in targeted_records),
              targeted_coverage=targeted_coverage,targeted_records=targeted_records,
              valid_native_cache_states_checked=native_state_checks,
              stack_preserved=True,source_inputs_preserved=True,cache_canaries_preserved=True,
              limitations=['Standalone interrupts/LCD disabled; no renderer/FPS claim.',
                           'Cache reset and constant numerator/shift per span are a caller contract.',
                           'Per-segment valid-byte reset and caller dispatch/input staging are outside the timed function interval; real integration adds their cost.',
                           'Native entry-to-return hooks observe the function body, including RET but excluding its caller CALL instruction.',
                           'Random testing samples the nonnegative signed32 numerator range; it is not exhaustive. Distribution and directed branch receipts are reported separately.',
                           'At most two quotient corrections; all other inputs use the exact legacy divider.'])
(OUT/'report.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
