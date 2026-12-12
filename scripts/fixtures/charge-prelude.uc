let files = {
 '/sys/class/qcom-battery/restrict_cur': '1000000\n',
 '/sys/class/qcom-battery/restrict_chg': '0\n',
 '/sys/class/power_supply/battery/type': 'Battery\n',
 '/sys/class/power_supply/battery/capacity': '100\n',
 '/sys/class/power_supply/battery/status': 'Charging\n',
 '/sys/class/power_supply/battery/input_suspend': '0\n',
 '/sys/class/power_supply/usb/present': '1\n',
 '/sys/class/power_supply/main/constant_charge_current_max': '3000000\n',
 '/sys/class/power_supply/parallel/input_suspend': '1\n'
};
// Inject the shipped UCI options so boot-policy checks cannot drift from the image.
let config = __CHARGE_DEFAULTS__, writes = [], shutdown_commands = [], fail_fcc = false, drop_enable = false;
function popen(command, mode) {
 push(shutdown_commands, command);
 return {read: function() { return ''; }, close: function() { return 0; }};
};
function readfile(path) { return files[path]; };
function readlink(path) { return '../../devices/qcom,qpnp-smb2/power_supply/battery'; };
function writefile(path, value) {
 files[path] = value; push(writes, path);
 if (path == '/sys/class/qcom-battery/restrict_chg')
  files['/sys/class/power_supply/main/constant_charge_current_max'] = value == '1\n' && !fail_fcc ? '0\n' : '3000000\n';
 return path == '/sys/class/qcom-battery/restrict_cur' ? null : length(value);
};
function unlink(path) { delete files[path]; return true; };
function cursor() { return {
 get: function(pkg, section, key) { return config[key]; },
 set: function(pkg, section, key, value) { config[key] = key == 'enabled' && drop_enable && value == '1' ? '0' : value; },
 commit: function(pkg) { return true; }
}; };
