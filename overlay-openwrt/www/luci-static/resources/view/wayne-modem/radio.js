'use strict';
'require view';
'require fs';
'require ui';
'require dom';
'require poll';
'require rpc';
var dashboardControl = rpc.declare({ object: 'wayne.dashboard', method: 'control', params: ['action', 'enabled', 'confirmation'], expect: {} });
var dashboardCanWrite = rpc.declare({ object: 'session', method: 'access', params: ['scope', 'object', 'function'], expect: { access: false } });

var STATUS = '/usr/lib/wayne/wayne-radio-status';
var CONTROL = '/usr/lib/wayne/wayne-radio-ctl';

function shown(value) {
	return value == null || value === '' || value === '--' ? '--' : String(value);
}
function row(label, value) {
	return E('tr', { 'class': 'tr' }, [
		E('td', { 'class': 'td', 'style': 'width:32%' }, label),
		E('td', { 'class': 'td' }, value == null ? '--' : value)
	]);
}
function table(rows) { return E('table', { 'class': 'table' }, rows); }
function section(title, content) { return E('div', { 'class': 'cbi-section' }, [E('h3', {}, title)].concat(content)); }
function bandsLabel(list) { return (list || []).join(', ') || '--'; }
function withUnit(value, unit) { return shown(value) === '--' ? '--' : shown(value) + ' ' + unit; }

