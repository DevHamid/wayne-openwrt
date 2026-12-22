# AdGuard Home and Docker service integration (25.12.1)

Card: `t_7834fcad`. Device: 25.12.1-beta7, source `7877ba01a2d4794fc154969e3912bc035ed707b5`, boot ID `744e409b-7ac9-4d57-b5be-83eed405106d`. No reboot or flash was performed.

## Root causes and shipped fixes

- Docker's APK **does** contain `/etc/init.d/dockerd`. `/etc/init.d/docker` is not its service name. The shared assembler only shipped `98-wayne-dockerd` for 24.10.4, leaving the 25 APK engine unenabled. Ship that first-boot enable/start hook in both lanes and explicitly stage `S99dockerd`; retain the real package init, UCI generator, and legacy-iptables firewall hooks. A rootfs gate requires the package init and daemon binaries.
- AdGuard was explicitly disabled and unconfigured. Enabling the stock init exposed `jail: prctl(PR_CAPBSET_DROP, 38) failed: Invalid argument`, before AdGuard itself ran. Ship a service-scoped no-jail init for Wayne's vendor kernel, not a global procd/ujail change. First-run AdGuard checks privileged-port permission even before the setup wizard, so that launch needs root. After completing the wizard on DNS port 5353, restart the service to run as `adguardhome`. No capabilities are granted to other services.
- LuCI now reads actual procd running state and provides an ACL-scoped intentional enable/start action plus a link to the browser's device hostname on HTTP :3000. Fresh builds remain opt-in for AdGuard. The tested device was intentionally enabled.

## DNS contract

Starting AdGuard does **not** modify dnsmasq, DHCP, or forwarding. The live device remains in its setup wizard so the owner can choose administrator credentials; no account/password or default unauthenticated dashboard was provisioned.

In the wizard select web port **3000**, DNS address **127.0.0.1**, port **5353**, and leave AdGuard DHCP disabled. dnsmasq retains TCP/UDP :53 and DHCP. After setup and a direct DNS check, optionally forward public queries from dnsmasq to `127.0.0.1#5353`; use independent upstreams in AdGuard, never dnsmasq :53 (a loop). Remove that forwarding and restore the resolver file before stopping AdGuard. LuCI includes these setup/rollback instructions.

## Observed on-device evidence

- Both init services report `running`; both are boot-enabled.
- `/var/run/docker.sock` exists, owner `root:docker`. `docker info` reports server 29.6.1, overlayfs, cgroupfs, cgroup v2, iptables backend.
- Dockerman's installed `docker` RPC plugin returns HTTP code 200 from `ping`, `version`, `info`, and `docker.container list` (empty container array). This exercises the same backend as its overview, not only the Docker CLI.
- AdGuard `/` redirects to `/install.html`; `/install.html` returns HTTP 200 locally and via the bridge at `http://192.168.1.1:3000/`. Its install-address API returns v1.0.1 and the live device interfaces.
- dnsmasq remains bound on TCP/UDP :53; `nslookup localhost 127.0.0.1` returns 127.0.0.1 and ::1. No DNS takeover or forwarding was committed.
- An unauthenticated LuCI route request returns 403; authenticated browser rendering was not claimed. The LuCI view's render/link/start behavior is covered by a Node fixture, and Dockerman's actual device RPC is verified above.

## Offline verification

The complete shared split-ROM offline test command list returned no failed commands: Python suites ran 178 tests with 16 skips; all four Node suites and both shell suites passed. Skips are architecture/native-runtime fixtures requiring CI-provided binaries, not claimed as passes. The new service tests exercise both assembler adapters, first-run/configured/disabled AdGuard command registration, shipped service files, and rejection of a missing packaged Docker init. The Node fixture exercises LuCI's setup link, start action, and running state.

## Limits

Docker logs warn about missing memory/swap/cpuset support and a kernel pidfd feature. Those did not prevent engine/API startup. No containers were created and no container-execution/resource-isolation guarantee is made. No new ROM image was flashed; persistent integration is assembler source plus offline gates, not a clean-flash qualification. Owner completion of the AdGuard wizard and optional DNS filtering activation remain intentional follow-up actions.
