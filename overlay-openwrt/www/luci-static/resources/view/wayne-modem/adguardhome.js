'use strict';
'require view';
'require uci';
'require fs';
'require rpc';
'require ui';

const callServiceList = rpc.declare({
	object: 'service', method: 'list', params: [ 'name' ], expect: {}
});

return view.extend({
	load: function() {
		return Promise.all([uci.load('adguardhome'), callServiceList('adguardhome')]);
	},
	render: function(data) {
		const enabled = uci.get('adguardhome', 'config', 'enabled') === '1';
		const instances = ((data[1] || {}).adguardhome || {}).instances || {};
		const running = Object.values(instances).some(function(i) { return i.running; });
		const setup = new URL(window.location.href);
		setup.port = '3000';
		setup.protocol = 'http:';
		setup.pathname = '/';
		setup.search = '';
		setup.hash = '';
		return E('div', {}, [
			E('h2', {}, _('AdGuard Home')),
			E('p', {}, _('AdGuard Home has its own web interface. It is optional and does not replace dnsmasq automatically.')),
			E('p', {}, running ? _('Service running.') : enabled ? _('Service enabled but not running. Check System Log for startup errors.') : _('Service disabled. Start it below to open the setup wizard.')),
			E('button', { 'class': 'btn cbi-button-action', disabled: running || null,
				click: ui.createHandlerFn(this, function() {
					return fs.exec('/usr/lib/wayne/wayne-adguardhome', ['start']).then(function(result) {
						if (result.code !== 0) throw new Error(result.stderr || _('Start failed'));
						window.location.reload();
					}).catch(function(error) { ui.addNotification(null, E('p', {}, error.message), 'error'); });
				})
			}, _('Enable and start setup')),
			E('p', {}, [ E('a', { href: setup.href, target: '_blank', rel: 'noopener noreferrer' }, _('Open AdGuard Home (port 3000)')) ]),
			E('h3', {}, _('DNS-safe setup')),
			E('ol', {}, [
				E('li', {}, _('In the wizard keep the web interface on port 3000; choose DNS address 127.0.0.1 and port 5353. Set your own administrator credentials.')),
				E('li', {}, _('After the wizard, restart AdGuard Home in System → Startup to drop the first-run root privileges to its dedicated user. Keep DNS on the unprivileged port 5353.')),
				E('li', {}, _('Leave dnsmasq listening on port 53 and providing DHCP. Do not enable the AdGuard DHCP server. Starting this service alone leaves existing DNS unchanged.')),
				E('li', {}, _('After completing setup and checking AdGuard DNS, optionally use Network → DHCP and DNS → DNS forwardings: 127.0.0.1#5353. Disable use of the ISP resolv file only when you want all public queries filtered. Give AdGuard independent upstream resolvers, not 127.0.0.1:53, to avoid a forwarding loop.')),
				E('li', {}, _('To roll back filtering, remove that forwarding and restore the resolv file before stopping AdGuard. If you changed its web port, open the configured address instead.'))
			])
		]);
	},
	handleSaveApply: null,
	handleSave: null,
	handleReset: null
});
