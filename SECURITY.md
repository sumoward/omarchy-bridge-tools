# Security

Report suspected vulnerabilities privately through this repository's
[security reporting page](https://github.com/sumoward/omarchy-bridge-tools/security).
If private reporting is unavailable, ask the maintainer for a private contact
method without posting the details. Include the version, operating system,
and a minimal example using made-up partnership names and scores. Do not attach
your full session file.

Bridge Tools binds to IPv4 loopback and is intended for one trusted local user.
It checks loopback Host headers and any Origin supplied with a JSON write, but
does not authenticate local users or processes. Do not expose the service via a
reverse proxy or network tunnel. Session JSON and downloads are not encrypted.
Use a data path only your account can access, and import backups only from
trusted sources. Invalid session files are left in place for recovery.
