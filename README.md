# fleet

finish phase 4b retirement before running fleet convergence. run `~/.local/share/dev-server/agy-observer remove` before deleting the observer files. remove the v1 units from their original user and system managers. the prod playbook only checks their absence and the existing ufw policy.

run from the checkout root. use the operator account for both bootstraps.

- `ansible-playbook prod/prod.yml` targets `devbox` through the existing `dev-server-deploy` ssh alias. the nexus boot guard must already be installed and loaded. fleet owns host policy, runtime prerequisites, `age` and daily certificate renewal. applications own their units, releases and migrations. a second unchanged apply should report `changed=0`.
- `desktop/bootstrap-desktop` enables linger, disables ac idle suspend, removes the v1 slices and memory drop-ins, then enables and checks `skid2-worker.service`.
- `macos/bootstrap-macos macbook` verifies key-only ssh for `nnandal` before removing the old pf hook. it requires the `dev.niels.skid2.worker` launch agent to be running.
- `macos/bootstrap-macos air` removes the same hook and both ssh overrides. turn off remote login in system settings before running it.
- `bin/agy` runs `~/.local/bin/agy` with subscription funding. put `~/bin` first on the path on the server, desktop and macbook. every invocation strips funding variables and checks both gemini configs. missing files are fine. invalid configs, redirects or a missing executable exit 78.

## tailscale policy

edit the tailnet policy directly. retire tcp `:8443` grants and replace their positive tests with denial tests. preserve `:8444`, `:8445`, `arch`, `tag:nexus-prod`, operator ssh access, and the remaining policy tests. run the policy tests before saving.

## local checks

```sh
for file in bin/agy desktop/bootstrap-desktop macos/bootstrap-macos prod/files/tailscale-cert-sync; do
  bash -n "$file" || exit 1
done
shellcheck bin/agy desktop/bootstrap-desktop macos/bootstrap-macos prod/files/tailscale-cert-sync
ansible-playbook --syntax-check prod/prod.yml
python3 -B -m unittest discover -s tests -v
git diff --check
```

certificate tests use cpython and either libressl or openssl 3 or later. tests use temporary homes and stub privileged commands.
