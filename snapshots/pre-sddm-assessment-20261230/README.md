# Pre-SDDM assessment snapshot

Saved before any login-manager changes on 2026-12-30.

- Active display manager: `greetd.service` (`/usr/lib/systemd/system/greetd.service`), enabled and running.
- `/etc/greetd/config.toml` launches `/usr/bin/noctalia-greeter-session` as user `greeter`.
- SDDM was not installed at snapshot time; no `/etc/sddm.conf.d` configuration or SDDM theme was present.
- The current greetd config and environments file are copied in `greetd/`.

No active login-manager configuration was changed by this assessment.
