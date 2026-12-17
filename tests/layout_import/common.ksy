meta:
  id: common_layout
  endian: le
types:
  housekeeping:
    seq:
      - id: voltage_mv
        type: u2
        doc: '[mV]'
      - id: temperature_c
        type: s1
        doc: '[degC]'
      - id: state
        type: b2
      - id: reserved
        type: b6
      - id: cell_mv
        type: u2
        repeat: expr
        repeat-expr: 3
        doc: '[mV]'
