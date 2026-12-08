#!/usr/bin/ucode
import { readfile, writefile, unlink, readlink } from 'fs';
import { cursor } from 'uci';

const Q = '/sys/class/qcom-battery/';
const B = '/sys/class/power_supply/battery/';
const STATE = '/var/run/wayne-charge-owner.json';
const c = cursor();
let recover = '';
function text(path) { let s = readfile(path); return s == null ? null : trim(s); };
function number(s) { return s != null && match('' + s, /^[0-9]+$/) ? +s : null; };
function decode(s) { try { return json(s); } catch (e) { return null; } };
function owner() { return decode(readfile(STATE)); };
function settings() {
	return { enabled: c.get('wayne-charge', 'main', 'enabled') == '1',
		limit: number(c.get('wayne-charge', 'main', 'limit')),
		hysteresis: number(c.get('wayne-charge', 'main', 'hysteresis')) };
};
function valid(p) {
	return p.limit != null && p.limit >= 50 && p.limit <= 100 &&
		p.hysteresis != null && p.hysteresis >= 2 && p.hysteresis <= 10;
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
	let original = number(saved.original_current);
	if (original == null) die('Invalid ownership journal; no write attempted');
	// The ownership journal is proof restrict_chg is our vote, so always clear it.
	// A drifted restrict_cur means another client now owns the current cap: respect
	// that more-restrictive vote (never raise it) and release our inhibit instead of
	// dying. Dying here wedges restrict_chg=1 on forever with the feature reported
	// disabled, and the 30 s loop can never clear it.
	let now = number(text(Q + 'restrict_cur'));
	let drifted = now != null && now != 0 && now != original;
	recover = drifted ?
		'Restriction current is owned by another client (' + now + ' µA); released our inhibit vote and left their cap in place.' : '';
	// Remove only our restriction vote. Never enable charging by clearing JEITA,
	// thermal, input-suspend, battery-profile or another client's votes.
	put(Q + 'restrict_chg', 0);
	if (!drifted) put(Q + 'restrict_cur', original);
	unlink(STATE);
};
function inhibited() {
	return owner() != null && text(Q + 'restrict_chg') == '1' && text(Q + 'restrict_cur') == '0' &&
		text('/sys/class/power_supply/main/constant_charge_current_max') == '0' &&
		text('/sys/class/power_supply/parallel/input_suspend') == '1' && text(B + 'input_suspend') == '0';
};
function status() {
	let p = settings(), capacity = number(text(B + 'capacity'));
	return { ok: true, supported: supported(), enabled: p.enabled, limit: p.limit,
		hysteresis: p.hysteresis, capacity: capacity != null && capacity <= 100 ? capacity : null,
		usb_present: text('/sys/class/power_supply/usb/present') == '1',
		inhibited: inhibited(), owned: owner() != null, bypass: false,
		battery_status: text(B + 'status'), input_suspend: number(text(B + 'input_suspend')),
		main_fcc_ua: number(text('/sys/class/power_supply/main/constant_charge_current_max')),
		recover: recover,
		detail: 'Charge-current inhibition only; battery remains connected. USB power can be supplemented by the battery under load.' };
};
function tick() {
	let p = settings(), cap = number(text(B + 'capacity'));
	let usb = text('/sys/class/power_supply/usb/present');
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
	if (type(p.enabled) != 'bool' || type(p.limit) != 'int' || type(p.hysteresis) != 'int' || !valid(p))
		die('Expected boolean enabled, integer limit 50..100 and hysteresis 2..10');
	if (!supported()) die('Audited Qualcomm SMB2 control nodes unavailable');
	// Validate hardware before persisting an opt-in; a pre-existing vote is not ours.
	if (p.enabled && !owner() && text(Q + 'restrict_chg') != '0') die('Restriction already owned by another controller');
	c.set('wayne-charge', 'main', 'enabled', p.enabled ? '1' : '0');
	c.set('wayne-charge', 'main', 'limit', '' + p.limit);
	c.set('wayne-charge', 'main', 'hysteresis', '' + p.hysteresis);
	if (!c.commit('wayne-charge')) die('Cannot persist charge settings');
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
