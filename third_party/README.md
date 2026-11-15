# Upstream dependencies

`attendee/` is a local checkout, excluded from this repository. `infra/make/attendee.mk` pins its upstream commit; `make attendee-setup` fetches that revision and applies `scripts/attendee/patch_whisper.py` idempotently.

Keep integration changes in the patch/Compose files, not as unrecorded edits to this checkout. `make attendee` builds one shared image, recreates the API/worker/scheduler with the current bind mount, and preserves the `meetmind-attendee` database/Redis volumes.
