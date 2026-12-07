'use strict';
'require dom';
'require fs';
'require ui';
'require uci';
'require poll';
'require view';

/*
 * LuCI status + control page for the wayne (sdm660) built-in modem.
 *
 * Backend: /usr/lib/wayne/wayne-modem-status.sh (read) and
 * /usr/lib/wayne/wayne-modem-ctl.sh (write), invoked through rpcd file.exec
 * (see acl.d/luci-app-wayne-modem.json). The status helper is a STATELESS
 * mmcli --output-json reader — ModemManager already owns the live modem
 * state, so we query it on demand (client-side poll) instead of running a
 * resident poller that would duplicate MM's state and add a failure mode.
 */

var STATUS_BIN = '/usr/lib/wayne/wayne-modem-status.sh';
var CTL_BIN = '/usr/lib/wayne/wayne-modem-ctl.sh';
var POLL_SECS = 5;

function fmtBytes(n) {
	var v = parseFloat(n);
	if (isNaN(v)) { return '--'; }
	var units = [ 'B', 'KiB', 'MiB', 'GiB' ];
	var i = 0;
	while (v >= 1024 && i < units.length - 1) { v /= 1024; i++; }
	return (i === 0 ? v.toFixed(0) : v.toFixed(1)) + ' ' + units[i];
}

function fmtDuration(secs) {
	var s = parseInt(secs, 10);
	if (isNaN(s)) { return '--'; }
	var d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600),
	    m = Math.floor((s % 3600) / 60), ss = s % 60;
	function p(x) { return (x < 10 ? '0' : '') + x; }
	if (d > 0) { return d + 'd ' + p(h) + ':' + p(m) + ':' + p(ss); }
	return p(h) + ':' + p(m) + ':' + p(ss);
}

/* One label/value row; value may be an Element or string. */
function row(label, value) {
	return E('tr', {}, [
		E('td', { 'style': 'width:33%;font-weight:bold;white-space:nowrap' }, label),
		E('td', {}, value)
	]);
}

function table(rows) {
	return E('table', { 'class': 'table' }, E('tbody', {}, rows));
}

function section(title, body) {
	return E('div', { 'class': 'cbi-section' }, [
		E('h3', {}, title),
		body
	]);
}

/* A state badge coloured by severity. */
function badge(text, kind) {
	var color = { ok: '#2e9e5b', warn: '#c8871a', bad: '#c0392b', info: '#4a6da7' }[kind || 'info'];
	return E('span', {
		'style': 'display:inline-block;padding:2px 10px;border-radius:10px;' +
		         'background:' + color + ';color:#fff;font-weight:bold;font-size:90%'
	}, text);
}

