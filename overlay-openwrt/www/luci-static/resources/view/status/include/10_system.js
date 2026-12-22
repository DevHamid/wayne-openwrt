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
		var b = data[0], s = data[1], v = data[2], m = data[3], cpu = m.cpu || {}, identity = m.identity || {};
		var clusters = (cpu.clusters || []).map(function(c) { return c.cores + '× ' + c.role.toLowerCase() + (c.max_mhz == null ? '' : ' @ ' + Math.round(c.max_mhz) + ' MHz max'); }).join(' + ');
		var sensors = (cpu.sensors || []).map(function(t) { return t.name + ': ' + t.temperature_c.toFixed(1) + ' °C'; }).join(' · ');
		var fields = [
			[_('Hostname'), b.hostname], [_('Model'), identity.model || b.model],
			[_('SoC'), identity.soc || b.system],
			[_('CPU topology (kernel-reported)'), cpu.count ? cpu.count + ' ' + _('cores') + ' · ' + clusters : _('CPU topology unavailable')],
			[_('CPU temperature (live peak)'), cpu.temperature_c == null ? _('CPU thermal sensors unavailable') : cpu.temperature_c.toFixed(1) + ' °C'],
			[_('Target Platform'), (b.release || {}).target],
			[_('Firmware Version'), ((b.release || {}).description || '') + ' / ' + (v.branch || 'LuCI') + ' ' + (v.revision || '')],
			[_('Kernel Version'), b.kernel],
			[_('Local Time'), s.localtime ? new Date(s.localtime * 1000).toISOString().replace('T', ' ').replace('.000Z', '') : null],
			[_('Uptime'), s.uptime == null ? null : '%t'.format(s.uptime)],
			[_('Load Average'), Array.isArray(s.load) ? s.load.map(function(n) { return (n / 65535).toFixed(2); }).join(', ') : null]
		];
		var rows = fields.map(function(f) { return E('tr', { 'class': 'tr' }, [E('td', { 'class': 'td left', style: 'width:33%' }, f[0]), E('td', { 'class': 'td left', title: f[0] === _('CPU temperature (live peak)') ? sensors : '' }, shown(f[1]))]); });
		return E('table', { 'class': 'table', 'data-wayne-system': 'true' }, rows);
	}
});
