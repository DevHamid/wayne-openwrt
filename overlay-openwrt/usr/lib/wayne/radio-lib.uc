// Pure parsing/validation shared by the collector and control backend.
// ModemManager serializes LTE CI, TAC and physical CI in HEX, EARFCN in decimal.
export function parse_cell(line) {
	let fields = {};
	let parts = split(line, ', ');
	for (let i = 0; i < length(parts); i++) {
		let m = match(parts[i], /^([^:]+): (.*)$/);
		if (m) fields[m[1]] = m[2];
	}
	let c = { technology: fields['cell type'], serving: fields.serving == 'yes' };
	let numeric = { ci: 'cell_id', 'physical ci': 'pci', tac: 'tac', earfcn: 'earfcn' };
	let keys = ['ci', 'physical ci', 'tac', 'earfcn'];
	for (let i = 0; i < length(keys); i++) {
		let k = keys[i], value = fields[k];
		if (value && match(value, k == 'earfcn' ? /^[0-9]+$/ : /^[0-9a-fA-F]+$/)) {
			let n = int(value, k == 'earfcn' ? 10 : 16);
			if (n < 0xffffffff && !(k == 'physical ci' && c.technology == 'lte' && n > 503))
				c[numeric[k]] = n;
		}
	}
	if (c.cell_id != null) c.cell_id_hex = sprintf('%X', c.cell_id);
	let metrics = ['rsrp', 'rsrq'];
	for (let i = 0; i < length(metrics); i++) {
		let k = metrics[i];
		if (fields[k] && match(fields[k], /^-?[0-9]+(\.[0-9]+)?$/)) c[k] = +fields[k];
	}
	return c;
};

export function parse_mode(label) {
	let m = match(label, /^allowed: ([234]g(, [234]g)*); preferred: (none|[234]g)$/);
	if (!m) return null;
	return { label: label, allowed: join('|', split(m[1], ', ')), preferred: m[3],
		value: join('|', split(m[1], ', ')) + ';' + m[3] };
};

// Single source of truth for "a band/mode write is allowed in this MM state".
// ModemManager reports 'connected' (registered with an active bearer) as the
// normal state of this pocket modem, so a registered-with-bearer modem must
// stay settable: the setter drops the bearer and MM re-registers. 'searching'
// stays settable on purpose - it is the recovery path after a mask that
// excluded the serving band. Only transient attach ('connecting') and
// detached/locked states are refused.
export function write_state(state) {
	return index(['registered', 'connected', 'enabled', 'searching'], state) >= 0;
};

// Return an argv, never a shell fragment. No vendor fallback and no retries.
export function plan_change(g, action, value) {
	if (g.plugin != 'qcom-soc') die('Not the Wayne qcom-soc modem');
	if (!write_state(g.state))
		die('Wait for the modem to finish attaching before changing radio settings');
	if (action == 'bands') {
		if (!value || length(value) > 512 || !match(value, /^[a-z0-9-]+(\|[a-z0-9-]+)*$/))
			die('Invalid band list');
		let bands = split(value, '|'), seen = [];
		for (let i = 0; i < length(bands); i++) {
			if (index(g['supported-bands'] || [], bands[i]) < 0 || index(seen, bands[i]) >= 0)
				die('Unsupported or duplicate band');
			push(seen, bands[i]);
		}
		return ['--set-current-bands=' + value];
	}
	if (action == 'modes') {
		let modes = g['supported-modes'] || [];
		for (let i = 0; i < length(modes); i++) {
			let m = parse_mode(modes[i]);
			if (m && m.value == value)
				return ['--set-allowed-modes=' + m.allowed, '--set-preferred-mode=' + m.preferred];
		}
		die('Mode combination not advertised by this modem');
	}
	die('SIM switching and exact EARFCN/PCI locking are not qualified on Wayne');
};
// TS 36.101 E-UTRA downlink channel ranges for bands advertised by Wayne.
// [band, first EARFCN, last EARFCN, DL low MHz, UL low MHz]. TDD has equal DL/UL.
export function lte_frequency(channel) {
	let table = [ [1,0,599,2110,1920], [3,1200,1949,1805,1710],
		[5,2400,2649,869,824], [7,2750,3449,2620,2500], [8,3450,3799,925,880],
		[34,36200,36349,2010,2010], [38,37750,38249,2570,2570],
		[39,38250,38649,1880,1880], [40,38650,39649,2300,2300],
		[41,39650,41589,2496,2496] ];
	for (let i = 0; i < length(table); i++) {
		let r = table[i];
		if (channel != null && channel >= r[1] && channel <= r[2])
			return { band: 'eutran-' + r[0], downlink_mhz: r[3] + (channel-r[1])/10,
				uplink_mhz: r[4] + (channel-r[1])/10 };
	}
	return null;
};

