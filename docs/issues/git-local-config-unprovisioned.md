# git's local config is assumed, not provisioned

problem: the managed `~/.gitconfig` (`assets/dotfiles/gitconfig:2`) includes
`~/.gitconfig.local` and itself holds no identity and no credential helper.
nothing in this repository creates that file, checks that it exists or says
what it must hold. `check_github_enrollment` in `devbox` verifies `gh`
authentication and the host's key, not that git can author a commit or push
over https.

impact: on a host without the file, `git commit` fails with `Author identity
unknown` and a `git push` to an https remote fails wherever there is no
terminal to prompt. the operator learns of it at the first commit or push, not
at apply. the repair cannot go in `~/.gitconfig`: the dotfiles install
(`lib/dotfiles.sh:107`) replaces that file, and `gh auth setup-git` writes
there.

evidence (2026-12-09, desktop): `~/.gitconfig` matched
`assets/dotfiles/gitconfig` byte for byte and `~/.gitconfig.local` did not
exist. `git commit` returned `fatal: unable to auto-detect email address`.
`GIT_TERMINAL_PROMPT=0 git push --dry-run` to an https github remote returned
`fatal: could not read Username for 'https://github.com'` while `gh auth
status` reported an authenticated account. the file was then written by hand
with a `[user]` section and `gh auth git-credential` as the helper for
`https://github.com`; both commands passed afterwards. `git grep` over this
repository finds `gitconfig.local` only at the include.

resolved when: a host that `devbox apply` reports as converged can author a
commit and push to an https github remote with no hand edit, or apply reports
the missing identity and helper as an action. the identity is the operator's
to supply; installation code must not invent one.
