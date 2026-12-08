let checks = 0;
function check(ok, label) { if (!ok) die('FAIL ' + label); checks++; print('PASS ' + label + '\n'); };
function params(enabled, limit) { return {enabled: enabled, limit: limit, hysteresis: 5, confirmation: 'confirm-charge-limit'}; };
function reject(p, label) {
 let before = length(writes), refused = false;
 try { control(p); } catch (e) { refused = true; }
 check(refused && length(writes) == before, label);
};
check(status().supported && !status().enabled && !status().bypass, 'audited ABI is available, opt-in default, no bypass claim');
reject({enabled:true, limit:80, hysteresis:5}, 'confirmation required');
reject(params(true, 101), 'limit above 100 refused');
reject(params(true, 49), 'limit below 50 refused');
reject(params('true', 80), 'string boolean refused');
check(control(params(true,100)).inhibited, '100 percent enables zero FCC restriction despite short-count store');
check(text(B+'input_suspend') == '0', 'USB input never suspended');
files[B+'capacity'] = '98\n';
check(tick().inhibited, 'hysteresis holds inhibition');
files[B+'capacity'] = '95\n';
check(!tick().owned && text(Q+'restrict_cur') == '1000000', 'lower threshold releases vote and restores original restriction current');
files[B+'capacity'] = '100\n'; tick();
files[B+'capacity'] = 'broken';
check(!tick().owned, 'invalid capacity releases owned vote');
files[B+'capacity'] = '100\n'; tick();
files['/sys/class/power_supply/usb/present'] = '0\n';
check(!tick().owned, 'USB detach releases owned vote');
files['/sys/class/power_supply/usb/present'] = '1\n';
check(control(params(false,80)).enabled == false, 'disable persists and releases');
files[Q+'restrict_chg'] = '1\n';
reject(params(true,80), 'external restriction not stolen');
files[Q+'restrict_chg'] = '0\n'; fail_fcc = true;
let failed = false; try { control(params(true,80)); } catch (e) { failed = true; }
check(failed && !owner() && text(Q+'restrict_chg') == '0', 'failed hardware FCC readback rolls back owned vote');
for (let path in writes) check(index([Q+'restrict_chg',Q+'restrict_cur',STATE],path) >= 0, 'writes limited to restriction pair and ownership journal');
print('PASS native charge checks=' + checks + '; hardware writes=0\n');