export function parse_rf(text) {
	let band = match(text, /Active Band Class:[ \t]*'([a-z0-9-]+)'/);
	let channel = match(text, /Active Channel:[ \t]*'([0-9]+)'/);
	let radio = match(text, /Radio Interface:[ \t]*'([a-z0-9-]+)'/);
	let out = {};
	if (band) out.band = band[1];
	if (radio) out.technology = radio[1];
	if (channel && int(channel[1]) != 0xffffffff) out.channel = int(channel[1]);
	if (out.technology == 'lte') out.frequency = lte_frequency(out.channel);
	return out;
};

export function parse_uim(text) {
	let out = { slots: [] }, current = null, app = null, want_aid = false;
	let primary = match(text, /Primary GW:[ 	]*slot '([0-9]+)', application '([0-9]+)'/);
	if (primary) { out.primary_gw_slot = int(primary[1]); out.primary_gw_application = int(primary[2]); }
	let lines = split(text, '\n');
	for (let i = 0; i < length(lines); i++) {
		let line = trim(lines[i]), m = match(line, /^Slot \[([0-9]+)\]:/);
		if (m) {
			current = { slot: int(m[1]), applications: [] }; app = null; want_aid = false;
			push(out.slots, current); continue;
		}
		if (!current) continue;
		// The USIM AID is printed as colon-separated hex on the line after its label.
		if (match(line, /^Application ID:/)) { want_aid = true; continue; }
		if (want_aid) {
			let hex = match(line, /^([0-9A-F:]+)$/);
			if (hex) app.aid = replace(hex[1], /:/g, '');
			want_aid = false;
			continue;
		}
		m = match(line, /^Card state: '([^']+)'/);
		if (m) current.card_state = m[1];
		m = match(line, /^Application \[([0-9]+)\]:/);
		if (m) { app = { index: int(m[1]) }; push(current.applications, app); continue; }
		if (!app) continue;
		m = match(line, /^Application type:[ 	]*'([a-z0-9-]+)/);
		if (m) app.type = m[1];
		m = match(line, /^Application state: '([a-z0-9-]+)'/);
		if (m) app.state = m[1];
	}
	return out;
};
// A slot is a switch destination when it holds a physical USIM (SIM card type 2)
// with a readable AID. Card state 'present' is enough; application 'ready' is only
// required for the currently-provisioned card.
export function sim_usim_aid(slot) {
	if (!slot || type(slot.applications) != 'array') return null;
	for (let i = 0; i < length(slot.applications); i++) {
		let a = slot.applications[i];
		if (a && a.type == 'usim' && a.aid) return a.aid;
	}
	return null;
};
export function primary_gw_slot(sim) {
	return (sim && sim.primary_gw_slot != null) ? sim.primary_gw_slot : null;
};
// True when a USIM is present and readable in at least two slots, so the UIM
// primary-GW provisioning session can be moved between them.
export function sim_can_switch(sim) {
	let slots = (sim && type(sim.slots) == 'array') ? sim.slots : [];
	let count = 0;
	for (let i = 0; i < length(slots); i++) {
		let s = slots[i];
		if (s && s.card_state == 'present' && sim_usim_aid(s)) count++;
	}
	return count >= 2;
};
export function make_status(info, signal, cell_lines, rf_text, sim) {
	let g = info.generic || {}, net = info['3gpp'] || {};
	let out = { present: g.plugin == 'qcom-soc', state: g.state,
		operator: net['operator-name'], operator_code: net['operator-code'],
		registration: net['registration-state'], access: g['access-technologies'] || [],
		signal_quality: g['signal-quality'], signal: signal || {},
		current_bands: g['current-bands'] || [], current_modes: g['current-modes'],
		supported_bands: g['supported-bands'] || [], modes: [], cells: [],
		rf: parse_rf(rf_text), sim: sim || { slots: [] },
		capabilities: { sim_switch: sim_can_switch(sim || {}), channel_lock: false, lte_only: false,
			bands: length(g['supported-bands'] || []) > 0,
			modes: length(g['supported-modes'] || []) > 0 },
		// Published by the backend so the LuCI view never keeps its own copy of
		// the state list (that drift is what greyed the band/mode buttons).
		state_settable: write_state(g.state),
		sim_switch_reason: sim_can_switch(sim || {})
			? 'Data-SIM switching is supported by moving the UIM primary-GW provisioning session to the other card. Use Switch to other SIM here or Switch SIM on the Pocket Modem home dashboard; both use the same confirmed action.'
			: 'Data-SIM switching needs a present USIM with a readable application in both slots. Only one card is currently usable.',
		channel_lock_reason: 'Not available on Wayne: stock ModemManager and qmicli expose no EARFCN or PCI setter (qmicli --nas-set-system-selection-preference only takes RAT and MCC/MNC). A band mask is the finest lock this page can apply.' };
	let supported = g['supported-modes'] || [];
	for (let i = 0; i < length(supported); i++) {
		let mode = parse_mode(supported[i]);
		if (mode) {
			push(out.modes, mode);
			if (mode.allowed == '4g' && mode.preferred == 'none') out.capabilities.lte_only = true;
		}
	}
	for (let i = 0; i < length(cell_lines); i++) {
		let cell = parse_cell(cell_lines[i]);
		push(out.cells, cell);
		if (cell.serving) out.serving = cell;
	}
	return out;
};