/* Render the whole status panel from one parsed status JSON. */
function renderStatus(data) {
	if (!data || data.present !== true) {
		return E('div', { 'class': 'alert-message warning' },
			_('Modem not detected. ModemManager reports no modem — check that ' +
			  'the modem booted (logread | grep modem-boot) and that the qrtr0 ' +
			  'control port and rmnet_ipa0 data port were paired.'));
	}

	var g = (data.modem || {}).generic || {};
	var g3 = (data.modem || {})['3gpp'] || {};
	var sig = data.signal || {};
	var lte = sig.lte || {};
	var b = (data.bearer || {});
	var bs = b.status || {};
	var bprop = b.properties || {};
	var ip4 = b['ipv4-config'] || {};
	var ip6 = b['ipv6-config'] || {};
	var stats = b.stats || {};

	var sq = g['signal-quality'] || {};
	var sqVal = parseInt(sq.value, 10);
	var sqKind = (isNaN(sqVal) ? 'info' : (sqVal >= 60 ? 'ok' : (sqVal >= 30 ? 'warn' : 'bad')));
	var state = g.state || '--';
	var stateKind = (state === 'connected' ? 'ok' : (state === 'registered' ? 'warn' : 'bad'));

	var rows = [];
	rows.push(row(_('State'), badge(state.toUpperCase(), stateKind)));
	rows.push(row(_('Access technology'), (g['access-technologies'] || []).join(', ') || '--'));
	rows.push(row(_('Signal quality'), [
		badge((isNaN(sqVal) ? '--' : sqVal + '%'), sqKind), ' ',
		E('span', { 'style': 'color:#888' }, sq.recent === 'yes' ? _('(recent)') : _('(stale)'))
	]));
	rows.push(row(_('Power state'), g['power-state'] || '--'));
	rows.push(row(_('Firmware'), g.revision || '--'));
	rows.push(row(_('IMEI'), g3.imei || g['equipment-identifier'] || '--'));
	rows.push(row(_('Own number'), (g['own-numbers'] || []).join(', ') || '--'));
	rows.push(row(_('Ports'), (g.ports || []).join(', ') || '--'));

	var regRows = [];
	regRows.push(row(_('Operator'), [ g3['operator-name'] || '--', ' ',
		E('span', { 'style': 'color:#888' }, g3['operator-code'] || '') ]));
	regRows.push(row(_('Registration'), badge((g3['registration-state'] || '--').toUpperCase(),
		g3['registration-state'] === 'home' ? 'ok' : 'warn')));
	regRows.push(row(_('Packet service'), g3['packet-service-state'] || '--'));

	var sigRows = [];
	sigRows.push(row(_('RSRP'), lte.rsrp ? lte.rsrp + ' dBm' : '--'));
	sigRows.push(row(_('RSRQ'), lte.rsrq ? lte.rsrq + ' dB' : '--'));
	sigRows.push(row(_('RSSI'), lte.rssi ? lte.rssi + ' dBm' : '--'));
	sigRows.push(row(_('SNR'), lte.snr ? lte.snr + ' dB' : '--'));
	sigRows.push(row(_('Sample rate'), (sig.refresh || {}).rate ? (sig.refresh.rate + ' s') : '--'));

	var bearerRows = [];
	bearerRows.push(row(_('Connected'),
		badge((bs.connected === 'yes' ? _('YES') : _('NO')), bs.connected === 'yes' ? 'ok' : 'warn')));
	bearerRows.push(row(_('Interface'), bs.interface || '--'));
	bearerRows.push(row(_('APN'), bprop.apn || '--'));
	bearerRows.push(row(_('Multiplexed'), bs.multiplexed || '--'));
	bearerRows.push(row(_('IPv4 address'), ip4.address ? (ip4.address + '/' + (ip4.prefix || '')) : '--'));
	bearerRows.push(row(_('Gateway'), ip4.gateway || '--'));
	bearerRows.push(row(_('DNS'), (ip4.dns || []).join(', ') || '--'));
	bearerRows.push(row(_('MTU'), ip4.mtu || '--'));
	bearerRows.push(row(_('IPv6 address'), ip6.address ? (ip6.address + '/' + (ip6.prefix || '')) : '--'));
	bearerRows.push(row(_('Received'), fmtBytes(stats['bytes-rx'])));
	bearerRows.push(row(_('Sent'), fmtBytes(stats['bytes-tx'])));
	bearerRows.push(row(_('Session duration'), fmtDuration(stats.duration)));

	return E('div', {}, [
		section(_('Modem'), table(rows)),
		E('div', { 'class': 'cbi-section' }, [
			E('div', { 'style': 'display:flex;flex-wrap:wrap;gap:24px' }, [
				E('div', { 'style': 'flex:1;min-width:280px' }, [
					E('h3', {}, _('Registration')),
					table(regRows)
				]),
				E('div', { 'style': 'flex:1;min-width:280px' }, [
					E('h3', {}, _('LTE signal')),
					table(sigRows)
				])
			])
		]),
		section(_('Bearer / data connection'), table(bearerRows))
	]);
}

