# verify desktop memory under ordinary peak load

on december 9 the desktop exhausted 31 gib of ram twice with swap disabled.
the kernel killed a 3.93 gib emulator, then a 5.01 gib python process while
another emulator held 4.13 gib. at least 5 gib of files on the memory-backed
`/tmp` predated both kills.

16 gib of nvme swap is now active and enabled at boot. a second apply kept the
swapfile and the running terminals. on the desktop, two small automatic scopes
ran, a third waited, and a direct shell started immediately. the third ran
after one finished. an isolated linux boot verified the disk-backed `/tmp`
and its cleanup across two boots. the desktop still uses its current mount.

the signed skid v0.41.4 update preserved tmux and the processes in all 13
then-open panes. a newly opened terminal reported the expected 5 gib pressure
threshold and 6 gib ceiling directly from the kernel. it closed cleanly.

after the next planned desktop boot, check that `swapon --show` lists the
workstation swapfile and `findmnt -T /tmp` shows the internal drive. run the
focused apply again. across an ordinary overlapping emulator and review, check
the kernel journal for global ooms and `/proc/pressure/memory` for sustained
stalls. close when both boot and a representative peak have passed.