return view.extend({
	fetchStatus: function() {
		return fs.exec(STATUS, []).then(function(r) {
			if (r.code !== 0) throw new Error(r.stderr || _('Status helper failed'));
			return JSON.parse(r.stdout);
		});
	},
	load: function() {
		return Promise.all([this.fetchStatus(), dashboardCanWrite('ubus', 'wayne.dashboard', 'control').catch(function() { return false; })]).then(function(result) {
			// rpc.declare() unwraps the access key to a boolean.
			result[0].dashboard_write_allowed = result[1] === true;
			return result[0];
		});
	},
	isFresh: function(data) { return data.cache_stale === false && data.age_seconds != null && data.age_seconds >= 0 && data.age_seconds < 180; },
	readout: function(d) {
		if (!d.present) return E('div', { 'class': 'alert-message warning' },
			(d.errors || [_('Wayne modem not available')]).join('; '));
		var c = d.serving || {}, rf = d.rf || {}, f = rf.frequency || {};
		var lte = (d.signal || {}).lte || {}, sq = d.signal_quality || {};
		var sim = d.sim || {}, slots = sim.slots || [];
		var rows = [
			row(_('Sample time (device clock)'), new Date(d.ts * 1000).toLocaleString()),
			row(_('Cache age (device monotonic clock)'), withUnit(d.age_seconds, 's')),
			row(_('State / operator'), shown(d.state) + ' / ' + shown(d.operator) + ' (' + shown(d.operator_code) + ')'),
			row(_('Current access technology'), bandsLabel(d.access)),
			row(_('Network-mode policy'), shown(d.current_modes)),
			row(_('Allowed band mask (not active carriers)'), bandsLabel(d.current_bands)),
			row(_('Measured active RF band / channel'), shown(rf.band) + ' / ' + shown(rf.channel)),
			row(_('Carrier frequency DL / UL (derived)'), withUnit(f.downlink_mhz, 'MHz') + ' / ' + withUnit(f.uplink_mhz, 'MHz')),
			row(_('Serving Global Cell ID (decimal / hex)'), shown(c.cell_id) + ' / ' + (c.cell_id_hex ? '0x' + c.cell_id_hex : '--')),
			row(_('Physical Cell ID / TAC / EARFCN'), shown(c.pci) + ' / ' + shown(c.tac) + ' / ' + shown(c.earfcn)),
			row(_('Signal quality (MM cached)'), withUnit(sq.value, '%') + (sq.recent === 'yes' ? ' (recent)' : ' (stale)')),
			row(_('LTE RSRP / RSRQ'), withUnit(lte.rsrp, 'dBm') + ' / ' + withUnit(lte.rsrq, 'dB')),
			row(_('LTE RSSI / SNR'), withUnit(lte.rssi, 'dBm') + ' / ' + withUnit(lte.snr, 'dB')),
			row(_('Data SIM provisioning slot'), shown(sim.primary_gw_slot)),
			row(_('Carrier aggregation (read-only)'), E('pre', {style: 'white-space:pre-wrap;overflow-wrap:anywhere'}, (d.ca || {}).detail || _('CA status unavailable')))
		];
		for (var i = 0; i < slots.length; i++) {
			var s = slots[i];
			rows.push(row(_('SIM slot') + ' ' + s.slot, shown(s.card_state) + ': ' + s.applications.map(function(a) {
				return shown(a.type) + ' ' + shown(a.state);
			}).join(', ')));
		}
		var neighbors = [ E('tr', {}, ['Serving', 'RAT', 'Global CI', 'PCI', 'EARFCN', 'RSRP', 'RSRQ'].map(function(x) { return E('th', {}, x); })) ];
		(d.cells || []).forEach(function(n) {
			neighbors.push(E('tr', {}, [n.serving ? _('yes') : _('no'), n.technology, n.cell_id, n.pci, n.earfcn,
				withUnit(n.rsrp, 'dBm'), withUnit(n.rsrq, 'dB')].map(function(v) { return E('td', {}, shown(v)); })));
		});
		var output = [ table(rows), E('p', {}, _('Cell and RF queries are sequential. Signal is cached by MM; the collector never enables polling or changes radio state. Neighbor PCI is not a global Cell ID.')) ];
		if (!this.isFresh(d)) output.unshift(E('div', { 'class': 'alert-message warning' }, _('Cached data is stale; radio controls are disabled.')));
		if ((d.errors || []).length) output.push(E('p', { 'class': 'alert-message warning' }, d.errors.join('; ')));
		output.push(section(_('Serving and neighboring LTE measurements'), table(neighbors)));
		if (d.last_change) output.push(E('p', {}, _('Last setting request: ') + shown(d.last_change.detail)));
		return E('div', {}, output);
	},
	switchSim: function() {
		var self = this;
		if (!this.simButton || this.simButton.disabled || !window.confirm(_('Switch to the other SIM? Mobile data disconnects and reconnects; the modem may change network.'))) return Promise.resolve();
		this.busy = true; this.simSwitchPending = true; this.updateButtons();
		return dashboardControl('sim', false, 'confirm-sim-switch').then(function(result) {
			ui.addNotification(null, E('p', {}, result.detail || _('No result')), result.ok ? 'info' : 'error');
			return self.refresh();
		}).catch(function(error) { ui.addNotification(null, E('p', {}, String(error)), 'error'); }).then(function() { self.busy = false; self.simSwitchPending = false; self.updateButtons(); });
	},
	runAction: function(action, value) {
		var self = this;
		var prompt = action === 'arm' ? _('Arm radio writes? This does not change the modem yet. Band and mode changes may persist in modem firmware and can lose service.') :
			action === 'disarm' ? _('Disarm radio writes?') :
			action === 'persist_on' ? _('Re-apply the last verified band/mode policy after every boot? A policy that is no longer advertised is skipped, never sent.') :
			action === 'persist_off' ? _('Stop re-applying the saved policy at boot? The saved policy is kept.') :
			action === 'clear' ? _('Clear the saved policy? The modem keeps its current settings until the next change.') :
			_('Apply this radio policy? Service may be lost. No live reset, reconnect, retry or automatic rollback will be attempted.');
		if (!window.confirm(prompt)) return Promise.resolve();
		this.busy = true; this.updateButtons();
		return fs.exec(CONTROL, [action, value || '', 'confirm-radio-change']).then(function(r) {
			var result;
			try { result = JSON.parse(r.stdout); } catch (e) { result = {ok: false, detail: r.stderr || _('Backend busy or unavailable')}; }
			ui.addNotification(null, E('p', {}, shown(result.detail)), result.ok ? 'info' : 'error');
			// Gate and persistence changes do not claim a new modem sample.
			if (result.ok && (action === 'arm' || action === 'disarm')) self.data.write_enabled = action === 'arm';
			if (result.ok && (action === 'persist_on' || action === 'persist_off')) self.data.reapply_boot = action === 'persist_on';
			if (result.ok && (action === 'persist_on' || action === 'persist_off' || action === 'clear')) {
				self.data.reapply_boot = action === 'persist_off' ? false : self.data.reapply_boot;
				if (action === 'clear') self.data.saved_policy = { bands: null, mode: null, reason: null, ts: null };
				dom.content(self.controlNode, self.controls(self.data));
				self.updateButtons();
			}
		}, function(error) {
			ui.addNotification(null, E('p', {}, String(error)), 'error');
		}).then(function() {
			self.busy = false; self.updateButtons();
		});
	},
	updateButtons: function() {
		var d = this.data || {}, caps = d.capabilities || {};
		var permitted = !this.busy && d.present && this.isFresh(d) && L.hasViewPermission();
		var safe = permitted && d.write_enabled && ['registered', 'enabled', 'searching'].indexOf(d.state) >= 0;
		if (this.armButton) {
			this.armButton.disabled = !permitted;
			this.armButton.textContent = d.write_enabled ? _('Disarm radio writes') : _('Arm radio writes');
		}
		if (this.simButton) this.simButton.disabled = !permitted || !caps.sim_switch || d.dashboard_write_allowed !== true;
		if (this.bandButton) this.bandButton.disabled = !safe || !caps.bands;
		if (this.modeButton) this.modeButton.disabled = !safe || !caps.modes;
		if (this.persistButton) {
			this.persistButton.disabled = !permitted;
			this.persistButton.textContent = d.reapply_boot ? _('Disable boot re-apply') : _('Enable boot re-apply');
		}
		if (this.clearButton) this.clearButton.disabled = !permitted || !d.saved_policy || (!d.saved_policy.bands && !d.saved_policy.mode);
	},
	savedPolicyText: function(d) {
		var p = d.saved_policy || {}, bits = [];
		if (p.bands) bits.push(_('Bands') + ': ' + String(p.bands).split('|').join(', '));
		if (p.mode) bits.push(_('Network-mode policy') + ': ' + String(p.mode).split(';').join(' / '));
		if (!bits.length) return _('No verified policy saved yet. Apply a band or mode control to store one.');
		return bits.join(' — ') + (p.ts ? ' (' + new Date(p.ts * 1000).toLocaleString() + ')' : '');
	},
	controls: function(d) {
		var self = this;
		this.bandSelect = E('select', { 'multiple': '', 'size': '8', 'aria-label': _('Allowed frequency bands') },
			(d.supported_bands || []).map(function(b) { return E('option', { 'value': b, 'selected': (d.current_bands || []).indexOf(b) >= 0 ? '' : null }, b); }));
		this.modeSelect = E('select', { 'aria-label': _('Allowed network modes') }, (d.modes || []).map(function(m) {
			return E('option', { 'value': m.value, 'selected': m.label === d.current_modes ? '' : null }, m.label);
		}));
		this.armButton = E('button', { 'class': 'cbi-button cbi-button-action', 'click': function() {
			return self.runAction(self.data.write_enabled ? 'disarm' : 'arm', '');
		}}, _('Arm radio writes'));
		this.bandButton = E('button', { 'class': 'cbi-button cbi-button-apply', 'click': function() {
			var bands = Array.prototype.filter.call(self.bandSelect.options, function(o) { return o.selected; }).map(function(o) { return o.value; });
			return self.runAction('bands', bands.join('|'));
		}}, _('Set allowed bands'));
		this.modeButton = E('button', { 'class': 'cbi-button cbi-button-apply', 'click': function() {
			return self.runAction('modes', self.modeSelect.value);
		}}, _('Set network-mode policy'));
		var all = E('button', { 'class': 'cbi-button', 'click': function() {
			Array.prototype.forEach.call(self.bandSelect.options, function(o) { o.selected = true; });
		}}, _('Select all supported bands'));
		var old = d.previous || {};
		var restore = E('button', { 'class': 'cbi-button', 'disabled': !old.bands ? '' : null, 'click': function() {
			Array.prototype.forEach.call(self.bandSelect.options, function(o) { o.selected = (old.bands || []).indexOf(o.value) >= 0; });
			var mode = (d.modes || []).filter(function(m) { return m.label === old.modes; })[0];
			if (mode) self.modeSelect.value = mode.value;
		}}, _('Select previous policy (then apply each control)'));
		this.simButton = E('button', { 'class': 'cbi-button cbi-button-action', click: function() { return self.switchSim(); } }, _('Switch to other SIM'));
		this.persistButton = E('button', { 'class': 'cbi-button cbi-button-action', 'click': function() {
			return self.runAction(self.data.reapply_boot ? 'persist_off' : 'persist_on', '');
		}}, self.data.reapply_boot ? _('Disable boot re-apply') : _('Enable boot re-apply'));
		this.clearButton = E('button', { 'class': 'cbi-button', 'click': function() {
			return self.runAction('clear', '');
		}}, _('Clear saved policy'));
		return E('div', {}, [
			E('p', { 'class': 'alert-message warning' }, _('Band and mode changes are disarmed by default. Disconnect the data bearer explicitly before applying. SIM switching has its own confirmation and reconnects mobile data.')),
			this.armButton,
			section(_('Persistence across reboot'), [
				E('p', {}, this.savedPolicyText(d)),
				E('p', {}, _('Applied band/mode choices are saved to UCI. Enable boot re-apply to restore modem-volatile choices after registration. Restore is skipped if it excludes the serving band/access technology, cannot be validated, or a data bearer is already active. If registration is lost, the previous policy is restored once and boot re-apply is disabled. No modem reset or reboot is attempted.')),
				this.persistButton, ' ', this.clearButton,
				d.boot_apply && d.boot_apply.ts ? E('p', {}, _('Last boot re-apply: ') + shown(d.boot_apply.detail)) : ''
			]),
			section(_('Band / frequency-range selection'), [ this.bandSelect, E('p', {}, [all, ' ', restore]), this.bandButton,
				E('p', {}, _('A single LTE band restricts the frequency range; it does not lock an EARFCN, tower or PCI. Preserve non-LTE bands if you want fallback.')) ]),
			section(_('Network-mode lock / preference'), [ this.modeSelect, ' ', this.modeButton,
				E('p', {}, (d.capabilities || {}).lte_only ? _('LTE-only is advertised.') : _('LTE-only is not advertised by this modem. Only the exact supported mode/preference combinations are offered.')) ]),
			section(_('Dual-SIM selection'), [ E('p', {}, _('Current data SIM: ') + shown((d.sim || {}).primary_gw_slot)), this.simButton, E('p', {}, (d.capabilities || {}).sim_switch ? _('Switches to the alternate usable USIM. No arbitrary target slot is selected.') : d.sim_switch_reason || _('Two usable USIMs are required.')) ]),
			section(_('Exact frequency / cell lock'), [E('input', { disabled: '', placeholder: 'EARFCN / PCI', 'aria-label': _('Exact channel lock unavailable') }), E('p', {}, d.channel_lock_reason || _('Exact channel locking is not qualified.')) ])
		]);
	},
	refresh: function() {
		var self = this;
		return this.fetchStatus().then(function(data) {
			var before = JSON.stringify([self.data.supported_bands, self.data.modes, self.data.sim, self.data.previous, self.data.saved_policy, self.data.reapply_boot, self.data.boot_apply, self.data.capabilities, self.data.sim_switch_reason]);
			var after = JSON.stringify([data.supported_bands, data.modes, data.sim, data.previous, data.saved_policy, data.reapply_boot, data.boot_apply, data.capabilities, data.sim_switch_reason]);
			data.dashboard_write_allowed = self.data.dashboard_write_allowed === true;
			self.data = data; dom.content(self.statusNode, self.readout(data));
			if (before !== after && (!self.busy || self.simSwitchPending)) dom.content(self.controlNode, self.controls(data));
			self.updateButtons();
		}, function(error) {
			self.data.cache_stale = true; self.updateButtons();
			dom.content(self.statusNode, E('p', { 'class': 'alert-message warning' }, _('Status unavailable: ') + String(error)));
		});
	},
	render: function(data) {
		this.data = data; this.busy = false;
		this.statusNode = E('div', {}, this.readout(data));
		this.controlNode = E('div', {}, this.controls(data));
		this.updateButtons();
		poll.add(L.bind(this.refresh, this), 10);
		return E('div', { 'class': 'cbi-map' }, [ E('h2', {}, _('Wayne Radio')), this.statusNode, this.controlNode ]);
	},
	handleSaveApply: null,
	handleSave: null,
	handleReset: null
});