return view.extend({
	load: function() {
		return uci.load('wayne-modem');
	},

	fetchStatus: function() {
		return fs.exec(STATUS_BIN).then(function(res) {
			try {
				return JSON.parse(res.stdout);
			}
			catch (e) {
				return { present: false, error: 'bad-json', detail: String(e) };
			}
		}, function(err) {
			return { present: false, error: 'exec-failed', detail: String(err) };
		});
	},

	/* Run a control action and report the outcome. */
	runAction: function(action, ev) {
		var self = this;
		var btn = ev && ev.target;
		if (btn) { btn.disabled = true; }
		return fs.exec(CTL_BIN, [ action ]).then(function(res) {
			var out = {};
			try { out = JSON.parse(res.stdout); } catch (e) {}
			var ok = (out.ok === true || out.ok === 'true');
			ui.addNotification(null,
				E('p', {}, [ _('Modem action %s: %s').format(action, ok ? _('succeeded') : _('failed')),
				             E('br'), out.detail || res.stderr || '' ]),
				ok ? 'info' : 'error');
			if (btn) { btn.disabled = false; }
			return self.refresh();
		}, function(err) {
			ui.addNotification(null, E('p', {}, _('Modem action %s failed: %s').format(action, String(err))), 'error');
			if (btn) { btn.disabled = false; }
		});
	},

	saveApn: function(ev) {
		var self = this;
		var val = (this.apnInput && this.apnInput.value || '').trim();
		if (!val) {
			ui.addNotification(null, E('p', {}, _('APN must not be empty')), 'error');
			return;
		}
		uci.set('wayne-modem', 'main', 'apn', val);
		return uci.save().then(function() {
			return uci.apply();
		}).then(function() {
			ui.addNotification(null, E('p', {}, _('APN saved as "%s". Press Connect to use it.').format(val)), 'info');
		}, function(err) {
			ui.addNotification(null, E('p', {}, _('Failed to save APN: %s').format(String(err))), 'error');
		});
	},

	refresh: function() {
		var self = this;
		return this.fetchStatus().then(function(data) {
			var body = self.statusBody;
			if (body) {
				dom.content(body, renderStatus(data));
			}
			return data;
		});
	},

	render: function() {
		var self = this;

		var statusBody = E('div', {}, E('p', {}, _('Loading modem status…')));
		this.statusBody = statusBody;

		/* Control buttons — each maps to one wayne-modem-ctl.sh action. */
		function ctlButton(label, action, style, confirmMsg) {
			return E('button', {
				'class': 'cbi-button cbi-button-' + (style || 'action'),
				'style': 'margin-right:8px;margin-bottom:8px',
				'click': ui.createHandlerFn(self, 'runAction', action)
			}, label);
		}

		var controls = E('div', { 'class': 'cbi-section' }, [
			E('h3', {}, _('Controls')),
			E('p', {}, _('These drive ModemManager over the system bus. Connect uses the APN below. ' +
			             'Disconnect/Disable drop the LTE data connection until you Connect/Enable again.')),
			ctlButton(_('Connect'), 'connect', 'apply'),
			ctlButton(_('Disconnect'), 'disconnect', 'reset'),
			ctlButton(_('Enable radio'), 'enable', 'action'),
			ctlButton(_('Disable radio'), 'disable', 'negative'),
			ctlButton(_('Restart ModemManager'), 'restart-mm', 'negative')
		]);

		/* APN setting (persisted to wayne-modem.main.apn). */
		this.apnInput = E('input', {
			'type': 'text',
			'class': 'cbi-input-text',
			'value': uci.get('wayne-modem', 'main', 'apn') || 'internet',
			'style': 'max-width:320px;margin-right:8px'
		});
		var settings = E('div', { 'class': 'cbi-section' }, [
			E('h3', {}, _('Settings')),
			E('div', { 'class': 'cbi-value' }, [
				E('label', { 'style': 'font-weight:bold;margin-right:12px' }, _('Data APN')),
				this.apnInput,
				E('button', {
					'class': 'cbi-button cbi-button-save',
					'click': ui.createHandlerFn(self, 'saveApn')
				}, _('Save APN'))
			]),
			E('div', { 'style': 'color:#888;margin-top:6px' },
				_('Poll rate for LTE signal sampling: %s s (wayne-modem.main.poll_rate).')
					.format(uci.get('wayne-modem', 'main', 'poll_rate') || '30'))
		]);

		var root = E('div', {}, [
			E('h2', {}, _('Wayne Modem')),
			E('div', { 'class': 'cbi-map-descr' },
				_('Live status and control for the built-in sdm660 modem (qcom-soc / QRTR / IPA). ' +
				  'Data is read from ModemManager on demand; the panel refreshes every %d s.')
				  .format(POLL_SECS)),
			statusBody,
			controls,
			settings
		]);

		/* Initial fetch, then poll. */
		self.refresh();
		poll.add(self.refresh.bind(self), POLL_SECS);

		return root;
	},

	handleSaveApply: null,
	handleSave: null,
	handleReset: null
});