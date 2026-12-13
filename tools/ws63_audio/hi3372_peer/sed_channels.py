"""Pure 2.4 GHz channel-set conversions shared by G readout and T replay."""

# T/XS 10002 V2.2.0 table 45: physical 0..75, not RF 0..75.
RF = tuple(i for i in range(1, 78) if i != 22)
TWO_MHZ = sum(1 << i for i, rf in enumerate(RF) if rf % 2 == 0)


def projections(parent):
    # bmic 79ff4ed4, 0x3c652 and 0x3611c. The latter merges the previous
    # physical bit, plus the upper edge neighbour at physical 19 and 74.
    # These are alternatives, not a standard rule for merging measurements.
    edges = (1 << 19) | (1 << 74)
    return {'and': parent & TWO_MHZ,
            'merge': (parent | parent << 1 | (parent >> 1 & edges)) & TWO_MHZ}


def as_hex(bits):
    return bits.to_bytes(10, 'little').hex()


def snapshot(parent, child):
    """Only the low 76 physical bits participate in 2.4 GHz comparisons."""
    mask = (1 << len(RF)) - 1
    p, c = parent & mask, child & mask
    candidates = dict(full=p, **projections(p))
    return dict(scope='G TXPD constructor only. No active branch, transition or air verdict.',
                offsets=[28,30,32,118,120], parent=as_hex(p), child=as_hex(c),
                parent_upper=parent >> 76, child_upper=child >> 76,
                parent_candidates={k:as_hex(v) for k,v in candidates.items()},
                equal_nonempty=[k for k,v in candidates.items() if v and c == v],
                outside_2mhz=as_hex(c & ~TWO_MHZ))
