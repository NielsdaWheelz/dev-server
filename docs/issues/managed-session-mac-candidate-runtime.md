# verify the installed mac runtime

the mac installer uses a fixed gateway address and a user launchagent that owns the terminal server. a second candidate cannot exercise that full installer in the operator's live login without risking existing sessions. private gateway and t3 fixtures cover individual components.

close this issue in a disposable mac login or guest with the expected signed release and terminal runtime. run normal apply, check the local gateway, start and resume a conversation through the installed worker, and attach to an existing terminal. verify terminal custody and supervisor cleanup independently. keep the live host available throughout. [cutover procedure](../managed-session-cutover.md)
