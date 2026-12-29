# Public commands; implementation is split by responsibility in infra/make/.
.DEFAULT_GOAL := up
include infra/make/common.mk
include infra/make/local.mk
include infra/make/runtime.mk
include infra/make/attendee.mk
include infra/make/workers.mk
