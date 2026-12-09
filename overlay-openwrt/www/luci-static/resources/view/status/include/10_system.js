'use strict';
'require baseclass';
'require rpc';

var board = rpc.declare({ object: 'system', method: 'board', expect: {} });
var info = rpc.declare({ object: 'system', method: 'info', expect: {} });
var version = rpc.declare({ object: 'luci', method: 'getVersion', expect: {} });
var metrics = rpc.declare({ object: 'wayne.dashboard', method: 'metrics', expect: {} });
function shown(v) { return v == null || v === '' ? _('Unavailable') : String(v); }
return baseclass.extend({
	title: _('System'),
	load: function() { return Promise.all([board(), info(), version(), metrics().catch(function() { return {}; })]); },
	render: function(data) {
		var b = data[0], s = data[1], v = data[2], m = data[3];
		var cpu = m.cpu || {}, gpu = m.gpu || {}, memory = m.memory || {}, identity = m.identity || {};
		var clusters = (cpu.clusters || []).map(function(c) { return c.cores + '× ' + (identity.core_arch ? identity.core_arch + ' ' : '') + c.role.toLowerCase() + (c.max_mhz == null ? '' : ' @ ' + Math.round(c.max_mhz) + ' MHz max'); }).join(' + ');
		var sensors = (cpu.sensors || []).map(function(t) { return t.name + ': ' + t.temperature_c.toFixed(1) + ' °C'; }).join(' · ');
		var gpuSensors = (gpu.sensors || []).map(function(t) { return t.name + ': ' + t.temperature_c.toFixed(1) + ' °C'; }).join(' · ');
		var memorySensors = (memory.sensors || []).map(function(t) { return t.name + ': ' + t.temperature_c.toFixed(1) + ' °C'; }).join(' · ');
		var fields = [
			[_('Hostname'), b.hostname], [_('Model'), identity.model || b.model],
			[_('SoC'), identity.soc || b.system],
			[_('CPU topology (observed cluster frequencies)'), cpu.count ? cpu.count + ' ' + _('cores') + ' · ' + clusters : _('CPU topology unavailable')],
			[_('CPU temperature (live peak)'), cpu.temperature_c == null ? _('Unavailable') : cpu.temperature_c.toFixed(1) + ' °C'],
			[_('GPU temperature'), gpu.temperature_c == null ? _('Unavailable') : gpu.temperature_c.toFixed(1) + ' °C'],
			[_('GPU load'), gpu.usage_percent == null ? _('Unavailable') : gpu.usage_percent.toFixed(1) + '%'],
			[_('GPU clock'), gpu.current_mhz == null ? _('Unavailable') : gpu.current_mhz + ' MHz'],
			[_('RAM temperature'), memory.temperature_c == null ? _('Unavailable') : memory.temperature_c.toFixed(1) + ' °C'],
			[_('Target Platform'), (b.release || {}).target],
			[_('Firmware Version'), ((b.release || {}).description || '') + ' / ' + (v.branch || 'LuCI') + ' ' + (v.revision || '')],
			[_('Kernel Version'), b.kernel],
			[_('Local Time'), s.localtime ? new Date(s.localtime * 1000).toISOString().replace('T', ' ').replace('.000Z', '') : null],
			[_('Uptime'), s.uptime == null ? null : '%t'.format(s.uptime)],
			[_('Load Average'), Array.isArray(s.load) ? s.load.map(function(n) { return (n / 65535).toFixed(2); }).join(', ') : null]
		];
		var rows = fields.map(function(f) {
			var source = f[0] === _('CPU temperature (live peak)') ? sensors : f[0] === _('GPU temperature') ? gpuSensors : f[0] === _('RAM temperature') ? memorySensors : '';
			return E('div', {}, [E('dt', {}, f[0]), E('dd', { title: source }, shown(f[1]))]);
		});
		return E('div', { 'class': 'wayne-dashboard', 'data-wayne-system': 'true' }, [
			E('link', { rel: 'stylesheet', href: L.resource('view/wayne-modem/dashboard.css') }),
			E('section', { 'class': 'wayne-tile', 'aria-label': _('System information') }, [E('h4', {}, _('System information')), E('dl', { 'class': 'wayne-system-grid' }, rows)])
		]);
	}
});
