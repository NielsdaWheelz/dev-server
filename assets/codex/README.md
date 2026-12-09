# codex recovery receiver source

this is the source qualified on macbook for reading the native tui's exact selected thread and input mode. it does not replace the installed codex. preserve the ordinary provider route and its grants.

the pin names the upstream commit and receiver patch. the tag's cargo lock still uses the workspace placeholder version. replace exactly 182 package versions of `0.0.0` with the pinned version. check the patch digest, resulting lock digest and staged git tree against the pin before compiling.

build each target with rust 1.99.1 and the locked cargo release profile. use `cargo build --locked --release --package codex-cli --bin codex`, disable incremental builds, and strip the final executable. verify the rusty-v8 archive and bindings against the upstream source manifests. on linux use upstream's musl toolchain setup for `x86_64-unknown-linux-musl`. set `CODEX_BWRAP_SHA256` to the digest of `codex-resources/bwrap` from the verified stock package before building. macbook targets `aarch64-apple-darwin`.

verify the exact-version upstream package against its release checksum. replace only `bin/codex` and keep the original layout, modes, helper executables and resources. record the complete kit's archive digest independently of the native executable digest. the signed skid release carries the executable digest. dev-server's provisioner verifies both before selecting the complete kit. do not pin a fixture build or release a target before testing its assembled kit.
