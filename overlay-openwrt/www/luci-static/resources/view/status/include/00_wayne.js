'use strict';
'require baseclass';
'require rpc';
'require ui';

var getStatus = rpc.declare({ object: 'wayne.dashboard', method: 'status', expect: {} });
var control = rpc.declare({ object: 'wayne.dashboard', method: 'control', params: ['action', 'enabled', 'confirmation'], expect: {} });
var canControl = rpc.declare({ object: 'session', method: 'access', params: ['scope', 'object', 'function'], expect: { access: false } });

function shown(v, unit) { return v == null || v === '' ? _('Unavailable') : String(v) + (unit || ''); }
function field(label) {
	return E('div', { 'class': 'wayne-metric' }, [ E('dt', {}, label), E('dd', {}, _('Reading…')) ]);
}
function setField(node, value) { node.querySelector('dd').textContent = value; }
function tile(title, content) {
	return E('section', { 'class': 'wayne-tile', 'aria-label': title }, [E('h4', {}, title)].concat(content));
}

return baseclass.extend({
	title: _('Pocket modem'),
	load: function() {
		var self = this;
		if (!this.permission) this.permission = canControl('ubus', 'wayne.dashboard', 'control').catch(function() { return false; });
		// The home page owns polling. Do not create another timer or overlap reads.
		if (this.lastRead && Date.now() - this.lastRead < 10000 && this.data) return Promise.resolve(this.data);
		return Promise.all([getStatus(), this.permission]).then(function(result) {
			if (!result[0].ok) throw new Error(result[0].detail || _('Dashboard endpoint failed'));
			self.allowed = result[1]; self.lastRead = Date.now();
			return result[0];
		}).catch(function(error) { return { ok: false, detail: String(error) }; });
	},
	makeButton: function(action, label, toggle) {
		var self = this;
		var button = E('button', { 'type': 'button', 'class': 'wayne-action', 'disabled': true,
			'click': function() { return self.request(action); } }, [
			E('strong', {}, label), E('span', { 'class': 'wayne-action-state' }, _('Reading…'))
		]);
		if (toggle) button.setAttribute('aria-pressed', 'false');
		this.buttons[action] = button;
		return button;
	},
	request: function(action) {
		var self = this, d = this.data;
		if (this.busy || !this.allowed || !d || !d.ok || this.buttons[action].disabled) return Promise.resolve();
		var current = { airplane: d.airplane.enabled, bluetooth: d.bluetooth.enabled, data: d.lte.data, wifi: d.wifi.enabled, flashlight: d.flashlight && d.flashlight.enabled, flashlight_front: d.front_flashlight && d.front_flashlight.enabled };
		var enabled = !current[action];
		var prompts = {
			airplane: enabled ? _('Turn off cellular, Wi-Fi and Bluetooth radios? Wi-Fi clients will disconnect. USB management stays available. Turning airplane mode off restores the previous radio states.') : _('Restore the radios saved before airplane mode? LTE may take a moment to register.'),
			wifi: enabled ? _('Turn Wi-Fi on?') : _('Turn Wi-Fi off? Wireless clients, including this browser if using Wi-Fi, will disconnect. Use USB to turn it back on.'),
			data: enabled ? _('Connect mobile data using the APN configured in Wayne Modem?') : _('Disconnect mobile data? Wi-Fi stays on, but clients lose their LTE internet connection.'),
			bluetooth: enabled ? _('Power the Bluetooth radio on? This does not configure Bluetooth pairing or tethering.') : _('Power the Bluetooth radio off?'),
			flashlight: enabled ? _('Turn the rear torch LED on? It stays on and drains the battery until you turn it off.') : _('Turn the torch LED off?'),
			flashlight_front: enabled ? _('Turn the front torch LED on? It stays on and drains the battery until you turn it off.') : _('Turn the front torch LED off?'),
			sim: _('Switch the data SIM to the other card? Mobile data drops and reconnects on the new SIM, which may re-register on a different network.'),
			restart: _('Restart the phone? All connections will drop until it has booted again.'),
			poweroff: _('Power off the phone? All connections will drop. You must use its physical power button to turn it on again.')
		};
		if (!window.confirm(prompts[action])) return Promise.resolve();
		this.busy = true; this.updateButtons();
		this.notice.textContent = _('Sending request…');
		return control(action, enabled, action === 'sim' ? 'confirm-sim-switch' : 'confirm-dashboard-action').then(function(result) {
			self.notice.textContent = result.detail || _('No action result returned');
			if (!result.ok) throw new Error(result.detail || _('Action failed'));
			if (action === 'restart' || action === 'poweroff') {
				self.powerPending = true;
				if (action === 'restart') ui.awaitReconnect();
			}
			self.lastRead = 0;
			return self.load().then(function(next) { self.render(next); });
		}).catch(function(error) {
			self.notice.textContent = String(error) + ' ' + _('State may have changed. Check the live tiles before retrying.');
			self.lastRead = 0;
			ui.addNotification(null, E('p', {}, self.notice.textContent), 'error');
		}).then(function() { self.busy = false; self.updateButtons(); });
	},
	updateButtons: function() {
		if (!this.buttons) return;
		var d = this.data || {}, valid = d.ok && this.allowed && !this.busy && !this.powerPending;
		var air = (d.airplane || {}).enabled, lte = d.lte || {}, wifi = d.wifi || {}, bt = d.bluetooth || {}, flash = d.flashlight || {}, front = d.front_flashlight || {};
		var states = { airplane: air, bluetooth: bt.enabled, data: lte.data, wifi: wifi.enabled, flashlight: flash.enabled, flashlight_front: front.enabled };
		var available = {
			airplane: air || (lte.present && wifi.available), bluetooth: bt.supported && !bt.blocked && !air,
			data: lte.present && lte.enabled && !air, wifi: wifi.available && !wifi.pending && !air,
			// The torch LED is not a radio: it stays usable in airplane mode.
			flashlight: !!flash.supported, flashlight_front: !!front.supported,
			// Enabled when the modem reports a usable USIM in both slots.
			sim: !!lte.sim_switch_supported, restart: d.power && d.power.restart, poweroff: d.power && d.power.poweroff
		};
		var captions = { sim: lte.sim_slot != null ? _('Data SIM slot ') + lte.sim_slot : _('Switch data SIM'), bluetooth: bt.blocked ? _('Hardware blocked') : bt.enabled ? _('Power on · no pairing') : _('Powered off'), restart: _('Reboot phone'), poweroff: _('Physical button to turn on') };
		Object.keys(this.buttons).forEach(L.bind(function(action) {
			var b = this.buttons[action], state = states[action];
			b.disabled = !valid || !available[action];
			if (b.hasAttribute('aria-pressed')) b.setAttribute('aria-pressed', state === true ? 'true' : 'false');
			b.querySelector('span').textContent = captions[action] || (state == null ? _('Unavailable') : state ? _('On') : _('Off'));
			b.title = action === 'sim' ? lte.sim_switch_reason || _('No qualified SIM switch') :
				action === 'bluetooth' ? bt.reason || '' :
				action === 'flashlight_front' ? front.reason || '' :
				action === 'flashlight' ? flash.reason || '' : !this.allowed ? _('Read-only session') : air && action !== 'airplane' && action !== 'flashlight' && action !== 'flashlight_front' ? _('Turn airplane mode off first') : '';
		}, this));
	},
	build: function() {
		this.buttons = {};
		this.batteryValue = E('strong', { 'class': 'wayne-value' }, _('Reading…'));
		this.batteryState = E('p');
		this.batteryMeter = E('meter', { 'min': 0, 'max': 100, 'value': 0, 'aria-label': _('Battery charge'), 'hidden': true });
		this.batteryDetail = E('p', { 'class': 'wayne-detail' });
		this.operator = E('strong', { 'class': 'wayne-value wayne-operator' }, _('Reading…'));
		this.lteState = E('p');
		this.metrics = {};
		var metrics = ['RSRP', 'RSRQ', 'RSSI', 'SNR'].map(L.bind(function(name) { this.metrics[name] = field(name); return this.metrics[name]; }, this));
		this.signalSource = E('p', { 'class': 'wayne-detail' });
		this.wifiContent = E('div', {}, _('Reading access points…'));
		this.freshness = E('p', { 'class': 'wayne-detail', 'role': 'status' }, _('Reading phone telemetry…'));
		this.notice = E('p', { 'class': 'wayne-notice', 'role': 'status', 'aria-live': 'polite' });
		this.root = E('div', { 'class': 'wayne-dashboard' }, [
			E('link', { 'rel': 'stylesheet', 'href': L.resource('view/wayne-modem/dashboard.css') }),
			E('div', { 'class': 'wayne-tiles' }, [
				tile(_('Battery'), [this.batteryValue, this.batteryState, this.batteryMeter, this.batteryDetail]),
				tile(_('LTE signal'), [this.operator, this.lteState, E('dl', { 'class': 'wayne-signal' }, metrics), this.signalSource]),
				tile(_('Wi-Fi'), [this.wifiContent])
			]),
			E('section', { 'class': 'wayne-quick', 'aria-label': _('Quick actions') }, [
				E('h4', {}, _('Quick actions')),
				E('div', { 'class': 'wayne-actions' }, [
					this.makeButton('airplane', _('Airplane mode'), true), this.makeButton('data', _('Mobile data'), true),
					this.makeButton('wifi', _('Wi-Fi'), true), this.makeButton('bluetooth', _('Bluetooth power'), true),
					this.makeButton('flashlight', _('Back flashlight'), true),
					this.makeButton('flashlight_front', _('Front flashlight'), true),
					this.makeButton('sim', _('Switch SIM'), false), this.makeButton('restart', _('Restart'), false),
					this.makeButton('poweroff', _('Power off'), false)
				]),
				E('p', { 'class': 'wayne-detail' }, _('Switch SIM moves the data subscription to the other card and briefly interrupts mobile data. Bluetooth power is not pairing or tethering; turn it off when unused. Front and back flashlights stay on until turned off. Quick-action power states last until reboot. Saved band/mode policies on Wayne Radio can be restored at boot when boot re-apply is enabled; exact cell lock is not supported.')),
				this.notice
			]), this.freshness
		]);
	},
	render: function(d) {
		var first = !this.root;
		if (first) this.build();
		this.data = d;
		if (!d || !d.ok) {
			this.freshness.textContent = _('Live telemetry failed. Displayed readings may be stale; retrying automatically. ') + (d && d.detail || '');
			this.root.setAttribute('data-stale', 'true'); this.updateButtons();
			return first ? this.root : null;
		}
		this.root.removeAttribute('data-stale');
		var battery = d.battery, lte = d.lte, wifi = d.wifi;
		this.batteryValue.textContent = shown(battery.percent, '%');
		this.batteryState.textContent = battery.present ? battery.status + (battery.plugged ? ' · ' + _('USB connected') : '') : _('Battery sysfs unavailable');
		this.batteryMeter.hidden = battery.percent == null;
		if (battery.percent != null) this.batteryMeter.value = battery.percent;
		this.batteryDetail.textContent = battery.present ? shown(battery.temperature_c, ' °C') + ' · ' + battery.source : _('No physical Battery power supply was found.');
		this.operator.textContent = lte.operator || (lte.present ? _('No operator') : _('Modem unavailable'));
		this.lteState.textContent = shown(lte.state) + ' · ' + (lte.band ? lte.band.replace('eutran-', _('Band ')) : _('Band unavailable')) + (lte.sim_slot ? ' · SIM ' + lte.sim_slot : '');
		['RSRP', 'RSRQ', 'RSSI', 'SNR'].forEach(L.bind(function(k) { setField(this.metrics[k], shown(lte.signal[k.toLowerCase()], k === 'RSRP' || k === 'RSSI' ? ' dBm' : ' dB')); }, this));
		this.signalSource.textContent = lte.source + (lte.cache_stale ? ' · ' + _('Serving-cell cache stale') : ' · ' + shown(lte.cache_age_seconds, 's') + ' ' + _('cell-cache age'));
		while (this.wifiContent.firstChild) this.wifiContent.removeChild(this.wifiContent.firstChild);
		if (!wifi.aps.length) this.wifiContent.appendChild(E('p', {}, _('No access point configured. Configure one in Network → Wireless.')));
		wifi.aps.forEach(L.bind(function(ap) {
			this.wifiContent.appendChild(E('div', { 'class': 'wayne-ap' }, [
				E('strong', { 'class': 'wayne-value wayne-ssid' }, ap.ssid || _('SSID unavailable')),
				E('p', {}, ap.up ? _('On') : _('Off')),
				E('p', {}, _('Clients: ') + shown(ap.clients) + ' · ' + _('Channel: ') + shown(ap.channel)),
				!ap.up && ap.configured_channel ? E('p', { 'class': 'wayne-detail' }, _('Configured channel: ') + ap.configured_channel) : '',
				ap.up && ap.clients == null ? E('p', { 'class': 'wayne-detail' }, _('Client count unavailable from hostapd')) : ''
			]));
		}, this));
		this.freshness.textContent = _('Updated ') + new Date().toLocaleTimeString() + ' · ' + _('Live battery and Wi-Fi; LTE measurements retain their reported source.');
		if (d.airplane.enabled && !d.airplane.verified) this.freshness.textContent += ' ' + _('Airplane mode requested; not all radios are confirmed off yet.');
		this.updateButtons();
		// status/index owns the wrapper. Keep our existing subtree mounted so its
		// periodic render does not destroy keyboard focus or confirmation state.
		return first ? this.root : null;
	}
});
