# docker desktop can hold a rehearsal directory open

docker desktop can retain an open handle to a bind-mounted directory after its disposable container exits. the rehearsal helper retains the checkout when it observes a mount or an open user. its receipt distinguishes check outcome from cleanup. [helper](../../scripts/rehearse-worktree)

for large fixtures, copying inputs into a stopped container avoids tying the source checkout to the virtualization process. a retained run is safe to remove once its exact fixture containers are gone, no active mount refers to the checkout or scratch directory, and `lsof` shows no open user. keep the existing host's docker services running.
