'use strict';
'require baseclass';
'require rpc';
'require ui';

var getCharge = rpc.declare({ object: 'wayne.charge', method: 'status', expect: {} });
var setCharge = rpc.declare({ object: 'wayne.charge', method: 'control', params: ['enabled', 'limit', 'hysteresis', 'shutdown_enabled', 'shutdown_percent', 'confirmation'], expect: {} });
var canWrite = rpc.declare({ object: 'session', method: 'access', params: ['scope', 'object', 'function'], expect: { access: false } });

return baseclass.extend({
	title: _('Battery charge and shutdown protection'),
	load: function() {
		var generation = this.generation || 0;
		return Promise.all([getCharge(), canWrite('ubus', 'wayne.charge', 'control')]).catch(function(error) {
			return [{ ok: false, detail: String(error) }, false];
		}).then(function(result) { return [result[0], result[1], generation]; });
	},
	apply: function() {
		var self = this, limit = Number(this.limit.value), enabled = this.enabled.checked;
		var shutdownEnabled = this.shutdownEnabled.checked, shutdownPercent = Number(this.shutdownPercent.value);
		if (this.busy || !this.allowed || !this.data.supported) return Promise.resolve();
		if (!Number.isInteger(limit) || limit < 50 || limit > 100) {
			this.message.textContent = _('Enter a whole-number charge limit from 50 to 100%.');
			return Promise.resolve();
		}
		if (!Number.isInteger(shutdownPercent) || shutdownPercent < 1 || shutdownPercent > 20) {
			this.message.textContent = _('Enter a whole-number shutdown threshold from 1 to 20%.');
			return Promise.resolve();
		}
		var lowBatteryNotice = shutdownEnabled ? _('Low-battery shutdown will gracefully power off after two consecutive 30-second readings at or below ') + shutdownPercent + _('% while USB is absent and battery status is Discharging. The physical power button is required to turn the phone on again.') : _('Low-battery shutdown will be disabled.');
		var chargeNotice = enabled ? _('Charge-current inhibition starts at ') + limit + _('% and resumes five points below; this is not battery bypass.') : _('The charge limit will be disabled and its restriction vote released.');
		if (!window.confirm(chargeNotice + ' ' + lowBatteryNotice + ' ' + _('Continue?'))) return Promise.resolve();
		this.generation = (this.generation || 0) + 1;
		this.busy = true;
		this.button.disabled = this.enabled.disabled = this.limit.disabled = this.shutdownEnabled.disabled = this.shutdownPercent.disabled = true;
		this.message.textContent = _('Applying charge and shutdown policy…');
		return setCharge(enabled, limit, 5, shutdownEnabled, shutdownPercent, 'confirm-charge-limit').then(function(result) {
			if (!result.ok) throw new Error(result.detail || _('Charge policy failed'));
			if (result.enabled !== enabled || result.limit !== limit || result.hysteresis !== 5 ||
				result.shutdown_enabled !== shutdownEnabled || result.shutdown_percent !== shutdownPercent)
				throw new Error(_('Saved policy did not match the request. Check the current state before retrying.'));
			self.generation++;
			self.dirty = false;
			self.render([result, self.allowed]);
			self.message.textContent = _('Charge and shutdown settings saved. Live battery state is shown below.');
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
			this.limit = E('input', { type: 'number', id: 'wayne-charge-limit', min: 50, max: 100, step: 1, value: 90, input: edited, change: edited });
			this.shutdownEnabled = E('input', { type: 'checkbox', id: 'wayne-shutdown-enabled', change: edited });
			this.shutdownPercent = E('input', { type: 'number', id: 'wayne-shutdown-percent', min: 1, max: 20, step: 1, value: 3, input: edited, change: edited });
			this.button = E('button', { type: 'button', 'class': 'cbi-button cbi-button-apply', click: L.bind(this.apply, this) }, _('Apply power settings'));
			this.state = E('p', {}, _('Reading charge controller…'));
			this.message = E('p', { role: 'status', 'aria-live': 'polite' });
			this.root = E('div', {}, [
				E('p', {}, _('Charge-current inhibition is not hardware battery bypass. USB stays available; the battery can still supplement USB under load. Low-battery shutdown default: enabled at 3%; it requires two consecutive 30-second readings while USB is absent and battery status is Discharging.')),
				E('div', { 'class': 'cbi-value' }, [E('label', { 'class': 'cbi-value-title', for: 'wayne-charge-enabled' }, _('Enable charge limit')), E('div', { 'class': 'cbi-value-field' }, this.enabled)]),
				E('div', { 'class': 'cbi-value' }, [E('label', { 'class': 'cbi-value-title', for: 'wayne-charge-limit' }, _('Stop charging at (%)')), E('div', { 'class': 'cbi-value-field' }, this.limit)]),
				E('div', { 'class': 'cbi-value' }, [E('label', { 'class': 'cbi-value-title', for: 'wayne-shutdown-enabled' }, _('Enable low-battery shutdown')), E('div', { 'class': 'cbi-value-field' }, this.shutdownEnabled)]),
				E('div', { 'class': 'cbi-value' }, [E('label', { 'class': 'cbi-value-title', for: 'wayne-shutdown-percent' }, _('Shutdown at or below (%)')), E('div', { 'class': 'cbi-value-field' }, this.shutdownPercent)]),
				this.button, this.state, this.message
			]);
		}
		var d = this.data, available = d.ok && d.supported;
		this.button.disabled = this.busy || !this.allowed || !available;
		this.enabled.disabled = this.busy || !this.allowed || !available;
		this.limit.disabled = this.busy || !this.allowed || !available;
		this.shutdownEnabled.disabled = this.busy || !this.allowed || !available;
		this.shutdownPercent.disabled = this.busy || !this.allowed || !available;
		// Polls refresh saved policy, but must not erase an unsubmitted edit.
		if (!this.dirty && d.ok) {
			this.enabled.checked = d.enabled;
			this.limit.value = d.limit;
			this.shutdownEnabled.checked = d.shutdown_enabled !== false;
			this.shutdownPercent.value = d.shutdown_percent == null ? 3 : d.shutdown_percent;
		}
		this.state.textContent = !d.ok ? _('Controller unavailable: ') + (d.detail || _('No response')) : !d.supported ? _('Audited Qualcomm charge-control nodes are unavailable; no settings can be changed.') :
			(d.enabled ? _('Charge limit enabled') + ': ' + d.limit + '% / ' + _('resume at') + ' ' + (d.limit - d.hysteresis) + '%' : _('Charge limit disabled')) + ' · ' +
			(d.inhibited ? _('Charge current inhibited (FCC 0 µA)') : _('No owned inhibition active')) + ' · ' + _('Battery') + ': ' + (d.capacity == null ? _('Unavailable') : d.capacity + '%') + ' · ' +
			_('Low-battery shutdown') + ': ' + (d.shutdown_enabled === false ? _('Off') : _('On at ') + (d.shutdown_percent == null ? 3 : d.shutdown_percent) + '%') +
			(d.shutdown_fired ? ' · ' + _('Shutdown scheduled') : '');
		return first ? this.root : null;
	}
});
