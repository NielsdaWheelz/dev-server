# host-local t3 for skid

ordinary `./workstation apply` and `./devbox apply` select the pinned worker, install the signed gateway and provision the host-local t3 service. apply stops before changing the host while the signed release is unset. [shared installation](../lib/skidbladnir.sh) · [cutover](managed-session-cutover.md)

the provisioner verifies the official v0.1.13 archive for darwin arm64, linux arm64 or linux x64 against its platform digest. it installs the whole bundle and upstream license beneath skid state. the host supervisor runs the selected binary on `127.0.0.1:4773` as the operator, with telemetry, lan and tailscale publishing disabled. the service names are `dev.niels.skid-t3` on macos and `skid-t3.service` on linux. [provisioner](../assets/skidbladnir/provision-t3.py) · [release checksums](https://github.com/pingdotgg/t3code/releases/download/v0.1.13/SHA256SUMS)

each coding profile in the fleet yaml becomes a t3 provider instance with the same id, installed account wrapper and account home. terminal-only profiles are skipped. credentials stay in their enrolled homes. existing conflicting service definitions and enabled provider instances require operator resolution. [fleet declaration](../assets/skidbladnir/config.yaml)

t3 issues skid a local bearer with orchestration read and operate permissions. the checks compare the running origin, environment id, version, protocol and authenticated scopes. the bearer stays in a mode-0600 file below the private state directory. to inspect a provisioned service, run the following as its owner from this repository. the output includes the credential's path.

```sh
uv run --locked --script assets/skidbladnir/provision-t3.py check \
  --skid-state "${XDG_STATE_HOME:-$HOME/.local/state}/skidbladnir"
```

[upstream authentication](https://github.com/pingdotgg/t3code/blob/bc0f04da94f64b5e487c598761a43b4cf06b2ac9/docs/internals/04_environment-auth.md) · [host qualification](issues/skid-t3-host-qualification.md)
