# select a signed gateway release

the worker is built from the same skid source as the gateway. the gateway release selection is empty. ordinary workstation and devbox apply report action required before setup. the reviewed bootstrap at `12d25144` rejects `--source-sha`, which apply passes with a selected release. changing only the release field would still block setup. [release selection](../../assets/skidbladnir/bootstrap-pin.json)

close this issue after the skid release pipeline publishes the signed gateway for the approved source, the separately reviewed bootstrap forwards the release source to its signed executable, the platform archives verify with only the v2 root manifest, and a normal apply on each required host demonstrates the gateway and its bundled worker on both native providers. check the supported callers before reopening writes. [cutover procedure](../managed-session-cutover.md)
