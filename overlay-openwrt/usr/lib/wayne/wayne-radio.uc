#!/usr/bin/ucode
// Invoked only by fixed, separately ACLed wrappers. MM remains the radio owner.
import { readfile, writefile, rename, popen } from 'fs';
import { cursor } from 'uci';
import { parse_uim, parse_mode, make_status, plan_change } from './radio-lib.uc';

const DIR = '/var/run/wayne-radio/';
const cfg = cursor();
const SIM_REASON = 'MM exposes no switchable slots; UIM Get Slot Status returned NotSupported (94). Data-SIM provisioning is not qualified.';

function quote(s) { return "'" + replace(s, /'/g, "'\\''") + "'"; }
function run(argv) {
	let args = [];
	for (let i = 0; i < length(argv); i++) push(args, quote(argv[i]));
	let pipe = popen(join(' ', args) + ' 2>/dev/null', 'r');
	if (!pipe) return { rc: -1, text: '' };
	let text = pipe.read('all');
	return { rc: pipe.close(), text: text || '' };
};
function decoded(text) { try { return json(text); } catch (e) { return null; } }
function mm(args, target) {
	let argv = ['/usr/bin/mmcli', '--timeout=8', '-m', target || 'any'];
	for (let i = 0; i < length(args); i++) push(argv, args[i]);
	return run(argv);
};
function overview(target) {
	let r = mm(['--output-json'], target);
	let info = r.rc == 0 ? (decoded(r.text) || {}).modem : null;
	if (!info || (info.generic || {}).plugin != 'qcom-soc') die('Wayne qcom-soc modem not available');
	if (!match(info['dbus-path'] || '', /^\/org\/freedesktop\/ModemManager1\/Modem\/[0-9]+$/))
		die('Invalid ModemManager object path');
	return info;
};
function publish(name, value) {
	// One writer holds flock; rename keeps readers off partial JSON.
	if (!writefile(DIR + name + '.new', sprintf('%J\n', value))) die('Cannot write radio cache');
	if (!rename(DIR + name + '.new', DIR + name)) die('Cannot publish radio cache');
};
function monotonic() {
	let m = match(readfile('/proc/uptime') || '', /^([0-9]+)(\.[0-9]+)? /);
	return m ? int(m[1]) : null;
};
function cached() {
	let out = decoded(readfile(DIR + 'status.json') || '');
	if (!out) return { present: false, cache_stale: true, errors: ['Radio cache not ready; check the wayne-radio service'] };
	let now = monotonic(), sample = out.sample_uptime;
	out.age_seconds = now != null && sample != null ? now - sample : null;
	out.cache_stale = out.age_seconds == null || out.age_seconds < 0 || out.age_seconds >= 180;
	return out;
};
function collect() {
	let info;
	try { info = overview(); }
	catch (e) {
		let absent = { present: false, ts: time(), errors: [ '' + e ], write_enabled: false };
		publish('status.json', absent); return absent;
	}
	let path = info['dbus-path'], g = info.generic, errors = [];
	let sr = mm(['--signal-get', '--output-json'], path);
	let signal = (((decoded(sr.text) || {}).modem || {}).signal) || {};
	if (sr.rc != 0) push(errors, 'ModemManager signal query failed; no signal polling configuration was changed');
	let cr = mm(['--get-cell-info', '--output-json'], path);
	let lines = ((((decoded(cr.text) || {}).modem || {}).generic || {})['cell-info']) || [];
	if (cr.rc != 0) push(errors, 'ModemManager cell-info query failed');
	let port = match(g['primary-port'] || '', /^qrtr([0-9]+)$/), rf = '', sim = { slots: [] };
	if (port && readfile('/sys/class/modem-boot/modem0/state') == 'online\n') {
		let device = 'qrtr://' + port[1];
		let rr = run(['/usr/bin/qmicli', '-d', device, '--nas-get-rf-band-info']);
		if (rr.rc == 0) rf = rr.text;
		else push(errors, 'QMI active RF band query failed');
		// UIM card inventory is read at most once per five minutes. Never GET_SLOT
		// again: this firmware already returned NotSupported; no switch fallback.
		let saved = decoded(readfile(DIR + 'sim.json') || '') || {};
		let now = monotonic();
		if (saved.sample_uptime != null && now >= saved.sample_uptime && now - saved.sample_uptime < 300) sim = saved;
		else {
			let ur = run(['/usr/bin/qmicli', '-d', device, '--uim-get-card-status']);
			if (ur.rc == 0) {
				sim = parse_uim(ur.text); sim.ts = time(); sim.sample_uptime = monotonic(); publish('sim.json', sim);
			} else push(errors, 'QMI SIM card inventory unavailable');
		}
	} else push(errors, 'No online Wayne QRTR port; QMI reads skipped');
	let out = make_status(info, signal, lines, rf, sim);
	out.ts = time(); out.sample_uptime = monotonic(); out.errors = errors;
	out.write_enabled = cfg.get('wayne-radio', 'main', 'allow_changes') == '1';
	out.sim_switch_reason = SIM_REASON;
	out.previous = decoded(readfile(DIR + 'previous.json') || '');
	out.last_change = decoded(readfile(DIR + 'last-change.json') || '');
	publish('status.json', out);
	return out;
};
function same_bands(a, b) {
	return join('|', sort(a || [])) == join('|', sort(b || []));
};
function control(action, value, confirmation) {
	if (index(['arm', 'disarm', 'bands', 'modes'], action) < 0)
		die('Unsupported action: SIM and channel writes are disabled on Wayne');
	if (confirmation != 'confirm-radio-change') die('Explicit confirmation required');
	if (action == 'arm' || action == 'disarm') {
		cfg.set('wayne-radio', 'main', 'allow_changes', action == 'arm' ? '1' : '0');
		if (!cfg.save('wayne-radio') || !cfg.commit('wayne-radio')) die('Could not save write permission');
		let cached = decoded(readfile(DIR + 'status.json') || '');
		if (cached) { cached.write_enabled = action == 'arm'; publish('status.json', cached); }
		return { ok: true, applied: false, detail: action == 'arm' ? 'Radio writes armed; no radio setting changed' : 'Radio writes disarmed' };
	}
	if (cfg.get('wayne-radio', 'main', 'allow_changes') != '1') die('Radio writes are disarmed');
	if (readfile('/sys/class/modem-boot/modem0/state') != 'online\n') die('Modem is not online');
	let info = overview(), path = info['dbus-path'], g = info.generic;
	let argv = plan_change(g, action, value);
	publish('previous.json', { ts: time(), bands: g['current-bands'], modes: g['current-modes'] });
	// Exactly one setting request. A timeout is uncertain, not permission to retry,
	// reset MM, reprovision UIM, disconnect a bearer, or reboot the modem.
	let result = mm(argv, path);
	let outcome = { ok: false, action: action, requested: value, ts: time(),
		may_have_changed: true, verified: false };
	if (result.rc != 0) outcome.detail = 'ModemManager request failed or timed out; inspect current settings before any retry';
	else {
		try {
			let actual = overview(path).generic;
			outcome.actual_bands = actual['current-bands'];
			outcome.actual_modes = actual['current-modes'];
			let mode = parse_mode(actual['current-modes'] || '');
			outcome.verified = action == 'bands' ? same_bands(split(value, '|'), actual['current-bands']) : (mode && mode.value == value);
			outcome.ok = !!outcome.verified;
			outcome.detail = outcome.ok ? 'Setting read back from ModemManager; network registration is not guaranteed' : 'Setting acknowledgement did not match readback; no retry was sent';
		} catch (e) { outcome.detail = 'Setting acknowledged but readback failed; do not assume it took effect'; }
	}
	publish('last-change.json', outcome);
	return outcome;
};

let result;
try {
	if (ARGV[0] == 'cached' && length(ARGV) == 1) result = cached();
	else if (ARGV[0] == 'collect' && length(ARGV) == 1) result = collect();
	else if (ARGV[0] == 'control' && length(ARGV) == 4) result = control(ARGV[1], ARGV[2], ARGV[3]);
	else die('Invalid invocation');
} catch (e) { result = { ok: false, detail: '' + e }; }
print(sprintf('%J\n', result));
