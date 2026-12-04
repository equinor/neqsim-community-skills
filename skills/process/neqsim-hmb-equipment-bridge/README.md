# neqsim-hmb-equipment-bridge

Heat-and-mass-balance to NeqSim equipment bridge for early-phase sizing. See `SKILL.md`.

- `src/hmb_equipment_bridge/records.py` - pure-Python records from a UniSim extraction (tested without a JVM)
- `src/hmb_equipment_bridge/bridge.py` - NeqSim units, run and SIZED EquipmentList rows (needs jpype + NeqSim)
