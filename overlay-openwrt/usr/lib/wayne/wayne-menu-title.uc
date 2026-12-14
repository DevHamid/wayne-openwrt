#!/usr/bin/ucode
// Rewrite LuCI modem/radio menu titles from the system hostname, falling
// back to "Pocket Modem" / "Pocket Radio" when unset.
//
// LuCI 24.10 builds its menu tree only from /usr/share/luci/menu.d/*.json
// (build_pagetree() in luci-base/ucode/dispatcher.uc); no runtime menu
// registration hook exists. So we regenerate the two files at boot (init.d
// + uci-defaults) and on `uci commit system` (hotplug.d/uci). LuCI's menu
// index cache is keyed on file mtime/size, so regenerating invalidates the
// cache and the new title is picked up on the next page load.
import { readfile, writefile, popen } from 'fs';

function hostname() {
	let p = popen('/sbin/uci -q get system.@system[0].hostname 2>/dev/null', 'r');
	if (!p) return '';
	let out = (p.read('all') || '').trim();
	p.close();
	return out;
}

const HOSTNAME = hostname();
const stem = (kind) => HOSTNAME != '' ? HOSTNAME + "'s " + kind : 'Pocket ' + kind;

const FILES = {
	'/usr/share/luci/menu.d/luci-app-wayne-modem.json': {
		'admin/modem/wayne-modem': { title: stem('Modem') },
	},
	'/usr/share/luci/menu.d/luci-app-wayne-radio.json': {
		'admin/modem/wayne-radio': { title: stem('Radio') },
	},
};

for (let file, spec in FILES) {
	let data = readfile(file);
	if (data == null) continue;
	let obj = json(data);
	if (type(obj) != 'object') continue;
	for (let path, patch in spec)
		if (type(obj[path]) == 'object')
			obj[path].title = patch.title;
	writefile(file, sprintf('%s\n', json(obj)));
}
