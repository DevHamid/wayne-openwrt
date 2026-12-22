// Run with the target's ucode. This suite opens no QRTR/QMI sockets.
import { parse_cell, parse_mode, parse_rf, parse_uim, lte_frequency, plan_change, make_status } from '../overlay-openwrt/usr/lib/wayne/radio-lib.uc';
let checks = 0;
function check(condition, label) { if (!condition) die(label); checks++; };
let c = parse_cell('cell type: lte, serving: yes, tac: 1D1C, ci: 459D721, physical ci: 2C, earfcn: 500, rsrp: -104.200000, rsrq: -10.900000');
check(c.cell_id == 72996641 && c.pci == 44 && c.tac == 7452, 'MM hex decoding');
check(c.earfcn == 500 && c.rsrp == -104.2, 'MM decimal decoding');
check(parse_cell('cell type: lte, ci: FFFFFFFF, physical ci: FFFF').cell_id == null, 'invalid global CI');
check(parse_cell('cell type: lte, physical ci: FFFF').pci == null, 'invalid LTE PCI');
check(lte_frequency(500).downlink_mhz == 2160 && lte_frequency(500).uplink_mhz == 1970, 'carrier frequency');
check(lte_frequency(38750).band == 'eutran-40' && lte_frequency(65535) == null, 'TDD and unknown channels');
check(parse_mode('allowed: 2g, 3g, 4g; preferred: 4g').value == '2g|3g|4g;4g', 'mode parser');
let rf = parse_rf("Radio Interface: 'lte'\nActive Band Class: 'eutran-1'\nActive Channel: '500'\n");
check(rf.band == 'eutran-1' && rf.channel == 500, 'RF parser');
let uim = parse_uim("Primary GW: slot '1', application '1'\nSlot [1]:\nCard state: 'present'\nApplication [1]:\nApplication type: 'usim (2)'\nApplication state: 'ready'\nApplication ID: SECRET\nSlot [2]:\nCard state: 'present'\nApplication [1]:\nApplication type: 'usim (2)'\nApplication state: 'detected'\n");
check(length(uim.slots) == 2 && uim.primary_gw_slot == 1, 'two SIM inventory');
check(uim.slots[1].applications[0].state == 'detected', 'secondary SIM state');
check(index(sprintf('%J', uim), 'SECRET') < 0, 'SIM identifiers excluded');
let g = { plugin: 'qcom-soc', state: 'registered', 'supported-bands': ['eutran-1','eutran-3'],
	'supported-modes': ['allowed: 2g, 3g, 4g; preferred: 4g'] };
check(plan_change(g, 'bands', 'eutran-1')[0] == '--set-current-bands=eutran-1', 'native band argv');
check(length(plan_change(g, 'modes', '2g|3g|4g;4g')) == 2, 'native mode argv');
let invalid = [['bands','eutran-1;reboot'], ['bands','eutran-99'], ['bands',''],
	['bands','eutran-1|eutran-1'], ['modes','4g;none'], ['sim','2'], ['frequency','500']];
for (let i = 0; i < length(invalid); i++) {
	let refused = false;
	try { plan_change(g, invalid[i][0], invalid[i][1]); } catch (e) { refused = true; }
	check(refused, 'refuse invalid control ' + i);
}
g.state = 'connected';
check(length(plan_change(g, 'bands', 'eutran-1')) == 1, 'connected modem stays settable');
g.state = 'connecting';
let blocked = false;
try { plan_change(g, 'bands', 'eutran-1'); } catch (e) { blocked = true; }
check(blocked, 'transient attach refusal');
check(make_status({ generic: { plugin: 'qcom-soc', state: 'connected' } }, {}, [], '', { slots: [] }).state_settable == true, 'status publishes settable state');
check(make_status({ generic: { plugin: 'qcom-soc', state: 'connecting' } }, {}, [], '', { slots: [] }).state_settable == false, 'status refuses transient attach');
print('PASS native ucode checks=', checks, '; sockets opened=0\n');
