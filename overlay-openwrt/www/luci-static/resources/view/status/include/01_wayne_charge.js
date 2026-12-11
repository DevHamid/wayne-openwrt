'use strict';
'require baseclass';
'require rpc';
'require ui';

var getCharge = rpc.declare({ object: 'wayne.charge', method: 'status', expect: {} });
var setCharge = rpc.declare({ object: 'wayne.charge', method: 'control', params: ['enabled', 'limit', 'hysteresis', 'confirmation'], expect: {} });
var canWrite = rpc.declare({ object: 'session', method: 'access', params: ['scope', 'object', 'function'], expect: { access: false } });

return baseclass.extend({
	title: _('Battery charge limit'),
	load: function() {
		var generation = this.generation || 0;
		return Promise.all([getCharge(), canWrite('ubus', 'wayne.charge', 'control')]).catch(function(error) {
			return [{ ok: false, detail: String(error) }, false];
		}).then(function(result) { return [result[0], result[1], generation]; });
	},
	apply: function() {
		var self = this, limit = Number(this.limit.value), enabled = this.enabled.checked;
		if (this.busy || !this.allowed || !this.data.supported) return Promise.resolve();
		if (!Number.isInteger(limit) || limit < 50 || limit > 100) {
			this.message.textContent = _('Enter a whole-number limit from 50 to 100%.');
			return Promise.resolve();
		}
		if (!window.confirm(enabled ? _('Enable charge-current inhibition at the selected percentage? Charging resumes five percentage points below it. This is not battery bypass; the battery remains connected.') : _('Disable the charge limit and release its restriction vote? Native charger safety controls remain active.'))) return Promise.resolve();
		this.generation = (this.generation || 0) + 1;
		this.busy = true; this.button.disabled = this.enabled.disabled = this.limit.disabled = true;
		this.message.textContent = _('Applying charge policy…');
		return setCharge(enabled, limit, 5, 'confirm-charge-limit').then(function(result) {
			if (!result.ok) throw new Error(result.detail || _('Charge policy failed'));
			if (result.enabled !== enabled || result.limit !== limit || result.hysteresis !== 5)
				throw new Error(_('Saved charge policy did not match the request. Check the current state before retrying.'));
			self.generation++;
			self.dirty = false;
			self.render([result, self.allowed]);
			self.message.textContent = result.enabled ? _('Charge limit saved. Live inhibition state is shown below.') : _('Charge limit disabled; its vote was released.');
			return self.load().then(function(next) { self.render(next); });
		}).catch(function(error) {
			self.message.textContent = String(error) + ' ' + _('Check the current state before retrying.');
			ui.addNotification(null, E('p', {}, self.message.textContent), 'error');
		}).then(function() { self.busy = false; self.render([self.data, self.allowed]); });
	},
	render: function(result) {
		// A status request started before Apply must not reset the saved opt-in.
		if (result[2] != null && result[2] !== (this.generation || 0)) return null;
		var first = !this.root;
		this.data = result[0] || {}; this.allowed = result[1];
		if (first) {
			var edited = L.bind(function() { this.dirty = true; }, this);
			this.enabled = E('input', { type: 'checkbox', id: 'wayne-charge-enabled', change: edited });
			this.limit = E('input', { type: 'number', id: 'wayne-charge-limit', min: 50, max: 100, step: 1, value: 80, input: edited, change: edited });
			this.button = E('button', { type: 'button', 'class': 'cbi-button cbi-button-apply', click: L.bind(this.apply, this) }, _('Apply charge limit'));
			this.state = E('p', {}, _('Reading charge controller…'));
			this.message = E('p', { role: 'status', 'aria-live': 'polite' });
			this.root = E('div', {}, [
				E('p', {}, _('Optional charge-current inhibition, not hardware battery bypass. USB stays available; the battery can still supplement USB under load. Recommended limit: 80%. Poll interval: 30 seconds.')),
				E('div', { 'class': 'cbi-value' }, [E('label', { 'class': 'cbi-value-title', for: 'wayne-charge-enabled' }, _('Enable charge limit')), E('div', { 'class': 'cbi-value-field' }, this.enabled)]),
				E('div', { 'class': 'cbi-value' }, [E('label', { 'class': 'cbi-value-title', for: 'wayne-charge-limit' }, _('Stop at (%)')), E('div', { 'class': 'cbi-value-field' }, this.limit)]),
				this.button, this.state, this.message
			]);
		}
		var d = this.data, available = d.ok && d.supported;
		this.button.disabled = this.busy || !this.allowed || !available;
		this.enabled.disabled = this.busy || !this.allowed || !available;
		this.limit.disabled = this.busy || !this.allowed || !available;
		// Polls refresh saved policy, but must not erase an unsubmitted edit.
		if (!this.dirty && d.ok) { this.enabled.checked = d.enabled; this.limit.value = d.limit; }
		this.state.textContent = !d.ok ? _('Controller unavailable: ') + (d.detail || _('No response')) : !d.supported ? _('Audited Qualcomm charge-control nodes are unavailable; no writes are offered.') :
			(d.enabled ? _('Enabled') + ': ' + d.limit + '% / ' + _('resume at') + ' ' + (d.limit - d.hysteresis) + '%' : _('Disabled')) + ' · ' +
			(d.inhibited ? _('Charge current inhibited (FCC 0 µA)') : _('No owned inhibition active')) + ' · ' + _('Battery') + ': ' + (d.capacity == null ? _('Unavailable') : d.capacity + '%');
		return first ? this.root : null;
	}
});
