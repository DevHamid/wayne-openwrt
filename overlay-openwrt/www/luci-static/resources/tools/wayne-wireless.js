'use strict';
'require uci';
'require rpc';
'require baseclass';

const callTxPowerList = rpc.declare({
	object: 'iwinfo',
	method: 'txpowerlist',
	params: [ 'device' ],
	expect: { results: [] }
});

function isIcnss(section) {
	return uci.get('wireless', section, 'path') === 'platform/soc/18800000.qcom,icnss';
}

return baseclass.extend({
	isIcnss: isIcnss,

	txPowerList: function(section) {
		// This vendor backend terminates rpcd on txpowerlist, losing every session.
		return isIcnss(section) ? Promise.resolve([]) : callTxPowerList(section);
	},

	configureTxPower: function(option, section) {
		if (!isIcnss(section))
			return;

		option.readonly = true;
		option.description = 'TX-power enumeration is unavailable on the ICNSS driver because it terminates rpcd. The current setting is preserved; SSID, channel and security remain editable.';
		const configured = uci.get('wireless', section, 'txpower');
		if (configured != null && configured !== '')
			option.value(configured, configured + ' dBm (configured; enumeration unavailable)');
	}
});
