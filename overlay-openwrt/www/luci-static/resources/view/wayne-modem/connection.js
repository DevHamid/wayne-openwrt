'use strict';
'require view';
'require fs';
'require poll';
'require dom';
'require uci';

function shown(value) { return value == null || value === '' ? _('Unavailable') : String(value); }
function row(label, value) { return E('tr', {}, [E('th', {}, label), E('td', {}, shown(value))]); }
function modemLabel(kind) {
	var hn = uci.get('system', '@system[0]', 'hostname');
	return (hn != null && hn.trim() !== '') ? hn.trim() + "'s " + kind : 'Pocket ' + kind;
}

return view.extend({
	refresh: function() {
		var self = this;
		return fs.exec('/usr/lib/wayne/wayne-modem-status.sh', []).then(function(result) {
			if (result.code !== 0) throw new Error(result.stderr || _('Modem status helper failed'));
			var data = JSON.parse(result.stdout);
			if (!data.present) throw new Error(data.detail || _('Modem not detected. Check ModemManager and modem boot logs.'));
			var generic = (data.modem || {}).generic || {}, registration = (data.modem || {})['3gpp'] || {};
			var bearer = data.bearer || {}, status = bearer.status || {}, ip = bearer['ipv4-config'] || {};
			dom.content(self.body, E('table', {'class':'table'}, [E('tbody', {}, [
				row(_('State'), generic.state), row(_('Operator'), registration['operator-name']),
				row(_('Registration'), registration['registration-state']), row(_('Firmware'), generic.revision),
				row(_('IMEI'), registration.imei || generic['equipment-identifier']),
				row(_('Data interface'), status.interface), row(_('Active APN'), (bearer.properties || {}).apn),
				row(_('IPv4 address'), ip.address), row(_('Gateway'), ip.gateway),
				row(_('DNS'), (ip.dns || []).join(', '))
			]) ]));
			self.notice.textContent = _('Updated ') + new Date().toLocaleTimeString();
		}).catch(function(error) {
			self.notice.textContent = _('Live modem status failed: ') + String(error);
			dom.content(self.body, E('p', {}, _('Modem readings unavailable. This page retries every 10 seconds.')));
		});
	},
	render: function() {
		this.body = E('div', {}, _('Loading modem identity and connection…'));
		this.notice = E('p', {role:'status'});
		var root = E('div', {}, [E('h2', {}, modemLabel('Modem')), this.body, this.notice,
			E('a', {'class':'cbi-button', href:L.url('admin','modem','dashboard') + '#ns-connection'}, _('Manage connection and APN on Dashboard')),
			E('p', {}, _('Band, mode and SIM policy remain in the radio page. This page only reads ModemManager.'))
		]);
		this.refresh(); poll.add(this.refresh.bind(this), 10); return root;
	},
	handleSaveApply:null,
	handleSave:null,
	handleReset:null
});
