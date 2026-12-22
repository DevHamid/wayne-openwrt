'use strict';
'require view';
'require poll';
'require dom';
'require modemmanager_helper as helper';

// Keep the status route usable while ModemManager discovers or loses a modem.
function optional(task, fallback) {
	return Promise.resolve().then(task).catch(function() { return fallback; });
}
function list(value) { return Array.isArray(value) ? value : []; }
function display(value) {
	if (Array.isArray(value)) return value.join(', ');
	return value == null ? _('Unavailable') : String(value);
}

return view.extend({
	load: function() {
		return optional(function() { return helper.getModems(); }, []).then(function(modems) {
			return Promise.all(list(modems).filter(function(item) {
				return item && item.modem && item.modem.generic;
			}).map(function(item) {
				// The feed helper expects sim-slots to be an array.
				item.modem.generic['sim-slots'] = list(item.modem.generic['sim-slots']);
				return Promise.all([
					optional(function() { return helper.getModemSims(item.modem); }, []),
					optional(function() { return helper.getModemLocation(item.modem); }, null)
				]).then(function(data) {
					return Object.assign({}, item, { sims: list(data[0]), location: data[1] });
				});
			}));
		});
	},
	pollData: function(container) {
		poll.add(function() {
			return this.load().then(function(data) {
				dom.content(container, this.renderContent(data));
			}.bind(this));
		}.bind(this));
	},
	renderSection: function(title, rows) {
		return E('div', { 'class': 'cbi-section' }, [
			E('h3', {}, title),
			E('table', { 'class': 'table' }, rows.map(function(row) {
				return E('tr', { 'class': 'tr' }, [
					E('th', { 'class': 'th', 'width': '33%' }, row[0]),
					E('td', { 'class': 'td' }, display(row[1]))
				]);
			}))
		]);
	},
	renderContent: function(modems) {
		if (!list(modems).length)
			return E('div', { 'class': 'cbi-section' }, [
				E('p', {}, _('No modem available. Waiting for ModemManager; this page refreshes automatically.'))
			]);
		return E('div', {}, list(modems).filter(function(item) {
			return item && item.modem;
		}).map(function(item) {
			var generic = item.modem.generic || {};
			var registration = item.modem['3gpp'] || {};
			var location = (((item.location || {}).modem || {}).location || {})['3gpp'] || {};
			var quality = (generic['signal-quality'] || {}).value;
			var sections = [
				E('h2', {}, display(generic.device)),
				this.renderSection(_('Modem Info'), [
					[_('Manufacturer'), generic.manufacturer], [_('Model'), generic.model],
					[_('Revision'), generic.revision], [_('IMEI'), registration.imei],
					[_('Device Identifier'), generic['device-identifier']],
					[_('Power State'), generic['power-state']], [_('State'), generic.state],
					[_('Failed Reason'), generic['state-failed-reason']]
				]),
				this.renderSection(_('Network Registration'), [
					[_('Mobile Number'), generic['own-numbers']],
					[_('Access Technologies'), generic['access-technologies']],
					[_('Operator'), registration['operator-name']],
					[_('Operator Code'), registration['operator-code']],
					[_('Registration State'), registration['registration-state']],
					[_('Packet Service State'), registration['packet-service-state']],
					[_('Signal Quality'), quality == null ? null : quality + '%']
				]),
				this.renderSection(_('Cell Location'), [
					['CID', location.cid], ['LAC', location.lac], ['MCC', location.mcc],
					['MNC', location.mnc], ['TAC', location.tac]
				])
			];
			list(item.sims).filter(function(sim) {
				return sim && sim.sim && sim.sim.properties;
			}).forEach(function(sim) {
				var properties = sim.sim.properties;
				sections.push(this.renderSection(_('SIM'), [
					[_('Active'), properties.active], [_('Operator Name'), properties['operator-name']],
					['ICCID', properties.iccid], ['IMSI', properties.imsi]
				]));
			}, this);
			return E('div', { 'class': 'cbi-section' }, sections);
		}, this));
	},
	render: function(modems) {
		var container = E('div');
		dom.content(container, this.renderContent(modems));
		this.pollData(container);
		return E('div', {}, [E('h2', {}, _('Cellular Network')), container]);
	},
	handleSaveApply: null,
	handleSave: null,
	handleReset: null
});
