#!/usr/bin/ucode
import { readfile, writefile, unlink, readlink, popen } from 'fs';
import { cursor } from 'uci';

const Q = '/sys/class/qcom-battery/';
const B = '/sys/class/power_supply/battery/';
const STATE = '/var/run/wayne-charge-owner.json';
const SHUTDOWN_STATE = '/var/run/wayne-charge-shutdown.json';
let c = cursor();
function text(path) { let s = readfile(path); return s == null ? null : trim(s); };
function number(s) { return s != null && match('' + s, /^[0-9]+$/) ? +s : null; };
function decode(s) { try { return json(s); } catch (e) { return null; } };
function owner() { return decode(readfile(STATE)); };
function settings(db) {
	db = db || c;
	let shutdown_enabled = db.get('wayne-charge', 'main', 'shutdown_enabled');
	let shutdown_percent = db.get('wayne-charge', 'main', 'shutdown_percent');
	let percent = shutdown_percent == null ? 3 : number(shutdown_percent);
	let enabled_valid = shutdown_enabled == null || index(['0', '1'], shutdown_enabled) >= 0;
	let percent_valid = shutdown_percent == null || (percent != null && percent >= 1 && percent <= 20);
	return { enabled: db.get('wayne-charge', 'main', 'enabled') == '1',
		limit: number(db.get('wayne-charge', 'main', 'limit')),
		hysteresis: number(db.get('wayne-charge', 'main', 'hysteresis')),
		shutdown_enabled: shutdown_enabled == null || shutdown_enabled == '1',
		shutdown_percent: percent,
		shutdown_settings_valid: enabled_valid && percent_valid };
};
function valid(p) {
	return p.limit != null && p.limit >= 50 && p.limit <= 100 &&
		p.hysteresis != null && p.hysteresis >= 2 && p.hysteresis <= 10;
};
function valid_shutdown(p) {
	return p.shutdown_percent != null && p.shutdown_percent >= 1 && p.shutdown_percent <= 20;
};
function shutdown_state() {
	let s = decode(readfile(SHUTDOWN_STATE));
	if (type(s) != 'object' || type(s.samples) != 'int' || s.samples < 0 || s.samples > 2 || type(s.fired) != 'bool')
		return { samples: 0, fired: false };
	return { samples: s.samples, fired: s.fired };
};
function save_shutdown_state(s) {
	if (writefile(SHUTDOWN_STATE, sprintf('%J\n', s)) == null) return false;
	let saved = decode(readfile(SHUTDOWN_STATE));
	return saved != null && saved.samples == s.samples && saved.fired == s.fired;
};
function schedule_poweroff() {
	// Match the dashboard's graceful power action: let this sample finish before poweroff.
	let p = popen('(/bin/sleep 3; /sbin/poweroff) </dev/null >/dev/null 2>&1 &', 'r');
	if (!p) return false;
	p.read('all');
	return p.close() == 0;
};
function shutdown_tick(p, cap, usb, battery_status) {
	let state = shutdown_state();
	if (state.fired) return;
	let eligible = p.shutdown_settings_valid && p.shutdown_enabled && valid_shutdown(p) &&
		cap != null && cap <= 100 && cap <= p.shutdown_percent &&
		usb == '0' && battery_status == 'Discharging';
	if (!eligible) {
		if (state.samples > 0) save_shutdown_state({ samples: 0, fired: false });
		return;
	}
	if (state.samples < 1) {
		save_shutdown_state({ samples: 1, fired: false });
		return;
	}
	// Persist the one-shot latch before scheduling, so a respawn cannot duplicate it.
	if (!save_shutdown_state({ samples: 2, fired: true })) return;
	schedule_poweroff();
};
function supported() {
	// Only the audited PM660 SMB2 + Qualcomm parallel-charge ABI is supported.
	return index(readlink('/sys/class/power_supply/battery') || '', 'qpnp-smb2/') >= 0 &&
		text(B + 'type') == 'Battery' && number(text(Q + 'restrict_cur')) != null &&
		index(['0', '1'], text(Q + 'restrict_chg')) >= 0;
};
function put(path, value) {
	// Vendor class stores can return a short count even after changing state.
	// The independent readback, not the write count alone, is authoritative.
	writefile(path, '' + value + '\n');
	if (text(path) != '' + value) die('sysfs readback failed: ' + path);
};
function release() {
	let saved = owner();
	if (!saved) return;
	if (number(saved.original_current) == null) die('Invalid ownership journal; no write attempted');
	if (text(Q + 'restrict_cur') != '0' && text(Q + 'restrict_cur') != '' + saved.original_current)
		die('Restriction changed externally; refusing to overwrite it');
	// Remove only our restriction vote. Never enable charging by clearing JEITA,
	// thermal, input-suspend, battery-profile or another client's votes.
	put(Q + 'restrict_chg', 0);
	put(Q + 'restrict_cur', saved.original_current);
	unlink(STATE);
};
function inhibited() {
	return owner() != null && text(Q + 'restrict_chg') == '1' && text(Q + 'restrict_cur') == '0' &&
		text('/sys/class/power_supply/main/constant_charge_current_max') == '0' &&
		text('/sys/class/power_supply/parallel/input_suspend') == '1' && text(B + 'input_suspend') == '0';
};
function status() {
	let p = settings(), capacity = number(text(B + 'capacity')), shutdown = shutdown_state();
	return { ok: true, supported: supported(), enabled: p.enabled, limit: p.limit,
		hysteresis: p.hysteresis, capacity: capacity != null && capacity <= 100 ? capacity : null,
		shutdown_enabled: p.shutdown_enabled, shutdown_percent: p.shutdown_percent,
		shutdown_low_samples: shutdown.samples, shutdown_fired: shutdown.fired,
		usb_present: text('/sys/class/power_supply/usb/present') == '1',
		inhibited: inhibited(), owned: owner() != null, bypass: false,
		battery_status: text(B + 'status'), input_suspend: number(text(B + 'input_suspend')),
		main_fcc_ua: number(text('/sys/class/power_supply/main/constant_charge_current_max')),
		detail: 'Charge-current inhibition only; battery remains connected. USB power can be supplemented by the battery under load.' };
};
function tick() {
	let p = settings(), cap = number(text(B + 'capacity'));
	let usb = text('/sys/class/power_supply/usb/present');
	shutdown_tick(p, cap, usb, text(B + 'status'));
	if (!p.enabled || !valid(p) || cap == null || cap > 100 || usb != '1') {
		release();
		return status();
	}
	if (!supported()) die('Audited Qualcomm SMB2 control nodes unavailable');
	if (cap <= p.limit - p.hysteresis) release();
	else if (cap >= p.limit || owner() != null) {
		if (text(B + 'input_suspend') != '0') { release(); die('USB input is suspended; charge inhibit not applied'); }
		if (!owner()) {
			if (text(Q + 'restrict_chg') != '0') die('Restriction already owned by another controller');
			let saved = { original_current: number(text(Q + 'restrict_cur')) };
			if (writefile(STATE, sprintf('%J\n', saved)) == null) die('Cannot journal restriction ownership');
		}
		try {
			put(Q + 'restrict_cur', 0);
			put(Q + 'restrict_chg', 1);
			if (!inhibited()) die('Charger FCC/parallel/input readback did not confirm inhibition');
		} catch (e) {
			release();
			die('Inhibition failed and restriction released: ' + e);
		}
	}
	return status();
};
function control(p) {
	if (type(p) != 'object' || p.confirmation != 'confirm-charge-limit') die('Explicit charge-limit confirmation required');
	let current = settings();
	let shutdown_enabled = p.shutdown_enabled == null ? current.shutdown_enabled : p.shutdown_enabled;
	let shutdown_percent = p.shutdown_percent == null ? current.shutdown_percent : p.shutdown_percent;
	if (type(p.enabled) != 'bool' || type(p.limit) != 'int' || type(p.hysteresis) != 'int' || !valid(p))
		die('Expected boolean enabled, integer limit 50..100 and hysteresis 2..10');
	if (type(shutdown_enabled) != 'bool' || type(shutdown_percent) != 'int' || !valid_shutdown({ shutdown_percent: shutdown_percent }))
		die('Expected boolean shutdown_enabled and integer shutdown_percent 1..20');
	if (!supported()) die('Audited Qualcomm SMB2 control nodes unavailable');
	// Validate hardware before persisting an opt-in; a pre-existing vote is not ours.
	if (p.enabled && !owner() && text(Q + 'restrict_chg') != '0') die('Restriction already owned by another controller');
	c.set('wayne-charge', 'main', 'enabled', p.enabled ? '1' : '0');
	c.set('wayne-charge', 'main', 'limit', '' + p.limit);
	c.set('wayne-charge', 'main', 'hysteresis', '' + p.hysteresis);
	c.set('wayne-charge', 'main', 'shutdown_enabled', shutdown_enabled ? '1' : '0');
	c.set('wayne-charge', 'main', 'shutdown_percent', '' + shutdown_percent);
	if (!c.commit('wayne-charge')) die('Cannot persist charge settings');
	let verify = cursor();
	let saved = settings(verify);
	if (saved.enabled != p.enabled || saved.limit != p.limit || saved.hysteresis != p.hysteresis ||
		saved.shutdown_enabled != shutdown_enabled || saved.shutdown_percent != shutdown_percent)
		die('Charge settings readback mismatch; cannot confirm saved policy');
	c = verify;
	return tick();
};
let output;
try {
	if (ARGV[0] == 'status') output = status();
	else if (ARGV[0] == 'tick') output = tick();
	else if (ARGV[0] == 'release') { release(); output = status(); }
	else if (ARGV[0] == 'control') output = control(decode(readfile('/dev/stdin')));
	else die('Invalid invocation');
} catch (e) { output = { ok: false, detail: '' + e }; }
print(sprintf('%J\n', output));
if (!output.ok && ARGV[0] != 'control') exit(1);
