function resetShutdownFixture() {
 unlink(STATE);
 unlink('/var/run/wayne-charge-shutdown.json');
 files[Q+'restrict_cur'] = '1000000\n';
 files[Q+'restrict_chg'] = '0\n';
 files[B+'input_suspend'] = '0\n';
 config.enabled = '0';
 config.shutdown_enabled = '1';
 config.shutdown_percent = '3';
 files[B+'capacity'] = '3\n';
 files[B+'status'] = 'Discharging\n';
 files['/sys/class/power_supply/usb/present'] = '0\n';
 shutdown_commands = [];
};
resetShutdownFixture();
let sample = tick();
check(sample.shutdown_low_samples == 1 && !sample.shutdown_fired && length(shutdown_commands) == 0,
 'one low discharging sample is debounced without scheduling poweroff');
sample = tick();
check(sample.shutdown_fired && sample.shutdown_low_samples >= 2 && length(shutdown_commands) == 1 &&
 index(shutdown_commands[0], '/sbin/poweroff') >= 0 && index(shutdown_commands[0], '/sbin/reboot') < 0,
 'second consecutive low discharging sample schedules one graceful poweroff');
tick(); tick();
check(length(shutdown_commands) == 1, 'shutdown attempt is once-only for this boot');

resetShutdownFixture();
tick();
files[B+'capacity'] = '4\n';
tick();
files[B+'capacity'] = '3\n';
tick();
check(length(shutdown_commands) == 0 && status().shutdown_low_samples == 1,
 'a recovered capacity sample resets the debounce streak');
tick();
check(length(shutdown_commands) == 1, 'shutdown fires only after two new consecutive low samples');

resetShutdownFixture();
files['/sys/class/power_supply/usb/present'] = '1\n';
files[B+'status'] = 'Charging\n';
tick(); tick(); tick();
check(length(shutdown_commands) == 0 && status().shutdown_low_samples == 0,
 'USB-present charging samples never arm or fire shutdown');
files['/sys/class/power_supply/usb/present'] = '0\n';
files[B+'status'] = 'Charging\n';
tick(); tick();
check(length(shutdown_commands) == 0 && status().shutdown_low_samples == 0,
 'a charging battery-status reading blocks shutdown even without USB presence');

resetShutdownFixture();
config.shutdown_enabled = '0';
tick(); tick(); tick();
check(length(shutdown_commands) == 0 && !status().shutdown_enabled && status().shutdown_low_samples == 0,
 'disabled low-battery shutdown never schedules poweroff');

resetShutdownFixture();
let updated = control({enabled:false, limit:80, hysteresis:5, shutdown_enabled:false,
 shutdown_percent:7, confirmation:'confirm-charge-limit'});
check(config.shutdown_enabled == '0' && config.shutdown_percent == '7' &&
 !updated.shutdown_enabled && updated.shutdown_percent == 7,
 'confirmed control persists and reads back the shutdown settings');
let writesBeforeReject = length(writes);
let invalid = false;
try { control({enabled:false, limit:80, hysteresis:5, shutdown_enabled:true,
 shutdown_percent:0, confirmation:'confirm-charge-limit'}); } catch (e) { invalid = true; }
check(invalid && length(writes) == writesBeforeReject,
 'shutdown threshold outside 1..20 is rejected without sysfs writes');
print('PASS low-battery shutdown checks; shutdown scheduling stubbed; no hardware power action\n');
