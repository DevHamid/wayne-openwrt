'use strict';
'require baseclass';
'require rpc';
'require ui';

var getMetrics = rpc.declare({ object: 'wayne.dashboard', method: 'metrics', expect: {} });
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

function bytes(value) {
	if (value == null || !isFinite(value)) return _('Unavailable');
	var units = ['B', 'KiB', 'MiB', 'GiB'], i = 0;
	while (value >= 1024 && i < units.length - 1) { value /= 1024; i++; }
	return value.toFixed(i ? 1 : 0) + ' ' + units[i];
}
function percent(used, total) { return used == null || !total ? null : Math.max(0, Math.min(100, 100 * used / total)); }
function usage(now, before) {
	if (!now || !before || now.total <= before.total || now.idle < before.idle) return null;
	return Math.max(0, Math.min(100, 100 * (1 - (now.idle - before.idle) / (now.total - before.total))));
}
function rate(current, previous, dt) {
	return current == null || previous == null || dt <= 0 || dt > 30 || current < previous ? null : (current - previous) * 8 / dt / 1000000;
}
function svgNode(name, attrs) {
	var n = document.createElementNS('http://www.w3.org/2000/svg', name);
	Object.keys(attrs || {}).forEach(function(k) { n.setAttribute(k, attrs[k]); });
	return n;
}
function chart(title, dual, min, max) {
	var svg = svgNode('svg', { viewBox: '0 0 300 80', preserveAspectRatio: 'none', role: 'img', 'aria-label': title });
	var label = svgNode('title'); label.textContent = title; svg.appendChild(label);
	[16, 64].forEach(function(y) { svg.appendChild(svgNode('line', { x1: 0, x2: 300, y1: y, y2: y, 'class': 'wayne-chart-grid' })); });
	var area = svgNode('path', { 'class': 'wayne-chart-area' }), lines = [];
	svg.appendChild(area);
	for (var i = 0; i < (dual ? 2 : 1); i++) { var line = svgNode('path', { 'class': 'wayne-chart-line wayne-series-' + i }); lines.push(line); svg.appendChild(line); }
	var empty = E('span', { 'class': 'wayne-chart-empty' }, _('Collecting live samples…'));
	var caption = E('div', { 'class': 'wayne-chart-caption' }, [E('span', {}, _('Last 5 min')), E('span', {}, dual ? _('RX solid · TX dashed · Mbps') : title)]);
	return { node: E('figure', { 'class': 'wayne-chart', 'aria-label': title }, [E('div', { 'class': 'wayne-chart-plot' }, [svg, empty]), caption]), svg: svg, label: label, area: area, lines: lines, empty: empty, caption: caption, samples: [], min: min, max: max, dual: dual };
}
function plot(c, time, values) {
	if (c.samples.length && time <= c.samples[c.samples.length - 1].t) return;
	c.samples.push({ t: time, values: values });
	c.samples = c.samples.filter(function(s) { return s.t >= time - 300; }).slice(-60);
	var valid = c.samples.reduce(function(a, s) { return a.concat(s.values.filter(function(v) { return v != null && isFinite(v); })); }, []);
	var low = c.min == null ? 0 : c.min, high = c.max == null ? Math.max(0.1, Math.max.apply(null, valid) * 1.15) : c.max;
	var count = 0;
	c.lines.forEach(function(line, series) {
		var path = '', area = '', open = false, firstX = 0, lastX = 0, previousTime = null;
		function closeArea() { if (open && series === 0) area += ' L' + lastX + ',78 L' + firstX + ',78 Z '; }
		c.samples.forEach(function(s) {
			var v = s.values[series];
			if (v == null || !isFinite(v) || (previousTime != null && s.t - previousTime > 30)) { closeArea(); open = false; }
			previousTime = s.t;
			if (v == null || !isFinite(v)) return;
			var x = (300 - (time - s.t)).toFixed(2), y = (78 - 74 * Math.max(0, Math.min(1, (v - low) / (high - low)))).toFixed(2);
			path += (open ? ' L' : ' M') + x + ',' + y;
			if (series === 0) { area += (open ? ' L' : ' M') + x + ',' + y; if (!open) firstX = x; lastX = x; }
			open = true; count++;
		});
		closeArea(); line.setAttribute('d', path); if (series === 0) c.area.setAttribute('d', area);
	});
	c.empty.hidden = c.samples.filter(function(s) { return s.values.some(function(v) { return v != null && isFinite(v); }); }).length >= 2;
	c.empty.textContent = valid.length ? _('Collecting live samples…') : _('No reading · waiting for device');
	c.svg.setAttribute('data-samples', c.samples.length);
	c.label.textContent = c.svg.getAttribute('aria-label') + ': ' + (valid.length ? values.map(function(v) { return v == null ? _('Unavailable') : v.toFixed(2); }).join(' / ') : _('Unavailable'));
}
function resource(title) {
	var value = E('strong', { 'class': 'wayne-value' }, _('Reading…')), detail = E('p', { 'class': 'wayne-detail' });
	var gauge = E('div', { 'class': 'wayne-gauge', hidden: true });
	var svg = svgNode('svg', { viewBox: '0 0 80 80', 'aria-hidden': 'true' });
	svg.appendChild(svgNode('circle', { cx: 40, cy: 40, r: 32, 'class': 'wayne-gauge-track' }));
	var arc = svgNode('circle', { cx: 40, cy: 40, r: 32, pathLength: 100, 'class': 'wayne-gauge-arc', transform: 'rotate(-90 40 40)' });
	svg.appendChild(arc); gauge.appendChild(svg);
	var meter = E('progress', { max: 100, value: 0, 'aria-label': title, hidden: true });
	return { node: tile(title, [E('div', { 'class': 'wayne-resource-reading' }, [gauge, value]), detail, meter]), value: value, detail: detail, meter: meter, gauge: gauge, arc: arc };
}
function setResource(r, value, detail, p) {
	r.value.textContent = value; r.detail.textContent = detail; r.meter.hidden = p == null; r.gauge.hidden = p == null;
	if (p != null) { r.meter.value = p; r.meter.setAttribute('aria-valuetext', p.toFixed(1) + '%'); r.gauge.setAttribute('data-value', p.toFixed(1)); r.arc.setAttribute('stroke-dasharray', p + ' 100'); }
	else { r.gauge.removeAttribute('data-value'); r.arc.removeAttribute('stroke-dasharray'); }
}

