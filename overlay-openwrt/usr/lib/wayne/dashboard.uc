#!/usr/bin/ucode
// Battery fields follow BFR-WEBUI-GO's sysfs approach, without Android services.
import { readfile, writefile, glob, popen, unlink, stat } from 'fs';
import { connect } from 'ubus';
import { cursor } from 'uci';
import { parse_uim, sim_usim_aid, primary_gw_slot, sim_can_switch } from './radio-lib.uc';

const AIR = '/var/run/wayne-dashboard-airplane.json';
const FLASH = '/sys/class/leds/flashlight';
const FRONT = '/sys/class/leds/led:torch_2';
const FRONT_SWITCH = '/sys/class/leds/led:switch_1';
const SIM_CONFIRM = 'confirm-sim-switch';
// Data-SIM switching uses the Qualcomm UIM Change Provisioning Session (0x0038)
// operation with the primary-GW session type. This is a different operation from
// the physical-slot mapping (Switch Slot 0x0046), which this firmware rejects via
// Get Slot Status NotSupported. Verified on device: activating the destination
// slot's USIM moves primary-GW provisioning to that card and is reversible.
const SIM_SESSION_TYPE = 'primary-gw-provisioning';
const SIM_UNAVAILABLE = 'Data-SIM switching needs a present USIM in both slots.';
const bus = connect(null, 3000);
function decode(s) { try { return json(s); } catch (e) { return null; } };
function text(path) { let s = readfile(path); return s == null ? null : trim(s); };
function number(s) {
	return s != null && match('' + s, /^-?[0-9]+(\.[0-9]+)?$/) ? +s : null;
};
function quote(s) { return "'" + replace('' + s, /'/g, "'\\''") + "'"; };
function run(args) {
	let quoted = [];
	for (let arg in args) push(quoted, quote(arg));
	let p = popen(join(' ', quoted) + ' 2>&1', 'r');
	if (!p) return { rc: -1, text: 'Cannot start command' };
	let output = p.read('all');
	return { rc: p.close(), text: output || '' };
};
function call(object, method, args) {
	return bus ? bus.call(object, method, args || {}) : null;
};
function uptime() { return number(split(text('/proc/uptime') || '', ' ')[0]); };
function mm(args) {
	let argv = ['/usr/bin/mmcli', '--timeout=5', '-m', 'any'];
	for (let arg in args) push(argv, arg);
	return run(argv);
};
function modem() {
	let r = mm(['--output-json']);
	let m = (decode(r.text) || {}).modem;
	return r.rc == 0 && (m?.generic?.plugin == 'qcom-soc') ? m : null;
};
function battery() {
	let paths = glob('/sys/class/power_supply/*') || [];
	// Prefer the physical battery to parallel/BMS pseudo supplies.
	for (let path in paths) {
		if (text(path + '/type') != 'Battery') continue;
		let capacity = number(text(path + '/capacity'));
		let status = text(path + '/status');
		let temp = number(text(path + '/temp'));
		let usb = number(text('/sys/class/power_supply/usb/online'));
		return { present: true, source: path, percent: capacity != null && capacity >= 0 && capacity <= 100 ? capacity : null,
			status: status || 'Unknown', charging: status == 'Charging', plugged: usb == null ? null : usb == 1,
			temperature_c: temp == null || temp < -400 || temp > 1500 ? null : temp / 10.0 };
	}
	return { present: false, percent: null, status: 'Unavailable', source: null };
};
function bluetooth() {
	for (let path in glob('/sys/class/rfkill/rfkill*') || []) {
		if (text(path + '/type') != 'bluetooth') continue;
		let soft = text(path + '/soft'), hard = text(path + '/hard');
		return { supported: soft == '0' || soft == '1', path: path,
			enabled: soft == '0' && hard == '0', blocked: hard == '1',
			reason: hard == '1' ? 'Hardware blocked' : 'Bluetooth radio power only; pairing is not configured here.' };
	}
	return { supported: false, enabled: null, reason: 'No Bluetooth rfkill device found' };
};
function flashlight() {
	let max = number(text(FLASH + '/max_brightness'));
	let cur = number(text(FLASH + '/brightness'));
	if (max == null || max <= 0 || cur == null)
		return { supported: false, enabled: null, on: null, max: null, reason: 'No torch LED brightness node' };
	return { supported: true, enabled: cur > 0, on: cur > 0, max: max, level: cur };
};
function front_flashlight() {
	let max = number(text(FRONT + '/max_brightness'));
	let cur = number(text(FRONT + '/brightness'));
	let gate = number(text(FRONT_SWITCH + '/brightness'));
	let gate_max = number(text(FRONT_SWITCH + '/max_brightness'));
	if (max == null || max < 90 || cur == null || gate == null || gate_max == null || gate_max < 1)
		return { supported: false, enabled: null, reason: 'Front torch current/switch nodes unavailable' };
	// A preset current alone does not light the front LED: switch_1 gates it.
	return { supported: true, enabled: gate > 0 && cur > 0, level: cur, max: max,
		source: FRONT, switch_source: FRONT_SWITCH, on_level: 90 };
};
function set_front_flashlight(enabled) {
	let f = front_flashlight();
	if (!f.supported) die(f.reason);
	if (writefile(FRONT_SWITCH + '/brightness', '0\n') == null || number(text(FRONT_SWITCH + '/brightness')) != 0)
		die('Cannot disable front torch switch');
	// Use the device-tree operational current (90 mA), not its 150 mA limit.
	if (writefile(FRONT + '/brightness', (enabled ? 90 : 0) + '\n') == null)
		die('Cannot set front torch current');
	if (enabled && writefile(FRONT_SWITCH + '/brightness', '1\n') == null)
		die('Cannot enable front torch switch');
	if (front_flashlight().enabled !== enabled || number(text(FRONT + '/brightness')) != (enabled ? 90 : 0)) {
		writefile(FRONT_SWITCH + '/brightness', '0\n');
		die('Front torch readback mismatch; switch requested off');
	}
};
function wifi() {
	let state = call('network.wireless', 'status'), aps = [], radios = [];
	if (state == null) return { available: false, enabled: null, aps: [], radios: [] };
	for (let name, radio in state) {
		if (!match(name, /^[A-Za-z0-9_]+$/)) continue;
		push(radios, { name: name, up: !!radio.up, pending: !!radio.pending });
		for (let iface in radio.interfaces || []) {
			if (iface.config?.mode != 'ap') continue;
			let info = iface.ifname ? call('iwinfo', 'info', { device: iface.ifname }) : null;
			let clients = iface.ifname && radio.up ? call('hostapd.' + iface.ifname, 'get_clients') : null;
			let count = clients?.clients == null ? null : length(keys(clients.clients));
			push(aps, { radio: name, up: !!radio.up, ssid: iface.config.ssid,
				channel: radio.up ? (info?.channel || null) : null,
				configured_channel: radio.config?.channel, clients: count });
		}
	}
	let enabled = false, pending = false;
	for (let r in radios) { enabled = enabled || r.up; pending = pending || r.pending; }
	return { available: length(radios) > 0, enabled: enabled, pending: pending, aps: aps, radios: radios };
};
function radio(m) {
	let cached = decode(readfile('/var/run/wayne-radio/status.json')) || {};
	let age = cached.sample_uptime == null ? null : uptime() - cached.sample_uptime;
	let fresh = age != null && age >= 0 && age < 180;
	let lte = fresh ? (cached.signal?.lte || {}) : {};
	let serving = fresh ? (cached.serving || {}) : {};
	let signal = { rsrp: number(lte.rsrp), rsrq: number(lte.rsrq), rssi: number(lte.rssi), snr: number(lte.snr) };
	if (signal.rsrp == null) signal.rsrp = number(serving.rsrp);
	if (signal.rsrq == null) signal.rsrq = number(serving.rsrq);
	let source = 'ModemManager / Wayne radio cache', measured = false;
	// One passive NAS query fills RSSI/SNR even when MM signal polling is off.
	let port = match(m?.generic?.['primary-port'] || '', /^qrtr([0-9]+)$/);
	if (port && m.generic.state != 'disabled' && text('/sys/class/modem-boot/modem0/state') == 'online') {
		let q = run(['/usr/bin/qmicli', '-d', 'qrtr://' + port[1], '--nas-get-signal-info']);
		let active = false;
		if (q.rc == 0) for (let line in split(q.text, '\n')) {
			if (match(line, /^[A-Za-z0-9 -]+:$/)) active = trim(line) == 'LTE:';
			if (!active) continue;
			let v = match(line, /^[ \t]*(RSSI|RSRP|RSRQ|SNR):[ \t]*'(-?[0-9.]+) dB(m)?'/);
			if (v) { signal[lc(v[1])] = number(v[2]); measured = true; }
		}
		if (measured) source = 'QMI NAS live + Wayne serving-cell cache';
	}
	return { present: m != null, state: m?.generic?.state || 'unavailable', operator: m?.['3gpp']?.['operator-name'],
		data: m == null ? null : m.generic.state == 'connected',
		enabled: m == null ? null : index(['disabled', 'disabling', 'failed', 'unknown'], m.generic.state) < 0,
		signal: signal, source: source, band: fresh ? cached.rf?.band : null,
		cache_age_seconds: age, cache_stale: !fresh, sim_slot: fresh ? cached.sim?.primary_gw_slot : null,
		sim_slots: fresh ? (cached.sim?.slots || []) : [],
		sim_switch_supported: fresh ? sim_can_switch(cached.sim || {}) : false,
		sim_switch_reason: fresh && !sim_can_switch(cached.sim || {}) ? SIM_UNAVAILABLE : null };
};
function status() {
	let m = modem(), r = radio(m), w = wifi(), b = bluetooth(), f = flashlight();
	let saved = decode(readfile(AIR));
	return { ok: true, uptime: uptime(), battery: battery(), lte: r, wifi: w, bluetooth: b, flashlight: f, front_flashlight: front_flashlight(),
		airplane: { enabled: !!saved, verified: saved ? r.enabled === false && w.enabled === false && (!b.supported || b.enabled === false) : null },
		power: { restart: stat('/sbin/reboot') != null, poweroff: stat('/sbin/poweroff') != null } };
};
// Cheap read-only samples are separate from modem queries and never touch radios.
function metrics() {
	let info = text('/proc/cpuinfo') || '', board = call('system', 'board') || {};
	let machine = text('/sys/devices/soc0/machine') || '';
	let model = replace(readfile('/sys/firmware/devicetree/base/model') || '', /\x00/g, '');
	let wayne = match(lc(model + ' ' + (board.board_name || '')), /wayne/);
	let sdm660 = match(info + ' ' + machine + ' ' + model, /SDM[ _-]?660/i);
	// Qualcomm thermal zones expose millidegree readings through sysfs. Keep
	// groups separate so a missing GPU or DDR zone cannot become a CPU reading.
	function thermal(pattern) {
		let sensors = [], peak = null;
		for (let path in glob('/sys/class/thermal/thermal_zone*') || []) {
			let name = text(path + '/type'), raw = number(text(path + '/temp'));
			if (!name || !match(name, pattern) || raw == null || raw < -20000 || raw > 150000) continue;
			let c = raw / 1000.0;
			push(sensors, { name: name, temperature_c: c, source: path + '/temp' });
			if (peak == null || c > peak) peak = c;
		}
		return { available: length(sensors) > 0, temperature_c: peak, sensors: sensors };
	};
	let cpuThermal = thermal(/^(cpu[0-9-]*|cpuss[0-9-]*)(-usr)?$/);
	let gpuThermal = thermal(/^(gpu[0-9-]*|gpuss[0-9-]*|kgsl)(-usr)?$/);
	let ramThermal = thermal(/^(ddr[0-9-]*|dram[0-9-]*|memory[0-9-]*)(-usr)?$/);
	// These KGSL nodes were observed on Wayne; read only the kernel's own
	// percentage. A 0/0 gpubusy interval is not a valid replacement for it.
	let gpuUsageSource = '/sys/class/kgsl/kgsl-3d0/gpu_busy_percentage';
	let gpuUsageMatch = match(text(gpuUsageSource) || '', /^([0-9]+(\.[0-9]+)?)[ 	]*%$/);
	let gpuUsage = gpuUsageMatch ? number(gpuUsageMatch[1]) : null;
	if (gpuUsage != null && (gpuUsage < 0 || gpuUsage > 100)) gpuUsage = null;
	let gpuClockSource = '/sys/class/kgsl/kgsl-3d0/gpuclk';
	let gpuClock = number(text(gpuClockSource));
	if (gpuClock != null && gpuClock <= 0) gpuClock = null;
	let ticks = {};
	for (let row in split(text('/proc/stat') || '', '\n')) {
		let m = match(row, /^(cpu[0-9]*)([ \t]+[0-9]+.*)$/);
		if (!m) continue;
		let values = split(trim(m[2]), /[ \t]+/), total = 0;
		// guest and guest_nice are already included in user/nice.
		for (let i = 0; i < length(values) && i < 8; i++) total += +values[i];
		ticks[m[1]] = { total: total, idle: (+values[3] || 0) + (+values[4] || 0) };
	}
	let parts = {}, current = null;
	for (let row in split(info, '\n')) {
		let m = match(row, /^processor[ \t]*:[ \t]*([0-9]+)/);
		if (m) current = m[1];
		m = match(row, /^CPU part[ \t]*:[ \t]*(0x[0-9a-f]+)/i);
		if (m && current != null) parts[current] = lc(m[1]);
	}
	let cores = [], groups = {}, online = 0, max = null;
	for (let path in glob('/sys/devices/system/cpu/cpu[0-9]*') || []) {
		let id = match(path, /\/cpu([0-9]+)$/);
		if (!id) continue;
		let n = +id[1], on = text(path + '/online') != '0';
		let top = number(text(path + '/cpufreq/cpuinfo_max_freq'));
		let freq = number(text(path + '/cpufreq/scaling_cur_freq'));
		let limit = number(text(path + '/cpufreq/scaling_max_freq'));
		let key = top == null ? 'unknown' : '' + top;
		if (!groups[key]) groups[key] = { role: 'CPU', cores: 0, max_mhz: top == null ? null : top / 1000.0 };
		groups[key].cores++;
		if (on) online++;
		if (top != null && (max == null || top > max)) max = top;
		push(cores, { id: n, online: on, role: 'CPU', cluster_key: key, current_mhz: freq == null ? null : freq / 1000.0,
			max_mhz: top == null ? null : top / 1000.0, limit_mhz: limit == null ? null : limit / 1000.0, ticks: ticks['cpu' + n] });
	}
	let clusters = []; for (let key, group in groups) push(clusters, group);
	for (let core in cores) {
		let group = groups[core.cluster_key];
		if (!group) continue;
		// Snapdragon 660 has two observed frequency clusters: the highest
		// discovered max frequency is performance, the other is efficiency.
		if (sdm660 && max != null && group.max_mhz != null)
			group.role = group.max_mhz * 1000 == max ? 'Performance' : 'Efficiency';
		core.role = group.role;
		delete core.cluster_key;
	}
	let mem = {};
	for (let row in split(text('/proc/meminfo') || '', '\n')) {
		let m = match(row, /^([A-Za-z_()]+):[ \t]+([0-9]+) kB/);
		if (m) mem[m[1]] = +m[2] * 1024;
	}
	let total = mem.MemTotal, available = mem.MemAvailable;
	if (available == null && mem.MemFree != null) available = mem.MemFree + (mem.Buffers || 0) + (mem.Cached || 0) + (mem.SReclaimable || 0) - (mem.Shmem || 0);
	let storage = { mount: '/', total_bytes: null, used_bytes: null, available_bytes: null };
	let disk = run(['/bin/df', '-Pk', '/']);
	if (disk.rc == 0) for (let row in split(disk.text, '\n')) {
		let m = match(row, /^\S+[ \t]+([0-9]+)[ \t]+([0-9]+)[ \t]+([0-9]+)[ \t]+[0-9]+%[ \t]+\/$/);
		if (m) { storage.total_bytes = +m[1] * 1024; storage.used_bytes = +m[2] * 1024; storage.available_bytes = +m[3] * 1024; }
	}
	let interfaces = [];
	for (let row in split(text('/proc/net/dev') || '', '\n')) {
		let m = match(row, /^[ \t]*(rmnet_data[0-9]+|wlan[0-9]+):[ \t]*(.*)$/);
		if (!m) continue;
		let v = split(trim(m[2]), /[ \t]+/);
		if (length(v) < 16) continue;
		push(interfaces, { name: m[1], kind: index(m[1], 'wlan') == 0 ? 'wifi' : 'network', rx_bytes: number(v[0]), tx_bytes: number(v[8]) });
	}
	let device_identity = wayne && sdm660 ? 'MI 6X / wayne / Qualcomm Snapdragon 660' : wayne ? 'MI 6X / wayne' : (board.model || model || null);
	return { ok: true, uptime: uptime(), boot_id: text('/proc/sys/kernel/random/boot_id'),
		identity: { model: device_identity, soc: sdm660 ? 'Qualcomm Snapdragon 660' : (machine || board.system || null), core_arch: sdm660 ? 'Kryo 260' : null, gpu: sdm660 ? 'Adreno 512' : null },
		cpu: { cores: cores, online: online, count: length(cores), clusters: clusters, max_mhz: max == null ? null : max / 1000.0, ticks: ticks.cpu, temperature_c: cpuThermal.temperature_c, sensors: cpuThermal.sensors },
		gpu: { temperature_c: gpuThermal.temperature_c, sensors: gpuThermal.sensors, usage_percent: gpuUsage,
			usage_source: gpuUsage == null ? null : gpuUsageSource, current_mhz: gpuClock == null ? null : gpuClock / 1000000.0, clock_source: gpuClock == null ? null : gpuClockSource },
		memory: { total_bytes: total, available_bytes: available, used_bytes: total == null || available == null ? null : total - available,
			temperature_c: ramThermal.temperature_c, sensors: ramThermal.sensors },
		storage: storage,
		// These are raw kernel interface counters. The UI derives rates only
		// between fresh samples and marks resets or missing interfaces unavailable.
		graphs: { network: { interfaces: filter(interfaces, function(i) { return i.kind == 'network'; }) }, wifi: { interfaces: filter(interfaces, function(i) { return i.kind == 'wifi'; }) } },
		interfaces: interfaces };
};
function checked(result, message) { if (result.rc != 0) die(message + ': ' + result.text); };
function set_modem(enabled) { checked(mm([enabled ? '--enable' : '--disable']), 'Modem request failed'); };
function set_bluetooth(enabled) {
	let b = bluetooth();
	if (!b.supported || b.blocked) die(b.reason);
	if (writefile(b.path + '/soft', enabled ? '0\n' : '1\n') == null) die('Cannot write Bluetooth rfkill');
	if (bluetooth().enabled !== enabled) die('Bluetooth power readback mismatch');
};
function set_flashlight(enabled) {
	let f = flashlight();
	if (!f.supported) die(f.reason || 'No torch LED brightness node');
	// Full scale is the real torch; 0 is off. Readback proves the write took.
	if (writefile(FLASH + '/brightness', (enabled ? f.max : 0) + '\n') == null) die('Cannot write torch LED');
	if (flashlight().on !== enabled) die('Torch LED readback mismatch');
};
function set_wifi(enabled, radios) {
	if (!bus) die('ubus is unavailable');
	for (let r in radios) {
		bus.call('network.wireless', enabled ? 'up' : 'down', { device: r.name });
		// netifd returns no payload on a successful up/down. null is not an error.
		let error = bus.error();
		if (error != null) die('Wi-Fi request failed for ' + r.name + ': ' + error);
	}
};
function airplane(enabled) {
	let saved = decode(readfile(AIR));
	if (enabled) {
		if (saved) die('Airplane mode is already requested; turn it off to restore radios');
		let m = modem();
		if (!m) die('Modem not available; airplane mode cannot be verified');
		let w = wifi(), b = bluetooth();
		if (!w.available) die('Wireless status unavailable; airplane mode cannot be verified');
		saved = { modem: index(['disabled', 'disabling'], m.generic.state) < 0, data: m.generic.state == 'connected',
			radios: [], bluetooth: b.supported ? b.enabled : null };
		for (let r in w.radios) if (r.up) push(saved.radios, r);
		// Save before the first write: even a partial failure has an explicit restore path.
		if (writefile(AIR, sprintf('%J', saved)) == null) die('Cannot save radio restore state');
		set_modem(false);
		set_wifi(false, w.radios);
		if (b.supported && b.enabled) set_bluetooth(false);
	} else {
		if (!saved) die('No airplane-mode restore state exists');
		if (saved.modem) set_modem(true);
		set_wifi(true, saved.radios || []);
		if (saved.bluetooth === true) set_bluetooth(true);
		if (saved.data) {
			let connected = run(['/usr/lib/wayne/wayne-modem-ctl.sh', 'connect']);
			let result = decode(connected.text);
			if (connected.rc != 0 || !result?.ok) die('Data restore failed: ' + (result?.detail || connected.text));
		}
		unlink(AIR);
	}
	return { ok: true, pending: true, detail: enabled ? 'Radios requested off. Check the live states; USB management stays available.' : 'Previous radio states requested. Wi-Fi and LTE registration may take a moment.' };
};
// Switch which physical USIM carries the data subscription by moving the UIM
// primary-GW provisioning session to the other slot. Verified on device: this is
// reversible and needs no reboot. It intentionally drops the data bearer; the
// caller re-establishes it afterwards.
function sim_port() {
	let m = modem();
	if (!m) die('Modem not available');
	let port = match(m?.generic?.['primary-port'] || '', /^qrtr([0-9]+)$/);
	if (!port || text('/sys/class/modem-boot/modem0/state') != 'online')
		die('No online Wayne QRTR port for SIM switching');
	return 'qrtr://' + port[1];
};
function switch_sim() {
	let dev = sim_port();
	// Read card state fresh: the cached inventory can be stale right after a swap.
	let r = run(['/usr/bin/qmicli', '-d', dev, '--uim-get-card-status']);
	if (r.rc != 0) die('Cannot read SIM card status; SIM not switched');
	let sim = parse_uim(r.text);
	let slots = type(sim.slots) == 'array' ? sim.slots : [];
	let candidates = [];
	for (let i = 0; i < length(slots); i++) {
		let s = slots[i], aid = sim_usim_aid(s);
		if (s && s.card_state == 'present' && aid) push(candidates, { slot: s.slot, aid: aid });
	}
	if (length(candidates) < 2)
		die('A second USIM must be present to switch; only ' + length(candidates) + ' card is usable');
	let from = primary_gw_slot(sim);
	let to = null;
	for (let i = 0; i < length(candidates); i++)
		if (candidates[i].slot != from) { to = candidates[i]; break; }
	if (!to || to.slot == from) die('No alternate USIM slot to switch to');
	// Drop the data session first: provisioning changes while a bearer is up are
	// what the firmware is least likely to honour cleanly.
	let connected = modem()?.generic?.state == 'connected';
	if (connected) {
		let d = run(['/usr/lib/wayne/wayne-modem-ctl.sh', 'disconnect']);
		if (d.rc != 0) die('Could not disconnect the data bearer before switching');
	}
	let argv = ['/usr/bin/qmicli', '-d', dev, '--uim-change-provisioning-session',
		'session-type=' + SIM_SESSION_TYPE + ',activate=yes,slot=' + to.slot + ',aid=' + to.aid];
	let sw = run(argv);
	if (sw.rc != 0) {
		let detail = trim(sw.text) || 'qmicli reported failure';
		if (connected) run(['/usr/lib/wayne/wayne-modem-ctl.sh', 'connect']);
		die('Modem refused the SIM switch: ' + detail);
	}
	// Read back the provisioning mapping; only a confirmed move counts as success.
	unlink('/var/run/wayne-radio/sim.json');
	unlink('/var/run/wayne-radio/status.json');
	let v = run(['/usr/bin/qmicli', '-d', dev, '--uim-get-card-status']);
	let now = v.rc == 0 ? parse_uim(v.text) : {};
	let active = primary_gw_slot(now);
	if (active != to.slot) {
		if (connected) run(['/usr/lib/wayne/wayne-modem-ctl.sh', 'connect']);
		die('SIM switch did not take effect (primary GW still slot ' + (active == null ? 'unknown' : active) + '); no retry was sent');
	}
	let reconnected = false;
	if (connected) {
		let c = run(['/usr/lib/wayne/wayne-modem-ctl.sh', 'connect']);
		reconnected = c.rc == 0;
	}
	// Refresh the radio page cache after the confirmed move, not five minutes later.
	run(['/usr/bin/flock', '-n', '/var/run/wayne-radio/lock', '/usr/bin/ucode', '/usr/lib/wayne/wayne-radio.uc', 'collect']);
	return { ok: true, verified: true, pending: true,
		detail: 'Data SIM switched to slot ' + to.slot + ' (was slot ' + (from == null ? '?' : from) + '). Provisioning read back. ' +
			(reconnected ? 'Mobile data is reconnecting on the new SIM.' : 'Reconnect mobile data to use the new SIM.') };
};
function control(p) {
	// The generic dashboard token covers radio/power toggles; SIM switching carries
	// its own stronger token, validated in the sim branch below.
	if (type(p) != 'object' || (p.confirmation != 'confirm-dashboard-action' && p.confirmation != SIM_CONFIRM))
		die('Explicit confirmation required');
	if (index(['airplane', 'bluetooth', 'data', 'wifi', 'flashlight', 'flashlight_front', 'sim', 'restart', 'poweroff'], p.action) < 0) die('Unsupported action');
	// SIM switching changes which card carries the data subscription. It needs its
	// own explicit confirmation, stronger than the generic dashboard token.
	if (p.action == 'sim') {
		if (p.confirmation != SIM_CONFIRM) die('Explicit SIM-switch confirmation required');
		return switch_sim();
	}
	if (index(['airplane', 'bluetooth', 'data', 'wifi', 'flashlight', 'flashlight_front'], p.action) >= 0 && type(p.enabled) != 'bool') die('enabled must be boolean');
	if (p.action == 'airplane') return airplane(p.enabled);
	if (readfile(AIR) != null && index(['bluetooth', 'data', 'wifi'], p.action) >= 0) die('Turn airplane mode off before changing individual radios');
	if (p.action == 'flashlight_front') {
		set_front_flashlight(p.enabled);
		return { ok: true, verified: true, detail: 'Front torch current and switch read back from sysfs.' };
	}
	if (p.action == 'flashlight') {
		set_flashlight(p.enabled);
		return { ok: true, verified: true, detail: 'Torch LED brightness read back from sysfs.' };
	}
	if (p.action == 'bluetooth') {
		set_bluetooth(p.enabled);
		return { ok: true, verified: true, detail: 'Bluetooth radio power read back from rfkill.' };
	}
	if (p.action == 'wifi') {
		let w = wifi();
		if (!w.available) die('No configured Wi-Fi radio');
		set_wifi(p.enabled, w.radios);
		return { ok: true, pending: true, detail: 'Wi-Fi request accepted. The live tile will confirm when the radio settles.' };
	}
	if (p.action == 'data') {
		let r = run(['/usr/lib/wayne/wayne-modem-ctl.sh', p.enabled ? 'connect' : 'disconnect']);
		let result = decode(r.text);
		if (r.rc != 0 || !result?.ok) die(result?.detail || r.text);
		return { ok: true, pending: true, detail: result.detail + '. Check the live LTE state.' };
	}
	// Same graceful procd/BusyBox shutdown used by luci-app-poweroffdevice.
	// Close all RPC descriptors; allow the acknowledgement to leave before shutdown.
	let command = p.action == 'restart' ? '/sbin/reboot' : '/sbin/poweroff';
	checked(run(['/bin/sh', '-c', '(sleep 3; ' + command + ') </dev/null >/dev/null 2>&1 &']), 'Cannot schedule power action');
	return { ok: true, pending: true, detail: p.action == 'restart' ? 'Restart scheduled. Reconnect after boot.' : 'Power off scheduled. Use the physical button to turn the phone on again.' };
};
let output;
try {
	if (ARGV[0] == 'status') output = status();
	else if (ARGV[0] == 'metrics') output = metrics();
	else if (ARGV[0] == 'signal') output = radio(modem());
	else if (ARGV[0] == 'control') output = control(decode(readfile('/dev/stdin')));
	else die('Invalid invocation');
} catch (e) { output = { ok: false, detail: '' + e }; }
print(sprintf('%J\n', output));
