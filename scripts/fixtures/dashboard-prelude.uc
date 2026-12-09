let files = {
	'/proc/uptime': '1000.0 0.0\n',
	'/usr/lib/wayne/wayne-modem-ctl.sh': '# fixture controller',
	'/sys/class/power_supply/battery/type': 'Battery\n',
	'/sys/class/power_supply/battery/capacity': '72\n',
	'/sys/class/power_supply/battery/status': 'Charging\n',
	'/sys/class/power_supply/battery/temp': '325\n',
	'/sys/class/power_supply/usb/online': '1\n',
	'/sys/class/rfkill/rfkill0/type': 'bluetooth\n',
	'/sys/class/rfkill/rfkill0/soft': '1\n',
	'/sys/class/rfkill/rfkill0/hard': '0\n',
	'/sys/class/modem-boot/modem0/state': 'online\n',
	'/sys/class/leds/led:torch_2/max_brightness': '150\n',
	'/sys/class/leds/led:torch_2/brightness': '90\n',
	'/sys/class/leds/led:switch_1/max_brightness': '255\n',
	'/sys/class/leds/led:switch_1/brightness': '0\n',
	'/sys/class/leds/flashlight/max_brightness': '255\n',
	'/sys/class/leds/flashlight/brightness': '0\n',
	'/var/run/wayne-radio/status.json': '{"sample_uptime":990,"signal":{"lte":{"rsrp":"--"}},"serving":{"rsrp":-105,"rsrq":-11},"rf":{"band":"eutran-1"},"sim":{"primary_gw_slot":1}}'
};
let commands = [], calls = [], state = 'connected', wifi_up = true, fail_data = false, absent = false;
let uim_help = '--uim-get-card-status --uim-change-provisioning-session';
function readfile(path) { return files[path]; };
function writefile(path, data) { files[path] = data; return length(data); };
function unlink(path) { delete files[path]; return true; };
function stat(path) { return { mode: 0755 }; };
function glob(path) {
	if (path == '/sys/class/power_supply/*') return ['/sys/class/power_supply/battery'];
	if (path == '/sys/class/rfkill/rfkill*') return ['/sys/class/rfkill/rfkill0'];
	if (path == '/sys/devices/system/cpu/cpu[0-9]*') return ['/sys/devices/system/cpu/cpu0', '/sys/devices/system/cpu/cpu1'];
	if (path == '/sys/class/thermal/thermal_zone*') return ['/sys/class/thermal/thermal_zone0', '/sys/class/thermal/thermal_zone1'];
	return [];
};
function cursor() { return {}; };
function connect(path, timeout) {
	return { error: function() { return null; }, call: function(object, method, args) {
		push(calls, [object, method, args]);
		if (object == 'network.wireless') {
			if (method == 'status') return { radio0: { up: wifi_up, config: { channel: '36' }, interfaces: [
				{ ifname: 'wlan0', config: { mode: 'ap', ssid: '<unsafe SSID>', key: 'SECRET' } }
			] } };
			wifi_up = method == 'up'; return null;
		}
		if (object == 'iwinfo') return { channel: 36 };
		if (object == 'hostapd.wlan0') return { clients: { 'a': {}, 'b': {} } };
		return null;
	} };
};
function popen(cmd, mode) {
	push(commands, cmd);
	let rc = 0, output = '';
	if (index(cmd, '--help-uim') >= 0) output = uim_help;
	else if (index(cmd, '--output-json') >= 0) {
		output = absent ? '{}' : sprintf('%J', { modem: { generic: { plugin: 'qcom-soc', state: state, 'primary-port': 'qrtr0' }, '3gpp': { 'operator-name': 'Fixture operator' } } });
	} else if (index(cmd, '--nas-get-signal-info') >= 0) output = "GSM:\n\tRSSI: '-80 dBm'\nLTE:\n\tRSSI: '-72 dBm'\n\tRSRP: '-104 dBm'\n\tRSRQ: '-12 dB'\n\tSNR: '8.5 dB'\n";
	else if (index(cmd, "'/bin/df'") >= 0) output = 'Filesystem 1024-blocks Used Available Capacity Mounted on\n/dev/root 10000 2000 7500 20% /\n';
	else if (index(cmd, '--disable') >= 0) state = 'disabled';
	else if (index(cmd, '--enable') >= 0) state = 'registered';
	else if (index(cmd, 'wayne-modem-ctl.sh') >= 0) {
		if (!fail_data) state = index(cmd, "'disconnect'") >= 0 ? 'registered' : 'connected';
		output = sprintf('%J', { ok: !fail_data, detail: fail_data ? 'fixture data failure' : 'fixture accepted' });
	}
	return { read: function(how) { return output; }, close: function() { return rc; } };
};
