# macos pf reverse-path checks lack ingress provenance

apple xnu `12377.1.9` `pf_routable()` skips the ingress-interface check.
`urpf-failed` therefore does not enforce that matched fleet packets arrived
on a tailscale `utun`. macbook's pf rules check both endpoint addresses, which
leaves ingress-interface provenance unproven. adding air to macbook's pf
peer tables shares this existing caveat for traffic into macbook. air's own
anchor has zero inbound overlay pass rules.
[apple xnu source](https://github.com/apple-oss-distributions/xnu/blob/xnu-12377.1.9/bsd/net/pf.c#L9141-L9179)

close after an approved macos mechanism proves ingress provenance across
tailscale reconnect and reboot. verify both address families from an enrolled
peer and a physical-interface test source. preserve the
[`SPEC.md`](../../SPEC.md#private-host-ingress) boundary against a polling daemon
or a hard-coded `utun` number.
