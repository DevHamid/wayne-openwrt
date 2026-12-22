#!/usr/bin/ucode
// Invoked only by fixed, separately ACLed wrappers. MM remains the radio owner.
import { readfile, writefile, rename, popen } from 'fs';
import { cursor } from 'uci';
import { parse_uim, parse_mode, make_status, plan_change } from './radio-lib.uc';

const DIR = '/var/run/wayne-radio/';
const cfg = cursor();
// Data-SIM switching uses the UIM Change Provisioning Session (primary-GW) path,
// not MM slot mapping: Get Slot Status (0x0047) returns NotSupported on this
// firmware, so MM's Switch Slot is unavailable. The capability reason shown on the
// Radio page comes from make_status() in radio-lib.uc.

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
	let port = match(g['primary-port'] || '', /^qrtr([0-9]+)$/), rf = '', sim = { slots: [] }, ca = { available: false, detail: 'CA status unavailable' };
	if (port && readfile('/sys/class/modem-boot/modem0/state') == 'online\n') {
		let device = 'qrtr://' + port[1];
		let rr = run(['/usr/bin/qmicli', '-d', device, '--nas-get-rf-band-info']);
		if (rr.rc == 0) rf = rr.text;
		else push(errors, 'QMI active RF band query failed');
		let ar = run(['/usr/bin/qmicli', '-d', device, '--nas-get-lte-cphy-ca-info']);
		ca = { available: ar.rc == 0, detail: ar.rc == 0 ? trim(ar.text) : 'Modem did not return CA information; no forcing control is available' };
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
	out.ca = ca;
	out.ts = time(); out.sample_uptime = monotonic(); out.errors = errors;
	out.write_enabled = cfg.get('wayne-radio', 'main', 'allow_changes') == '1';
	out.previous = decoded(readfile(DIR + 'previous.json') || '');
	out.last_change = decoded(readfile(DIR + 'last-change.json') || '');
	out.boot_apply = decoded(readfile(DIR + 'boot-apply.json') || '');
	out.saved_policy = { bands: cfg.get('wayne-radio', 'policy', 'bands'),
		mode: cfg.get('wayne-radio', 'policy', 'mode'),
		reason: cfg.get('wayne-radio', 'policy', 'reason'),
		ts: int(cfg.get('wayne-radio', 'policy', 'ts'), 10) || null };
	out.reapply_boot = cfg.get('wayne-radio', 'main', 'reapply_boot') == '1';
	publish('status.json', out);
	return out;
};
function same_bands(a, b) {
	return join('|', sort(a || [])) == join('|', sort(b || []));
};
function logger(msg) { run(['/usr/bin/logger', '-t', 'wayne-radio', '-s', msg]); };
// Restore only after baseline registration and serving-RF safety checks.
function boot_policy() {
	if (cfg.get('wayne-radio', 'main', 'reapply_boot') != '1') return null;
	let saved_bands = cfg.get('wayne-radio', 'policy', 'bands'),
	    saved_mode = cfg.get('wayne-radio', 'policy', 'mode');
	if (!saved_bands && !saved_mode) return null;
	return { bands: saved_bands ? split(saved_bands, '|') : null, mode: saved_mode,
		reason: cfg.get('wayne-radio', 'policy', 'reason') || '' };
};
function registered(info) {
	return index(['home', 'roaming'], (info['3gpp'] || {})['registration-state']) >= 0
		&& index(['registered', 'connecting', 'connected'], info.generic.state) >= 0;
};
function policy_matches(g, policy) {
	let mode = parse_mode(g['current-modes'] || '');
	return (!policy.bands || same_bands(policy.bands, g['current-bands']))
		&& (!policy.mode || (mode && mode.value == policy.mode));
};
function defer_boot(outcome, detail) {
	// No RF request has been sent. The caller may poll again after registration
	// settles; this is never permission to replay a timed-out setter.
	outcome.retryable = true;
	outcome.detail = 'Boot re-apply deferred: ' + detail;
	publish('boot-apply.json', outcome);
	return outcome;
};
function boot_apply() {
	let policy = boot_policy();
	if (!policy) return { ok: true, applied: false, action: 'boot_apply',
		detail: 'No saved radio policy is set for re-apply at boot' };
	let outcome = { ok: false, applied: false, action: 'boot_apply', ts: time(), notes: [] };
	let info;
	try { info = overview(); }
	catch (e) { outcome.detail = '' + e; return outcome; }
	let path = info['dbus-path'], g = info.generic;
	if (!registered(info))
		return defer_boot(outcome, 'baseline modem has not registered');
	if (policy_matches(g, policy)) {
		outcome.ok = true; outcome.verified = true;
		outcome.detail = 'Saved policy already active; modem registered; no setter needed';
		publish('boot-apply.json', outcome); return outcome;
	}
	// Do not disconnect an established bearer to impose a saved policy.
	if (g.state != 'registered') {
		outcome.detail = 'Skipped: active bearer; no disconnect attempted';
		publish('boot-apply.json', outcome); return outcome;
	}
	let requests = [], rollback = [];
	try {
		if (policy.mode) {
			// Validate the stored value before treating readiness as retryable.
			push(requests, plan_change(g, 'modes', policy.mode));
			let wanted = parse_mode('allowed: ' + replace(split(policy.mode, ';')[0], /\|/g, ', ') + '; preferred: ' + split(policy.mode, ';')[1]);
			let access = g['access-technologies'] || [], rat = index(access, 'lte') >= 0 ? '4g'
				: index(access, 'umts') >= 0 ? '3g' : index(access, 'gsm') >= 0 ? '2g' : null;
			if (!wanted || !rat || index(split(wanted.allowed, '|'), rat) < 0)
				return defer_boot(outcome, 'waiting for access technology consistent with saved mode');
			let previous = parse_mode(g['current-modes'] || '');
			if (!previous) die('cannot capture previous mode for recovery');
			push(rollback, plan_change(g, 'modes', previous.value));
		}
		if (policy.bands) {
			let port = match(g['primary-port'] || '', /^qrtr([0-9]+)$/);
			if (!port) die('no Wayne QRTR port for serving band safety check');
			// nas-get-rf-band-info can return an empty list in the first seconds
			// after registration. Poll briefly so the guard decides on real RF
			// information instead of a boot-race empty read; a genuine error still
			// fails closed immediately.
			let rf, active;
			for (let tries = 0; tries < 6; tries++) {
				rf = run(['/usr/bin/qmicli', '-d', 'qrtr://' + port[1], '--nas-get-rf-band-info']);
				active = match(rf.text, /Active Band Class:[ 	]*'([a-z0-9-]+)'/);
				if (rf.rc != 0 || active) break;
				run(['/bin/sleep', '1']);
			}
			if (rf.rc != 0 || !active || index(policy.bands, active[1]) < 0)
				die('saved mask excludes registered serving band or RF band is unknown');
			push(requests, plan_change(g, 'bands', join('|', policy.bands)));
			push(rollback, plan_change(g, 'bands', join('|', g['current-bands'] || [])));
		}
	} catch (e) {
		outcome.detail = 'Boot re-apply skipped: ' + e;
		publish('boot-apply.json', outcome); return outcome;
	}
	// Disable before touching RF. An interrupted or failed restore must not
	// replay a possibly harmful policy on the next boot.
	cfg.set('wayne-radio', 'main', 'reapply_boot', '0');
	if (!cfg.save('wayne-radio') || !cfg.commit('wayne-radio')) {
		outcome.detail = 'Skipped: could not persist recovery latch';
		publish('boot-apply.json', outcome); return outcome;
	}
	let attempted = 0, accepted = true;
	for (let i = 0; i < length(requests); i++) {
		attempted++;
		if (mm(requests[i], path).rc != 0) { accepted = false; break; }
	}
	// Require sustained registration, not only an acknowledgement/readback.
	let stable = 0, actual;
	for (let i = 0; i < 30; i++) {
		run(['/bin/sleep', '2']);
		try {
			actual = overview(path);
			if (accepted && registered(actual) && policy_matches(actual.generic, policy)) stable++;
			else stable = 0;
		} catch (e) { stable = 0; }
		if (stable >= 5) break;
	}
	if (stable >= 5) {
		cfg.set('wayne-radio', 'main', 'reapply_boot', '1');
		outcome.ok = !!(cfg.save('wayne-radio') && cfg.commit('wayne-radio'));
		outcome.applied = true; outcome.verified = true;
		outcome.detail = outcome.ok ? 'Saved policy restored and registration verified'
			: 'Policy active and registered; could not re-arm boot restore';
	} else {
		// One recovery attempt, reverse order, never a reset/reboot/retry loop.
		outcome.rollback_ok = true;
		for (let i = attempted - 1; i >= 0; i--)
			if (mm(rollback[i], path).rc != 0) outcome.rollback_ok = false;
		outcome.detail = 'Policy did not retain verified registration; previous policy restore attempted; boot re-apply disabled';
	}
	publish('boot-apply.json', outcome);
	logger(outcome.detail);
	return outcome;
};
function persist_policy(g, action, value) {
	// Store only the last read-back-verified value: a setting the modem refused
	// must never be restored at boot.
	if (!cfg.get('wayne-radio', 'policy')) cfg.section('wayne-radio', 'policy', 'policy', {});
	if (action == 'bands') cfg.set('wayne-radio', 'policy', 'bands', join('|', sort(split(value, '|'))));
	if (action == 'modes') cfg.set('wayne-radio', 'policy', 'mode', value);
	cfg.set('wayne-radio', 'policy', 'reason', action == 'bands' ? 'allowed band mask' : 'network-mode policy');
	cfg.set('wayne-radio', 'policy', 'ts', sprintf('%d', time()));
	return !!(cfg.save('wayne-radio') && cfg.commit('wayne-radio'));
};
// SIM switching reuses the Home dashboard's qualified UIM primary-GW path
// (fresh card read, disconnect, one provisioning request, read-back verify).
// It is invoked from here so the whole Radio write surface stays behind the
// luci-app-wayne-radio ACL instead of widening the dashboard ACL for the page.
function sim_switch() {
	let r = run(['/usr/bin/ubus', 'call', 'wayne.dashboard', 'control',
		'{"action":"sim","enabled":false,"confirmation":"confirm-sim-switch"}']);
	let out = decoded(r.text);
	if (!out || type(out) != 'object')
		return { ok: false, action: 'sim', ts: time(),
			detail: r.rc == 0 ? 'SIM switch returned no result' : 'SIM switch request failed' };
	out.action = 'sim';
	if (out.ts == null) out.ts = time();
	return out;
};
function control(action, value, confirmation) {
	if (index(['arm', 'disarm', 'bands', 'modes', 'clear', 'persist_on', 'persist_off', 'sim'], action) < 0)
		die('Unsupported action: exact EARFCN/PCI channel writes are disabled on Wayne');
	if (confirmation != 'confirm-radio-change') die('Explicit confirmation required');
	if (action == 'arm' || action == 'disarm') {
		cfg.set('wayne-radio', 'main', 'allow_changes', action == 'arm' ? '1' : '0');
		if (!cfg.save('wayne-radio') || !cfg.commit('wayne-radio')) die('Could not save write permission');
		let cached = decoded(readfile(DIR + 'status.json') || '');
		if (cached) { cached.write_enabled = action == 'arm'; publish('status.json', cached); }
		return { ok: true, applied: false, detail: action == 'arm' ? 'Radio writes armed; no radio setting changed' : 'Radio writes disarmed' };
	}
	if (action == 'persist_on' || action == 'persist_off') {
		cfg.set('wayne-radio', 'main', 'reapply_boot', action == 'persist_on' ? '1' : '0');
		if (!cfg.save('wayne-radio') || !cfg.commit('wayne-radio')) die('Could not save the boot re-apply switch');
		return { ok: true, applied: false, detail: action == 'persist_on'
			? 'Boot re-apply enabled; the last verified band/mode policy is restored after the modem registers'
			: 'Boot re-apply disabled; saved policy is kept but no longer restored at boot' };
	}
	if (action == 'clear') {
		cfg.delete('wayne-radio', 'policy', 'bands');
		cfg.delete('wayne-radio', 'policy', 'mode');
		cfg.delete('wayne-radio', 'policy', 'reason');
		cfg.delete('wayne-radio', 'policy', 'ts');
		if (!cfg.save('wayne-radio') || !cfg.commit('wayne-radio')) die('Could not clear the saved policy');
		return { ok: true, applied: false, detail: 'Saved radio policy cleared; the modem keeps its current settings until the next change' };
	}
	if (cfg.get('wayne-radio', 'main', 'allow_changes') != '1') die('Radio writes are disarmed');
	if (action == 'sim') return sim_switch();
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
	if (outcome.ok) {
		outcome.saved = persist_policy(g, action, value);
		if (!outcome.saved) { outcome.ok = false; outcome.detail = 'Radio setting applied but UCI commit failed; not saved'; }
		else outcome.detail += '; saved to UCI for opt-in safe boot restore';
	}
	publish('last-change.json', outcome);
	return outcome;
};

let result;
try {
	if (ARGV[0] == 'cached' && length(ARGV) == 1) result = cached();
	else if (ARGV[0] == 'collect' && length(ARGV) == 1) result = collect();
	else if (ARGV[0] == 'control' && length(ARGV) == 4) result = control(ARGV[1], ARGV[2], ARGV[3]);
	else if (ARGV[0] == 'boot_apply' && length(ARGV) == 1) result = boot_apply();
	else die('Invalid invocation');
} catch (e) { result = { ok: false, detail: '' + e }; }
print(sprintf('%J\n', result));
