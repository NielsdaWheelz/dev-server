# select a signed gateway release

the worker is built from the same skid source as the gateway. the gateway release selection is empty. ordinary workstation and devbox apply report action required before setup. the bootstrap pin identifies the installer, while the release tag and source identify the signed gateway. [release selection](../../assets/skidbladnir/bootstrap-pin.json)

close this issue after the skid release pipeline publishes the signed gateway for the approved source, its artifacts verify, and a normal apply on each required host demonstrates the gateway and its bundled worker on both native providers. check the supported callers before reopening writes. [cutover procedure](../managed-session-cutover.md)
