# provision and verify the macbook air

pr #1 splits `macbook` (pro) and `air` by binding each mac to its live uuid in
`/etc/dev-server/workstation-id`. apply rejects an invalid binding. an admitted
`air` returns `ACTION` before staging or reading pro inputs. `scripts/verify-mosh`
requires the commissioned pro.

close after pr #2 generalizes fleet network and pf rendering, adds the air's
thin-client package manifest and apply path, and verifies provisioning and
fleet connectivity on the physical air.
