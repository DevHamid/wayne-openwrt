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

// Return an argv, never a shell fragment. No vendor fallback and no retries.
export function plan_change(g, action, value) {
	if (g.plugin != 'qcom-soc') die('Not the Wayne qcom-soc modem');
	if (index(['registered', 'enabled', 'searching'], g.state) < 0)
		die('Disconnect the active bearer before changing radio settings');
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
	let out = { slots: [] }, current = null, app = null;
	let primary = match(text, /Primary GW:[ \t]*slot '([0-9]+)'/);
	if (primary) out.primary_gw_slot = int(primary[1]);
	let lines = split(text, '\n');
	for (let i = 0; i < length(lines); i++) {
		let line = trim(lines[i]), m = match(line, /^Slot \[([0-9]+)\]:/);
		if (m) {
			current = { slot: int(m[1]), applications: [] }; app = null;
			push(out.slots, current); continue;
		}
		if (!current) continue;
		m = match(line, /^Card state: '([^']+)'/);
		if (m) current.card_state = m[1];
		m = match(line, /^Application \[([0-9]+)\]:/);
		if (m) { app = {}; push(current.applications, app); }
		if (!app) continue;
		m = match(line, /^Application type:[ \t]*'([a-z0-9-]+)/);
		if (m) app.type = m[1];
		m = match(line, /^Application state: '([a-z0-9-]+)'/);
		if (m) app.state = m[1];
	}
	return out;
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
		capabilities: { sim_switch: false, channel_lock: false, lte_only: false,
			bands: length(g['supported-bands'] || []) > 0,
			modes: length(g['supported-modes'] || []) > 0 },
		sim_switch_reason: 'SIM switching is not yet qualified. UIM Get Slot Status returned NotSupported, but the separate provisioning-session path is not disproven. Device switching tests remain open.',
		channel_lock_reason: 'No qualified stock MM/qmicli EARFCN or PCI setter. Band masks restrict frequency ranges, not individual channels or cells.' };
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