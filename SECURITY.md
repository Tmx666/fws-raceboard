# Security

## Reporting a problem

Please use **Report a vulnerability** on this repository's Security tab, not a
public issue.

## How it's built

- Read only: no accounts, no cookies, no forms, and no request changes anything
- No secrets: every data source works without a key
- A strict Content Security Policy, with no inline scripts and nothing loaded
  from other sites
- Errors stay in the server's log and never reach the page
- Dependencies are locked by version and hash
- The container has no shell or package manager, runs as an unprivileged user,
  and works with a read-only disk and every capability dropped

## What it leaves to you

- TLS, rate limiting and caching: put a reverse proxy in front
- Outgoing traffic: it only needs DNS and HTTPS to the public internet, so
  block the rest, your own network included
- Updates: rebuild regularly to pick up fixes in the base image
