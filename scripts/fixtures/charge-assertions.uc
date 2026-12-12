let checks = 0;
function check(ok, label) { if (!ok) die('FAIL ' + label); checks++; print('PASS ' + label + '\n'); };
function params(enabled, limit) { return {enabled: enabled, limit: limit, hysteresis: 5, confirmation: 'confirm-charge-limit'}; };
function reject(p, label) {
 let before = length(writes), refused = false;
 try { control(p); } catch (e) { refused = true; }
 check(refused && length(writes) == before, label);
};
check(status().supported && status().enabled && status().limit == 90 && status().hysteresis == 5 && !status().bypass, 'shipped policy is enabled at 90 with hysteresis 5, no bypass claim');
check(status().shutdown_enabled && status().shutdown_percent == 3 && status().capacity == 100, 'low-battery shutdown defaults to enabled at 3% and reports live capacity');
files[B+'capacity'] = '89\n';
check(!tick().owned, 'boot sample below 90 waits without a control RPC');
files[B+'capacity'] = '90\n';
check(tick().inhibited, 'boot sample at 90 enforces shipped policy without a control RPC');
files[B+'capacity'] = '89\n';
check(tick().inhibited, '90 percent policy holds at 89');
files[B+'capacity'] = '86\n';
check(tick().inhibited, '90 percent policy holds at 86');
files[B+'capacity'] = '85\n';
check(!tick().owned && text(Q+'restrict_cur') == '1000000', '90 percent policy resumes at 85 and restores current');
files[B+'capacity'] = '90\n';
check(tick().inhibited, '90 percent policy re-engages at 90');
config.enabled = '0';
check(!tick().owned && !status().enabled, 'disabled UCI setting releases the default policy');
files[B+'capacity'] = '100\n';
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
files[B+'capacity'] = '100\n';
check(control(params(true,80)).inhibited && config.enabled == '1', 'enable at 80 persists and engages at full capacity');
files[B+'capacity'] = '79\n';
check(tick().inhibited, '80 percent policy holds below the upper threshold');
files[B+'capacity'] = '76\n';
check(tick().inhibited, '80 percent policy holds above the resume threshold');
files[B+'capacity'] = '75\n';
check(!tick().owned && text(Q+'restrict_chg') == '0', '80 percent policy releases at 75');
files[B+'capacity'] = '79\n';
check(!tick().owned, 'released policy waits for the upper threshold before re-engaging');
files[B+'capacity'] = '80\n';
check(tick().inhibited, '80 percent policy re-engages at 80');
control(params(false,80));
check(control(params(true,80)).inhibited && text(Q+'restrict_chg') == '1' && text(Q+'restrict_cur') == '0', 'explicit enable at exactly 80 casts both SMB2 votes');
for (let sample = 0; sample < 3; sample++)
 check(tick().inhibited && owner().original_current == 1000000, 'repeated daemon samples hold the vote and original journal');
files[B+'capacity'] = '101\n';
check(!tick().owned, 'capacity above 100 releases rather than guessing SOC');
files[B+'capacity'] = '100\n'; tick();
files[B+'capacity'] = 'broken';
check(!tick().owned, 'invalid capacity releases owned vote');
files[B+'capacity'] = '100\n'; tick();
files['/sys/class/power_supply/usb/present'] = '0\n';
check(!tick().owned, 'USB detach releases owned vote');
files['/sys/class/power_supply/usb/present'] = '1\n';
check(control(params(false,80)).enabled == false, 'disable persists and releases');
drop_enable = true;
let silent = false; try { control(params(true,80)); } catch (e) { silent = true; }
check(silent && config.enabled == '0' && !owner() && text(Q+'restrict_chg') == '0', 'enable request that fails to persist is rejected without claiming the vote');
drop_enable = false;
check(control(params(true,80)).inhibited && config.enabled == '1', 'enable retries cleanly after a persistence mismatch');
control(params(false,80));
files[Q+'restrict_chg'] = '1\n';
reject(params(true,80), 'external restriction not stolen');
files[Q+'restrict_chg'] = '0\n'; fail_fcc = true;
let failed = false; try { control(params(true,80)); } catch (e) { failed = true; }
check(failed && !owner() && text(Q+'restrict_chg') == '0', 'failed hardware FCC readback rolls back owned vote');
fail_fcc = false;
files['/sys/class/power_supply/parallel/input_suspend'] = '0\n';
failed = false; try { control(params(true,80)); } catch (e) { failed = true; }
check(failed && !owner() && text(Q+'restrict_chg') == '0', 'parallel readback disagreement releases only owned restriction');
files['/sys/class/power_supply/parallel/input_suspend'] = '1\n';
control(params(true,80));
files[B+'input_suspend'] = '1\n';
failed = false; try { tick(); } catch (e) { failed = true; }
check(failed && !owner() && text(B+'input_suspend') == '1', 'external input suspension preserved while owned restriction is released');
files[B+'input_suspend'] = '0\n';
control(params(true,80));
files[Q+'restrict_cur'] = '500000\n';
let before = length(writes);
failed = false; try { release(); } catch (e) { failed = true; }
check(failed && length(writes) == before && text(Q+'restrict_cur') == '500000', 'release refuses an externally replaced restriction current');
for (let path in writes) check(index([Q+'restrict_chg',Q+'restrict_cur',STATE,'/var/run/wayne-charge-shutdown.json'],path) >= 0, 'writes limited to restriction pair and ownership journals');
print('PASS native charge checks=' + checks + '; hardware writes=0\n');