return baseclass.extend({
	title: _('Pocket modem'),
	load: function() {
		var self = this;
		if (!this.permission) this.permission = canControl('ubus', 'wayne.dashboard', 'control').catch(function() { return false; });
		// The home page owns polling. Do not create another timer or overlap reads.
		var statusRead = this.lastRead && Date.now() - this.lastRead < 10000 && this.data && this.data.ok ? Promise.resolve(this.data) : getStatus();
		return Promise.all([statusRead, getMetrics(), this.permission]).then(function(result) {
			if (!result[0].ok) throw new Error(result[0].detail || _('Dashboard endpoint failed'));
			self.allowed = result[2]; if (result[0] !== self.data) self.lastRead = Date.now();
			return { status: result[0], metrics: result[1] && result[1].ok ? result[1] : { ok: false, detail: _('Resource telemetry unavailable') } };
		}).catch(function(error) { return { status: { ok: false, detail: String(error) }, metrics: { ok: false, detail: String(error) } }; });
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
		var captions = { sim: lte.sim_slot != null ? _('Data SIM slot ') + lte.sim_slot : _('Switch data SIM'), restart: _('Reboot phone'), poweroff: _('Physical button to turn on') };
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
		this.batteryValue = E('strong', { 'class': 'wayne-value wayne-charge' }, _('Reading…'));
		this.batteryState = E('p', { 'class': 'wayne-battery-state' });
		this.batteryMeter = E('div', { 'class': 'wayne-battery-fill' });
		this.batteryGraphic = E('div', { 'class': 'wayne-battery-body', role: 'progressbar', 'aria-valuemin': 0, 'aria-valuemax': 100, 'aria-label': _('Battery charge') }, [this.batteryMeter]);
		this.batteryDetail = E('p', { 'class': 'wayne-detail' });
		this.operator = E('strong', { 'class': 'wayne-value wayne-operator' }, _('Reading…'));
		this.lteState = E('p');
		this.metrics = {};
		var metrics = ['RSRP', 'RSRQ', 'RSSI', 'SNR'].map(L.bind(function(name) { this.metrics[name] = field(name); return this.metrics[name]; }, this));
		this.signalSource = E('p', { 'class': 'wayne-detail' });
		this.wifiContent = E('div', {}, _('Reading access points…'));
		this.freshness = E('p', { 'class': 'wayne-detail', 'role': 'status' }, _('Reading phone telemetry…'));
		this.notice = E('p', { 'class': 'wayne-notice', 'role': 'status', 'aria-live': 'polite' });
		this.charts = { signal: chart(_('RSRP · −140 to −40 dBm'), false, -140, -40), network: chart(_('Mobile network throughput'), true), wifi: chart(_('Wi-Fi throughput'), true), storage: chart(_('Storage used · 0–100%'), false, 0, 100) };
		this.networkRate = E('p', { 'class': 'wayne-transfer' }, _('Measuring mobile throughput…'));
		this.wifiRate = E('p', { 'class': 'wayne-transfer' }, _('Measuring Wi-Fi throughput…'));
		this.cpu = resource(_('CPU')); this.ram = resource(_('Memory')); this.gpu = resource(_('GPU')); this.disk = resource(_('System storage'));
		this.cpuTemperature = field(_('CPU temperature')); this.gpuTemperature = field(_('GPU temperature'));
		this.ramTemperature = field(_('RAM temperature'));
		this.cpu.node.appendChild(E('dl', { 'class': 'wayne-signal' }, [this.cpuTemperature]));
		this.gpu.node.appendChild(E('dl', { 'class': 'wayne-signal' }, [this.gpuTemperature]));
		this.ram.node.appendChild(E('dl', { 'class': 'wayne-signal' }, [this.ramTemperature]));
		this.gpuUsage = E('p', { 'class': 'wayne-detail' }, _('GPU load: Unavailable'));
		this.gpu.node.appendChild(this.gpuUsage);
		this.cpuCores = E('div', { 'class': 'wayne-cores' }); this.cpu.node.appendChild(this.cpuCores);
		this.cpuTopology = E('p', { 'class': 'wayne-detail' }); this.cpu.node.appendChild(this.cpuTopology);
		this.disk.node.appendChild(this.charts.storage.node);
		this.resourceNotice = E('p', { 'class': 'wayne-detail', role: 'status' });
		this.identity = E('p', { 'class': 'wayne-identity' }, _('Reading device identity…'));
		this.batteryCard = tile(_('Battery'), [E('div', { 'class': 'wayne-battery-summary' }, [this.batteryValue, this.batteryState]), this.batteryGraphic, this.batteryDetail]);
		this.batteryCard.setAttribute('class', 'wayne-tile wayne-battery-card');
		this.root = E('div', { 'class': 'wayne-dashboard' }, [
			E('link', { 'rel': 'stylesheet', 'href': L.resource('view/wayne-modem/dashboard.css') }),
			E('header', { 'class': 'wayne-header' }, [E('div', {}, [E('h3', {}, _('Device overview')), this.identity]), E('span', { 'class': 'wayne-source-label' }, _('Live device telemetry'))]),
			E('div', { 'class': 'wayne-tiles' }, [
				this.batteryCard,
				tile(_('LTE signal'), [this.operator, this.lteState, E('dl', { 'class': 'wayne-signal' }, metrics), this.charts.signal.node, this.signalSource]),
				tile(_('Wi-Fi'), [this.wifiContent, this.wifiRate, this.charts.wifi.node])
			]),
			E('div', { 'class': 'wayne-resources' }, [this.cpu.node, this.gpu.node, this.ram.node, this.disk.node]),
			E('section', { 'class': 'wayne-tile wayne-network', 'aria-label': _('Mobile data traffic') }, [E('h4', {}, _('Mobile data traffic')), this.networkRate, this.charts.network.node]), this.resourceNotice,
			E('section', { 'class': 'wayne-quick', 'aria-label': _('Quick actions') }, [
				E('h4', {}, _('Quick actions')),
				E('div', { 'class': 'wayne-actions' }, [
					this.makeButton('airplane', _('Airplane mode'), true), this.makeButton('data', _('Mobile data'), true),
					this.makeButton('wifi', _('Wi-Fi'), true), this.makeButton('bluetooth', _('Bluetooth'), true),
					this.makeButton('flashlight', _('Back flashlight'), true),
					this.makeButton('flashlight_front', _('Front flashlight'), true),
					this.makeButton('sim', _('Switch SIM'), false), this.makeButton('restart', _('Restart'), false),
					this.makeButton('poweroff', _('Power off'), false)
				]),
				E('p', { 'class': 'wayne-detail' }, _('Switch SIM moves the data subscription to the other card: mobile data drops and reconnects on the new SIM. Bluetooth controls radio power, not pairing. Front and back flashlights are separate LEDs. Each stays on until turned off and uses extra power. Radio toggles are temporary until reboot.')),
				this.notice
			]), this.freshness
		]);
	},
	updateMetrics: function(m, d) {
		if (!m || !m.ok) {
			this.resourceNotice.textContent = _('Resource telemetry failed. CPU, GPU, memory and storage readings are unavailable; retrying automatically.');
			[this.cpu, this.gpu, this.ram, this.disk].forEach(function(r) { setResource(r, _('Unavailable'), _('Live metrics endpoint unavailable.'), null); });
			setField(this.cpuTemperature, _('Unavailable')); setField(this.gpuTemperature, _('Unavailable')); setField(this.ramTemperature, _('Unavailable'));
			this.gpuUsage.textContent = _('GPU load: Unavailable');
			this.cpuCores.replaceChildren(); this.cpuTopology.textContent = _('CPU topology unavailable');
			Object.keys(this.charts).forEach(L.bind(function(k) {
				var c = this.charts[k]; c.lines.forEach(function(line) { line.setAttribute('d', ''); });
				c.area.setAttribute('d', ''); c.empty.hidden = false; c.empty.textContent = _('Unavailable');
			}, this));
			return;
		}
		this.resourceNotice.textContent = '';
		var previous = this.previousMetrics;
		if (!previous || m.boot_id !== previous.boot_id || m.uptime < previous.uptime) {
			Object.keys(this.charts).forEach(L.bind(function(k) { this.charts[k].samples = []; }, this)); previous = null;
		}
		if (previous && m.uptime <= previous.uptime) return;
		var cpu = m.cpu, mem = m.memory, disk = m.storage, p = previous && previous.cpu;
		var used = usage(cpu.ticks, p && p.ticks), ramPercent = percent(mem.used_bytes, mem.total_bytes), diskPercent = percent(disk.used_bytes, disk.total_bytes);
		var thermal = function(data) { return data && data.temperature_c != null ? data.temperature_c.toFixed(1) + ' °C' : _('Unavailable'); };
		this.identity.textContent = shown(m.identity && m.identity.model);
		setResource(this.cpu, used == null ? (cpu.ticks ? _('Measuring…') : _('Unavailable')) : used.toFixed(1) + '%', cpu.online + '/' + cpu.count + ' ' + _('cores online'), used);
		setField(this.cpuTemperature, thermal(cpu));
		setField(this.gpuTemperature, thermal(m.gpu));
		[[this.cpuTemperature, cpu], [this.gpuTemperature, m.gpu], [this.ramTemperature, mem]].forEach(function(pair) {
			pair[0].title = (pair[1] && pair[1].sensors || []).map(function(s) { return s.name + ': ' + s.temperature_c + ' °C · ' + s.source; }).join('\n') || _('No readable matching thermal zone.');
		});
		this.gpuUsage.textContent = _('Clock: ') + shown(m.gpu && m.gpu.current_mhz, ' MHz');
		this.gpuUsage.title = m.gpu && m.gpu.clock_source || _('No readable KGSL clock node.');
		var coreArch = m.identity && m.identity.core_arch;
		this.cpuTopology.textContent = cpu.clusters.map(function(c) { return c.cores + '× ' + (coreArch ? coreArch + ' ' : '') + c.role.toLowerCase() + (c.max_mhz == null ? '' : ' · ' + Math.round(c.max_mhz) + ' MHz max'); }).join(' / ');
		this.cpuTopology.title = _('Maximum frequencies from cpuinfo_max_freq; temperature is the hottest CPU/CPUSS sensor.');
		while (this.cpuCores.firstChild) this.cpuCores.removeChild(this.cpuCores.firstChild);
		cpu.cores.forEach(L.bind(function(core) {
			var old = p && p.cores.filter(function(x) { return x.id === core.id; })[0], u = usage(core.ticks, old && old.ticks);
			var bar = E('progress', { max: 100, value: u == null ? 0 : u, hidden: u == null || !core.online, 'aria-label': 'CPU ' + core.id, 'aria-valuetext': core.online ? (u == null ? _('Measuring') : u.toFixed(1) + '%') : _('Offline') });
			this.cpuCores.appendChild(E('div', { 'class': 'wayne-core', title: core.role + ' · ' + shown(core.current_mhz == null ? null : Math.round(core.current_mhz), ' MHz') }, [E('span', {}, String(core.id)), bar]));
		}, this));
		setField(this.ramTemperature, thermal(mem));
		var gpuPercent = m.gpu && m.gpu.usage_percent;
		setResource(this.gpu, gpuPercent == null ? _('Unavailable') : gpuPercent.toFixed(1) + '%', gpuPercent == null ? _('No readable KGSL load node.') : shown(m.identity && m.identity.gpu) + ' · ' + _('GPU load'), gpuPercent);
		this.gpu.detail.title = m.gpu && m.gpu.usage_source || '';
		setResource(this.ram, ramPercent == null ? _('Unavailable') : ramPercent.toFixed(1) + '%', bytes(mem.used_bytes) + ' / ' + bytes(mem.total_bytes) + ' · ' + _('used'), ramPercent);
		setResource(this.disk, diskPercent == null ? _('Unavailable') : diskPercent.toFixed(1) + '%', bytes(disk.used_bytes) + ' / ' + bytes(disk.total_bytes) + ' · ' + bytes(disk.available_bytes) + ' ' + _('free'), diskPercent);
		plot(this.charts.storage, m.uptime, [diskPercent]);
		if (d.ok && (!this.lastSignalUptime || d.uptime > this.lastSignalUptime || !previous)) { plot(this.charts.signal, m.uptime, [d.lte && d.lte.signal.rsrp]); this.lastSignalUptime = d.uptime; }
		['network', 'wifi'].forEach(L.bind(function(kind) {
			var list = m.graphs && m.graphs[kind] ? m.graphs[kind].interfaces : (m.interfaces || []).filter(function(i) { return i.kind === kind; }), before = previous && previous.interfaces;
			var rx = 0, tx = 0, complete = !!(list.length && before), dt = previous ? m.uptime - previous.uptime : 0;
			list.forEach(function(i) {
				var old = before && before.filter(function(x) { return x.name === i.name; })[0];
				var r = old && rate(i.rx_bytes, old.rx_bytes, dt), t = old && rate(i.tx_bytes, old.tx_bytes, dt);
				if (r == null || t == null) complete = false; else { rx += r; tx += t; }
			});
			var output = kind === 'network' ? this.networkRate : this.wifiRate;
			var readable = list.length && list.every(function(i) { return i.rx_bytes != null && i.tx_bytes != null; });
			output.textContent = !list.length ? _('Interface unavailable') : !readable ? _('Unavailable (interface counters missing)') : !complete ? _('Measuring… next sample needed') : 'RX ' + rx.toFixed(2) + ' · TX ' + tx.toFixed(2) + ' Mbps';
			output.title = list.map(function(i) { return i.name; }).join(', ') + ' · ' + _('RX/TX from the router interface perspective');
			plot(this.charts[kind], m.uptime, [complete ? rx : null, complete ? tx : null]);
		}, this));
		this.previousMetrics = m;
	},
	render: function(sample) {
		var first = !this.root, d = sample && sample.status || sample;
		if (first) this.build();
		this.updateMetrics(sample && sample.metrics, d || {});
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
		var tone = !battery.present || battery.percent == null ? 'unknown' : battery.charging || battery.status === 'Full' ? 'success' : battery.percent <= 15 ? 'danger' : battery.plugged || battery.status === 'Not charging' || battery.status === 'Discharging' ? 'warning' : 'unknown';
		this.batteryGraphic.setAttribute('data-tone', tone);
		this.batteryState.setAttribute('data-tone', tone);
		this.batteryCard.setAttribute('data-charge-state', tone);
		this.batteryGraphic.setAttribute('aria-valuetext', battery.percent == null ? _('Unavailable') : battery.percent + '% · ' + battery.status);
		if (battery.percent != null) this.batteryGraphic.setAttribute('aria-valuenow', battery.percent); else this.batteryGraphic.removeAttribute('aria-valuenow');
		this.batteryMeter.style.width = (battery.percent == null ? 0 : battery.percent) + '%';
		this.batteryDetail.textContent = battery.present ? shown(battery.temperature_c, ' °C') + ' · ' + _('Battery temperature') : _('No physical Battery power supply was found.');
		this.batteryDetail.title = battery.source || '';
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
