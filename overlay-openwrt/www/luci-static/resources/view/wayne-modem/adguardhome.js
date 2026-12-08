'use strict';
'require view';
'require uci';

return view.extend({
	load: function() {
		return uci.load('adguardhome');
	},
	render: function() {
		const enabled = uci.get('adguardhome', 'config', 'enabled') === '1';
		const setup = new URL(window.location.href);
		setup.port = '3000';
		setup.protocol = 'http:';
		setup.pathname = '/';
		setup.search = '';
		setup.hash = '';
		return E('div', {}, [
			E('h2', {}, _('AdGuard Home')),
			E('p', {}, _('The AdGuard Home package provides its own web interface, not a native LuCI configuration page.')),
			E('p', {}, enabled ? _('The service is enabled in UCI. This does not prove the process is running.') : _('The service is disabled by default. It has not been started automatically to avoid taking over DNS from dnsmasq.')),
			E('p', {}, [ _('Initial setup address (default port 3000): '), E('a', { href: setup.href, target: '_blank', rel: 'noopener noreferrer' }, setup.href) ]),
			E('p', {}, _('If AdGuard Home has already been configured, use its configured web address instead. Enable it intentionally through System → Startup and /etc/config/adguardhome; coordinate the DNS port with dnsmasq first.'))
		]);
	},
	handleSaveApply: null,
	handleSave: null,
	handleReset: null
});
